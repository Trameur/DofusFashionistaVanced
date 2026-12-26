# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Monster pictures come from the client of their own game, and an update only adds the missing ones."""
import contextlib
import hashlib
import io
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase
from PIL import Image

from chardata import encyclopedia_view
from chardata.tests_an_import_from_the_client_asks_no_other_source import AnImportFromTheClientTests, VERSION
from chardata.tests_the_client_files_give_the_tables_the_import_reads import _d2p

import client_data_dofus2
import client_items
import cytrus_cdn
import download_monster_images
import image_guard
import update_data
import update_data_beta
import update_data_dofus2


class AnUpdateAddsTheMissingMonsterPicturesTests(SimpleTestCase):

    steps = AnImportFromTheClientTests.steps

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_the_pictures_are_read_once_the_monsters_of_the_new_version_are_stored(self):
        for module, setter, last in ((update_data, 'set_version', 'monster-spells'),
                                     (update_data_beta, 'set_beta_version', 'monster-spells'),
                                     (update_data_dofus2, 'set_dofus2_version', 'monsters/spells')):
            with self.subTest(module=module.__name__):
                self.setUp()
                order = list(self.steps(module, setter, '--version', VERSION))
                self.assertLess(order.index('drops/store'), order.index('monster-images'))
                self.assertLess(order.index(last), order.index('monster-images'))

    def test_the_dofus2_step_reads_its_own_client_and_nothing_else(self):
        steps = self.steps(update_data_dofus2, 'set_dofus2_version', '--version', '2.73.3.14')
        self.assertEqual(['--game-version', 'dofus2', '--client-dir',
                          str(self.root / 'itemscraper' / 'raw' / '2.73.3.14')], steps['monster-images'][2:])
        self.setUp()
        steps = self.steps(update_data_dofus2, 'set_dofus2_version', '--version', '2.73.3.14', '--community-sources')
        self.assertNotIn('monster-images', steps)

    def test_the_dofus2_client_gives_the_item_and_monster_pictures(self):
        archives = {client_data_dofus2.ITEM_ICONS: _d2p({'6007.png': b'item'}),
                    client_data_dofus2.MONSTER_ICONS: _d2p({'31.png': b'larva'}, 'monsters0_1.d2p'),
                    'content/gfx/monsters/monsters0_1.d2p': _d2p({'5219.png': b'arachnee'})}
        self.assertLessEqual({client_data_dofus2.ITEM_ICONS, client_data_dofus2.MONSTER_ICONS},
                             set(client_data_dofus2.client_files()))
        with mock.patch.object(client_data_dofus2, 'TABLES', ()), \
                mock.patch.object(client_data_dofus2, 'LANGUAGES', ()), \
                mock.patch.object(client_items, 'map_release', return_value={}), \
                mock.patch.object(cytrus_cdn, 'find_file', side_effect=lambda _m, name: {'name': name, 'size': 1}), \
                contextlib.redirect_stdout(io.StringIO()):
            client_data_dofus2.extract('2.73.3.14', self.root, download_manifest=lambda *_: b'',
                                       fetch_file=lambda entry: archives[entry['name']])
        self.assertEqual(b'item', (self.root / 'img' / 'item' / '6007.png').read_bytes())
        self.assertEqual({31: b'larva', 5219: b'arachnee'},
                         {ident: Path(path).read_bytes() for ident, path in
                          download_monster_images.dofus2_client_pictures(str(self.root)).items()})

    def test_the_question_mark_of_the_dofus2_client_is_not_a_picture(self):
        pictures = self.root / 'img' / 'monster'
        pictures.mkdir(parents=True)
        (pictures / '31.png').write_bytes(b'larva')
        (pictures / '7976.png').write_bytes(b'?')
        with mock.patch.object(download_monster_images, 'DOFUS2_PLACEHOLDER_SHA256',
                               hashlib.sha256(b'?').hexdigest()):
            self.assertEqual([31], list(download_monster_images.dofus2_client_pictures(str(self.root))))

    def test_a_stored_picture_is_copied_to_the_folder_that_lacks_it_and_never_encoded_again(self):
        first, second = self.root / 'first', self.root / 'second'
        first.mkdir()
        second.mkdir()
        Image.new('RGB', (96, 96), (10, 200, 10)).save(first / '31.webp', 'WEBP', quality=40)
        stored = (first / '31.webp').read_bytes()
        source = self.root / '31.png'
        Image.new('RGB', (128, 128), (200, 10, 10)).save(source)
        self.assertEqual('skip', download_monster_images.fetch_one(None, 31, str(source), [str(first), str(second)]))
        self.assertEqual([stored, stored], [(folder / '31.webp').read_bytes() for folder in (first, second)])

    def test_a_picture_cut_while_it_is_written_is_not_taken_for_a_stored_one(self):
        with mock.patch.object(image_guard.os, 'replace', side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            image_guard.write_bytes(str(self.root / '31.webp'), b'half')
        self.assertFalse((self.root / '31.webp').exists())

    def test_dofus2_is_refused_without_its_client(self):
        with mock.patch.object(sys, 'argv', ['download_monster_images.py', '--game-version', 'dofus2']), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            download_monster_images.main()


class AMonsterShowsThePictureOfItsOwnGameTests(SimpleTestCase):

    def test_fewer_than_one_monster_in_a_hundred_has_no_picture(self):
        for version in encyclopedia_view._MONSTER_IMAGE_DIRS:
            monsters = encyclopedia_view._get_monster_index(version, 'en')
            missing = [entry['id'] for entry in monsters
                       if encyclopedia_view._monster_image_url(version, entry['id']) is None]
            with self.subTest(version=version):
                self.assertTrue(monsters)
                self.assertLess(len(missing) * 100, len(monsters), missing[:20])

    def test_a_dofus2_monster_does_not_borrow_the_dofus3_picture(self):
        self.assertIn('monsters/dofus2/96/31.webp', encyclopedia_view._monster_image_url('dofus2', 31))
