import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings
from PIL import Image

from chardata import character_assets as assets
from chardata import character_look


@override_settings(CHARACTER_PREVIEW=True, CHARACTER_BUNDLE_DIR=None)
class RepeatedLookTests(TestCase):

    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        settings = override_settings(CHARACTER_CACHE_DIR=cache.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.char = SimpleNamespace(char_class='Iop', gender=0)
        self.table = {'8-0': {'body': 41, 'head': 42, 'scale': 48}}
        self.pose = Path(assets._pose_path('dofus2-41'))
        self.pose.parent.mkdir()
        pose = {'nodes': [['Body', 0]], 'places': [[1, 0, 0, 0, 1, 0]], 'frames': [[0, 0]]}
        self.pose.write_text(json.dumps({'orientations': {'1': pose}}), encoding='utf-8')

    def _skin(self, skin):
        path = Path(assets._manifest_path(skin))
        path.parent.mkdir(parents=True)
        path.write_text('{"Body":[{"w":2,"h":2}]}', encoding='utf-8')
        atlas = path.with_name(assets.ATLAS_NAME)
        Image.new('RGB', (2, 2)).save(atlas)
        return [str(path), str(atlas)]

    def _look(self, item, version, paths, opens, parses):
        with patch.object(assets, 'open', wraps=open) as opened, \
                patch.object(assets, 'os', path=os.path, sep=os.sep) as disk, \
                patch.object(assets.json, 'load', wraps=json.load) as parsed:
            disk.stat.side_effect = os.stat
            worn = SimpleNamespace(item_list=[item])
            look = character_look.get_character_look(self.char, worn, version)
        self.assertCountEqual([call.args[0] for call in disk.stat.call_args_list], paths)
        self.assertEqual(opened.call_count, opens)
        self.assertEqual(parsed.call_count, parses)
        return look

    def test_selection_and_fingerprinting_share_each_stat_and_only_open_cold_files(self):
        paths = [str(self.pose)]
        for skin in ('stance-8', 'dofus2-41', 'dofus2-42', 'dofus2-43'):
            paths.extend(self._skin(skin))
        hat = SimpleNamespace(slot='hat', id=3, item_added=True)
        with patch.object(character_look, '_looks', {None: self.table, 'dofus2': self.table}), \
                patch.object(character_look, 'get_structure') as items:
            items.return_value.get_item_by_id.return_value = SimpleNamespace(skin=43)
            for opens, parses in ((9, 5), (0, 0)):
                look = self._look(hat, 'dofus2', paths, opens, parses)
                self.assertEqual(look['gear']['Chapeau'], 'dofus2-43')
                self.assertTrue(all(look['files'].values()))

    def test_a_rider_reuses_the_mount_part_list_and_checks_each_png_again(self):
        pet = SimpleNamespace(slot='pet', id=3, item_added=True)
        manifest = Path(assets._mount_manifest('5'))
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"parts":{"7":{},"8":{}}}', encoding='utf-8')
        paths = [str(manifest)]
        for part in ('7.png', '8.png'):
            image = manifest.with_name(part)
            Image.new('RGB', (2, 2)).save(image)
            paths.append(str(image))
        for bone in (character_look.RIDER_BONES, '1-8-static'):
            pose = Path(assets._pose_path(bone))
            pose.write_bytes(self.pose.read_bytes())
            paths.append(str(pose))
        for skin in ('stance-8', '41', '42'):
            paths.extend(self._skin(skin))
        with patch.object(character_look, '_looks', {None: self.table}), \
                patch.object(character_look, 'mount_look', return_value={'bone': 5}), \
                patch.object(character_look, 'get_structure'):
            first = self._look(pet, 'dofus3', paths, 3, 2)
            self.assertTrue(first['files']['mount-5'])
            self.assertEqual(first, self._look(pet, 'dofus3', paths, 0, 0))
            Image.new('RGB', (7, 9)).save(manifest.with_name('8.png'))
            changed = self._look(pet, 'dofus3', paths, 0, 0)
            self.assertNotEqual(first['files']['mount-5'], changed['files']['mount-5'])

    def test_a_same_length_pose_is_checked_again_after_its_time_changes(self):
        self.assertTrue(assets.has_pose('dofus2-41'))
        original = self.pose.read_bytes()
        stamp = self.pose.stat().st_mtime_ns
        self.pose.write_bytes(b'!' + original[1:])
        os.utime(self.pose, ns=(stamp, stamp + 2_000_000_000))
        self.assertFalse(assets.has_pose('dofus2-41'))
        with patch.object(assets, 'open', wraps=open) as opened:
            self.assertFalse(assets.has_pose('dofus2-41'))
            opened.assert_not_called()
        self.pose.write_bytes(original + b' ')
        os.utime(self.pose, ns=(stamp, stamp + 2_000_000_000))
        self.assertTrue(assets.has_pose('dofus2-41'))
