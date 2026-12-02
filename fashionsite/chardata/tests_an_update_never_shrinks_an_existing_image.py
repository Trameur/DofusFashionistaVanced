# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An update writes new images and larger ones, never a smaller image over a stored one."""
import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'itemscraper'))
import get_equipments4  # noqa: E402
import image_guard  # noqa: E402
import update_all  # noqa: E402


def png(width, height=None, colour=(255, 0, 0, 255)):
    out = io.BytesIO()
    Image.new('RGBA', (width, height or width), colour).save(out, format='PNG')
    return out.getvalue()


class AnUpdateNeverShrinksAnExistingImage(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.log = self.folder / 'kept.txt'
        patch = mock.patch.dict(os.environ, {image_guard.SKIPPED_FILE_ENV: str(self.log)})
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, width, height=None):
        path = self.folder / name
        path.write_bytes(png(width, height))
        return path

    def size(self, path):
        return image_guard.size_of(path)

    def test_a_new_file_is_written(self):
        path = self.folder / 'new.png'
        self.assertTrue(image_guard.write_bytes(path, png(64)))
        self.assertEqual(self.size(path), (64, 64))
        self.assertFalse(self.log.exists())

    def test_a_larger_or_equal_replacement_is_written(self):
        path = self.write('item.png', 64)
        self.assertTrue(image_guard.write_bytes(path, png(128)))
        self.assertEqual(self.size(path), (128, 128))
        self.assertTrue(image_guard.write_bytes(path, png(128, colour=(0, 255, 0, 255))))
        self.assertEqual(Image.open(path).convert('RGBA').getpixel((0, 0)), (0, 255, 0, 255))
        self.assertFalse(self.log.exists())

    def test_a_smaller_replacement_is_skipped_and_reported(self):
        path = self.write('Guira Hammer.png', 124)
        before = path.read_bytes()
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            self.assertFalse(image_guard.write_bytes(path, png(64)))
        self.assertEqual(path.read_bytes(), before)
        line = self.log.read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(line), 1)
        self.assertIn('Guira Hammer.png', line[0])
        self.assertIn('stored 124x124, update 64x64', line[0])
        self.assertIn(line[0], shown.getvalue())

    def test_one_smaller_dimension_is_enough_to_skip(self):
        path = self.write('wide.png', 100, 50)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(image_guard.write_bytes(path, png(200, 40)))
        self.assertEqual(self.size(path), (100, 50))

    def test_saved_and_copied_pictures_follow_the_same_rule(self):
        stored = self.write('spell.png', 96)
        source = self.write('source.png', 48)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(image_guard.save(Image.new('RGBA', (48, 48)), stored))
            self.assertFalse(image_guard.copy(source, stored))
        self.assertEqual(self.size(stored), (96, 96))
        self.assertTrue(image_guard.save(Image.new('RGBA', (96, 96)), self.folder / 'fresh.png'))
        self.assertTrue(image_guard.copy(stored, self.folder / 'copy.png'))
        self.assertEqual(len(self.log.read_text(encoding='utf-8').splitlines()), 2)

    def test_the_item_download_keeps_the_stored_picture(self):
        path = self.write('Mister Penguin Chain.png', 124)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(get_equipments4.store_image(png(64), str(path)))
            self.assertTrue(get_equipments4.store_image(png(128), str(path)))
        self.assertEqual(self.size(path), (128, 128))

    def test_the_run_report_lists_each_kept_file_and_counts_them(self):
        path = self.write('Wings.png', 124)
        with contextlib.redirect_stdout(io.StringIO()):
            image_guard.write_bytes(path, png(64))
            image_guard.write_bytes(path, png(64))
            image_guard.write_bytes(self.write('Escutcheon.png', 124), png(64))
        run = {'kept_images': self.log, 'report': {}}
        update_all.record_kept_images(run)
        kept = run['report']['kept_images']
        self.assertEqual(len(kept), 2)
        text = update_all.report_markdown({'status': update_all.IMPORTED, 'directory': 'report',
                                           'versions': [], 'checks': [], 'kept_images': kept})
        self.assertIn(': 2\n', text)
        self.assertIn('Wings.png', text)
        self.assertIn('Escutcheon.png', text)
