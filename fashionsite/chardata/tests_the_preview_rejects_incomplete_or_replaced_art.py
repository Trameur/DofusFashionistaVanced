import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory, TestCase, override_settings
from PIL import Image

from chardata import character_assets as assets
from chardata import character_look, solution_view


@override_settings(CHARACTER_PREVIEW=True, CHARACTER_BUNDLE_DIR=None)
class PreviewFileTests(TestCase):

    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        settings = override_settings(CHARACTER_CACHE_DIR=cache.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.manifest = Path(assets._manifest_path('42'))
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text('{"Body":[{"w":2,"h":2,"ppu":1}]}', encoding='utf-8')
        self.sheet = self.manifest.with_name('atlas.webp')
        Image.new('RGB', (2, 2)).save(self.sheet)
        self.look = {'bones': 'test', 'body': 42}
        self.look['files'] = assets.look_files(self.look)

    def test_a_replacement_sheet_or_manifest_invalidates_both_preloads(self):
        links = assets.preload_links(self.look)
        urls = [row['url'] for row in links if '/parts/' in row['url']]
        self.assertEqual(len(urls), 2)
        for url in urls:
            self.assertTrue(url.startswith('/character/parts/42/'))
            self.assertTrue(url.endswith('&art=' + self.look['files']['42']))
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('immutable', response['Cache-Control'])
            if url.split('?')[0].endswith('.json'):
                self.assertEqual(response.json(), json.loads(self.manifest.read_bytes()))
            response.close()
        for path in (self.sheet, self.manifest):
            before = path.read_bytes()
            if path == self.sheet:
                Image.new('RGB', (16, 16), 'green').save(path)
            else:
                path.write_bytes(before + b' ')
            self.assertNotEqual(assets.look_files(self.look)['42'], self.look['files']['42'])
            for url in urls:
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Cache-Control'], 'no-store')
                response.close()
            path.write_bytes(before)
            self.look['files'] = assets.look_files(self.look)
            urls = [row['url'] for row in assets.preload_links(self.look) if '/parts/' in row['url']]

    def test_every_mount_file_changes_address_together_and_a_cut_file_is_never_served(self):
        manifest = Path(assets._mount_manifest('8'))
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"parts":{"7":{"w":2}},"orientations":{"1":[]}}', encoding='utf-8')
        part = manifest.with_name('7.png')
        Image.new('RGB', (2, 2)).save(part)
        root = '/character/mount/8/'
        self.look['mount'] = {'bone': 8}
        self.look['files'] = assets.look_files(self.look)
        version = self.look['files']['mount-8']
        self.assertTrue(version)
        url, = [row['url'] for row in assets.preload_links(self.look) if '/mount/' in row['url']]
        self.assertTrue(url.startswith(root + manifest.name + '?v='))
        self.assertTrue(url.endswith('&art=' + version))
        urls = (url, url.replace(manifest.name, '7.png'))
        for address in urls:
            response = self.client.get(address)
            self.assertIn('immutable', response['Cache-Control'])
            response.close()
        Image.new('RGB', (3, 5)).save(part)
        updated = assets.look_files(self.look)['mount-8']
        self.assertNotEqual(updated, version)
        for address in urls:
            response = self.client.get(address)
            self.assertEqual(response['Cache-Control'], 'no-store')
            response.close()
        manifest.write_bytes(manifest.read_bytes() + b' ')
        self.assertNotEqual(assets.look_files(self.look)['mount-8'], updated)
        part.write_bytes(part.read_bytes()[:-2])
        self.assertEqual(self.client.get(root + '7.png').status_code, 404)
        self.assertEqual(self.client.get(root + 'parts.json').status_code, 404)

    def test_the_report_counts_only_complete_pairs(self):
        with patch.object(assets, 'expected_skins', return_value={'42'}):
            self.assertEqual(assets.cache_report()['baked'], 1)
            for path in (self.sheet, self.manifest):
                before = path.read_bytes()
                for bad in (b'', before[:-1], None):
                    with self.subTest(path=path.name, bad=bad):
                        if bad is None:
                            path.unlink()
                        else:
                            path.write_bytes(bad)
                        self.assertFalse(assets.has_skin('42'))
                        self.assertEqual(assets.cache_report()['missing'], ['42'])
                path.write_bytes(before)
            self.manifest.write_bytes(self.manifest.read_bytes() + b' ')
            with patch.object(assets, 'open', side_effect=PermissionError):
                self.assertEqual(assets.cache_report()['baked'], 0)

    def test_an_incomplete_version_specific_sheet_does_not_replace_the_shared_one(self):
        own = Path(assets._manifest_path('dofus2-42'))
        own.parent.mkdir()
        own.write_bytes(self.manifest.read_bytes())
        self.assertEqual(character_look.art_of(42, 'dofus2'), 42)
        atlas = own.with_name('atlas.webp')
        atlas.write_bytes(self.sheet.read_bytes())
        self.assertEqual(character_look.art_of(42, 'dofus2'), 'dofus2-42')
        atlas.write_bytes(atlas.read_bytes()[:-1])
        self.assertEqual(character_look.art_of(42, 'dofus2'), 42)

    def test_a_cut_pose_is_not_an_immutable_success(self):
        pose = Path(assets._pose_path('test'))
        pose.parent.mkdir()
        pose.write_bytes(b'{"orientations":')
        self.assertFalse(assets.has_pose('test'))
        self.assertEqual(self.client.get('/character/poses/test.json').status_code, 404)

    def test_unreadable_class_and_coverage_tables_leave_a_usable_colour_endpoint(self):
        char = SimpleNamespace(char_class='Iop', gender=0, colors='', hidden_parts='', save=lambda **kw: None)
        worn = SimpleNamespace(item_list=[SimpleNamespace(slot='hat', id=3, item_added=True)])
        table = {'8-0': {'body': 42, 'head': 43, 'scale': 53}}
        for looks in ({}, {None: table}):
            for error in (PermissionError, FileNotFoundError, json.JSONDecodeError('cut', '', 0)):
                with self.subTest(error=error, looks=looks), \
                        patch.multiple(character_look, _looks=looks, _covers=None), \
                        patch.object(character_look, 'open', side_effect=error), \
                        patch.object(character_look, 'get_structure') as items, \
                        patch.object(solution_view, 'get_char_or_raise', return_value=char), \
                        patch.object(solution_view, 'get_solution', return_value=worn):
                    items.return_value.get_item_by_id.return_value = SimpleNamespace(skin=12)
                    self.assertIsNone(character_look.get_character_look(char, worn))
                    request = RequestFactory().post('/', {'colors': ''})
                    response = solution_view.set_char_colors(request, 1)
                    self.assertEqual(json.loads(response.content), {})
