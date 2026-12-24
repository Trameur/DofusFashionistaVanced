# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each pipeline reads the game's own files unless --community-sources sends it back to the outside ones."""
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'itemscraper')]
import client_data  # noqa: E402
import client_data_dofus2  # noqa: E402
import download_monster_images  # noqa: E402
import download_resource_icons  # noqa: E402
import get_equipments4  # noqa: E402
import update_all as updater  # noqa: E402
import update_data  # noqa: E402
import update_data_beta  # noqa: E402
import update_data_dofus2  # noqa: E402
import update_data_retro  # noqa: E402

VERSION = '3.8.4.9'


class AnImportFromTheClientTests(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def steps(self, module, setter, *argv, fails=False):
        steps = {}

        def run_step(label, command, cwd=None):
            steps[label] = [str(part) for part in command]
            if label == 'client/download' and '--out' in command and not fails:
                out = Path(command[command.index('--out') + 1])
                (out / 'img' / 'item').mkdir(parents=True)
                for name in getattr(module, 'LOCAL_RAW_FILES', ()) + ('MAPPED_ITEMS.json', 'MAPPED_SETS.json',
                                                                      'MAPPED_RECIPES.json'):
                    (out / name).write_text('[]', encoding='utf-8')
            return not fails, []
        patches = [mock.patch.object(module, 'run_step', side_effect=run_step),
                   mock.patch.object(module, 'ITEMSCRAPER', self.root / 'itemscraper'),
                   mock.patch.object(sys, 'argv', ['pipeline', *argv])]
        if setter:
            patches.append(mock.patch.object(module, setter, side_effect=lambda version: version))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            module.main()
        return steps

    def test_the_dofus3_and_beta_items_spells_and_pictures_come_from_the_client(self):
        for module, setter in ((update_data, 'set_version'), (update_data_beta, 'set_beta_version')):
            with self.subTest(module=module.__name__):
                self.setUp()
                steps = self.steps(module, setter, '--version', VERSION)
                raw = str((self.root / 'itemscraper' / 'raw' / VERSION).resolve())
                self.assertEqual('client/download', next(iter(steps)))
                self.assertNotIn('data/download', steps)
                self.assertNotIn('spells/download', steps)
                self.assertIn(raw, steps['items/download'])
                self.assertNotIn('--tag', steps['items/download'])
                self.assertIn('--first-hand', steps['item-images'])
                self.assertIn('--local-icons', steps['resource-icons'])
                self.assertEqual(raw, steps['monster-images'][-1])

    def test_without_a_version_the_client_of_the_current_one_is_read(self):
        for module, current in ((update_data, 'get_current_version'), (update_data_beta, 'get_current_beta_version'),
                                (update_data_dofus2, 'get_current_dofus2_version')):
            with self.subTest(module=module.__name__), mock.patch.object(module, current, return_value=VERSION):
                self.setUp()
                setter = {update_data: 'set_version', update_data_beta: 'set_beta_version',
                          update_data_dofus2: 'set_dofus2_version'}[module]
                self.assertIn(VERSION, self.steps(module, setter, '--skip-images')['client/download'])

    def test_the_community_sources_are_one_option_away(self):
        for module, setter in ((update_data, 'set_version'), (update_data_beta, 'set_beta_version'),
                               (update_data_dofus2, 'set_dofus2_version')):
            with self.subTest(module=module.__name__):
                self.setUp()
                steps = self.steps(module, setter, '--version', VERSION, '--community-sources')
                self.assertNotIn('client/download', steps)
                self.assertIn('data/download', steps)
                self.assertNotIn('--first-hand', steps['item-images'])
        with mock.patch.object(update_data_retro, 'export_lang_root', return_value='root'):
            steps = self.steps(update_data_retro, None, '--community-sources')
        for label in ('pets/scrape', 'drops/transform', 'monsters/grades'):
            self.assertNotIn('--from-client', steps[label])

    def test_an_extraction_of_ours_is_read_as_it_is(self):
        for module, setter in ((update_data, 'set_version'), (update_data_beta, 'set_beta_version')):
            with self.subTest(module=module.__name__):
                self.setUp()
                raw = self.root / 'itemscraper' / 'raw' / VERSION
                raw.mkdir(parents=True)
                for name in module.LOCAL_RAW_FILES + ('MAPPED_ITEMS.json', 'MAPPED_SETS.json', 'MAPPED_RECIPES.json'):
                    (raw / name).write_text('[]', encoding='utf-8')
                steps = self.steps(module, setter, '--version', VERSION, '--local-raw', str(raw))
                self.assertNotIn('client/download', steps)
                self.assertIn(str(raw.resolve()), steps['items/download'])

    def test_an_import_without_images_leaves_the_icon_bundles_out(self):
        steps = self.steps(update_data, 'set_version', '--version', VERSION, '--skip-images')
        self.assertIn('--no-icons', steps['client/download'])
        self.assertNotIn('item-images', steps)

    def test_each_pipeline_asks_the_reader_for_its_own_client(self):
        for module, setter, reader, version, game in (
                (update_data, 'set_version', client_data, VERSION, ('dofus3',)),
                (update_data_beta, 'set_beta_version', client_data, VERSION, ('beta',)),
                (update_data_dofus2, 'set_dofus2_version', client_data_dofus2, '2.73.3.14', ())):
            with self.subTest(module=module.__name__):
                self.setUp()
                command = self.steps(module, setter, '--version', version, '--skip-images')['client/download']
                with mock.patch.object(reader, 'extract', return_value=[]) as extract, \
                        contextlib.redirect_stdout(io.StringIO()):
                    reader.main(command[2:])
                self.assertEqual((*game, version, self.root / 'itemscraper' / 'raw' / version), extract.call_args.args)
                self.assertEqual({'icons': False}, extract.call_args.kwargs)

    def test_a_client_that_does_not_answer_stops_before_the_first_import_step(self):
        with self.assertRaises(SystemExit):
            self.steps(update_data, 'set_version', '--version', VERSION, fails=True)

    def test_the_dofus2_data_comes_from_the_client(self):
        steps = self.steps(update_data_dofus2, 'set_dofus2_version', '--version', '2.73.3.14')
        self.assertLessEqual({'client/download', 'items/transform', 'spells/transform'}, set(steps))
        self.assertFalse({'data/download', 'spells/download', 'spells/d2o-tables', 'craftjobs/jobs-table'} & set(steps))
        self.assertNotIn('--jobs-file', steps['craftjobs/transform'])
        self.assertIn('Jobs', client_data_dofus2.TABLES)
        for label, command in steps.items():
            with self.subTest(step=label):
                self.assertNotIn('itemscraper.download_raw_data', command)
        self.assertIn('--mapped-dir', steps['items/download'])
        self.assertIn('--first-hand', steps['item-images'])
        self.assertIn('--local-icons', steps['resource-icons'])

    def test_retro_asks_the_lang_files_for_its_pets_drops_and_grades(self):
        labels = ('pets/scrape', 'drops/transform', 'monsters/grades')
        with mock.patch.object(update_data_retro, 'export_lang_root', return_value='root'):
            steps = self.steps(update_data_retro, None)
        for label in labels:
            with self.subTest(step=label):
                self.assertIn('--from-client', steps[label])
        self.assertIn('--previous', steps['monsters/grades'])
        self.assertIn('--no-mirror', steps['spell-images'])

    def test_the_client_version_is_the_source_and_dofusdude_is_not_asked(self):
        catalog = {'games': {'dofus': {'platforms': {'windows': {'dofus3': '6.0_3.8.4.9', 'beta': '6.0_3.8.8.17',
                                                                 'main': '6.0_2.73.3.14'}}}}}
        fetched = []
        with mock.patch.object(updater, 'read_metadata', return_value={}), \
                mock.patch.object(updater, 'read_json', return_value={}), \
                mock.patch.object(updater, 'FROM_CLIENT', {'dofus3', 'beta', 'dofus2'}), \
                mock.patch.object(updater.importlib.util, 'find_spec', return_value=object()), \
                mock.patch.object(updater, 'fetch_json', side_effect=lambda url: fetched.append(url) or catalog):
            rows = [updater.probe(key) for key in ('dofus3', 'beta', 'dofus2')]
        self.assertEqual(['3.8.4.9', '3.8.8.17', '2.73.3.14'], [row['available'] for row in rows])
        self.assertEqual({updater.CYTRUS}, set(fetched))

    def test_the_worker_passes_the_choice_to_the_pipeline(self):
        job = self.root / 'job.json'
        for chosen in (True, False):
            with self.subTest(chosen=chosen):
                updater.write_json(job, {'key': 'dofus3', 'available': VERSION, 'images': True, 'timeout': 60,
                                         'source': {}, **({'from_client': True} if chosen else {})})
                seen = []
                pipeline = SimpleNamespace(__file__='update_data.py', main=lambda: seen.append(list(sys.argv)))
                with mock.patch.object(updater.importlib, 'import_module', return_value=pipeline), \
                        mock.patch.object(sys, 'argv', list(sys.argv)):
                    updater.worker(job)
                self.assertEqual(chosen, '--from-client' in seen[0])
                self.assertEqual(not chosen, '--community-sources' in seen[0])

    def test_the_launcher_reads_the_client_unless_told_otherwise(self):
        release = self.root / VERSION
        release.mkdir()
        every = {'dofus3', 'beta', 'dofus2', 'retro', 'retrobeta'}
        for argv, expected in (([], every), (['--community-sources'], set()),
                               (['--local-release', str(release)], every - {'dofus3'})):
            with self.subTest(argv=argv), mock.patch.object(updater, 'FROM_CLIENT', set()), \
                    mock.patch.object(updater, 'LOCAL_RELEASES', {}), \
                    mock.patch.object(updater, 'REPORTS', self.root / 'reports'), \
                    mock.patch.object(updater, 'show_versions') as shown, \
                    mock.patch.object(updater, 'discover', return_value=[
                        {'key': key, 'error': None} for key in ('dofus3', 'beta', 'dofus2', 'touch', 'retro', 'touchbeta', 'retrobeta')]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, updater.main(['--list', *argv]))
                self.assertEqual(expected, {row['key'] for row in shown.call_args.args[0] if row.get('from_client')})


class ThePicturesOfTheClientTests(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def picture(self, path, size):
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGBA', (size, size), (200, 10, 10, 255)).save(path)

    def test_a_monster_picture_is_found_under_its_drawing_number(self):
        self.picture(self.root / 'img' / 'monster' / '2x' / '900.png', 256)
        (self.root / 'monsters.json').write_text(json.dumps({'references': {'RefIds': [
            {'data': {'id': 31, 'gfxId': 900}}, {'data': {'id': 32, 'gfxId': 901}}]}}), encoding='utf-8')
        pictures = download_monster_images.client_pictures(str(self.root))
        self.assertEqual([31], list(pictures))
        with mock.patch.object(download_monster_images.image_guard, 'write_bytes',
                               side_effect=lambda path, content: Path(path).write_bytes(content)):
            self.assertEqual('ok', download_monster_images.fetch_one(None, 31, pictures[31], [str(self.root)]))
        with Image.open(os.path.join(self.root, '31.webp')) as stored:
            self.assertEqual((96, 96), stored.size)

    def test_a_resource_icon_is_read_in_the_folder_and_one_it_lacks_is_absent(self):
        self.picture(self.root / '1x' / '6017.png', 64)
        fetch = download_resource_icons.folder_fetch(str(self.root))
        self.assertEqual(200, fetch('https://example.test/img/item/6017-64.png')[0])
        self.assertEqual(404, fetch('https://example.test/img/item/6018-64.png')[0])
        self.picture(self.root / '51267.png', 60)
        for address in ('51267.png', '51267-64.png'):
            self.assertEqual(200, fetch('https://example.test/img/item/' + address)[0])

    def test_the_mirror_is_never_asked_for_a_first_hand_picture(self):
        mirror = 'https://mirror.example.test/img/item/6007-200.png'
        rows = [{'name_en': 'Gelano', 'w_type': 'Ring', 'image_url': mirror}]
        (self.root / 'items.json').write_text(json.dumps(rows), encoding='utf-8')
        for version, asked in (('dofus2', [get_equipments4.ANKAMA_DOFUS2_ICON % 6007]), ('dofus3', [])):
            with self.subTest(version=version):
                urls = []
                argv = ['get_equipments4.py', '--game-version', version, '--first-hand',
                        '--input-file', str(self.root / 'items.json')]
                with mock.patch.object(get_equipments4, 'fetch_image',
                                       side_effect=lambda _session, url: urls.append(url) or (None, False)), \
                        mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(0, get_equipments4.main())
                self.assertEqual(asked, urls)
