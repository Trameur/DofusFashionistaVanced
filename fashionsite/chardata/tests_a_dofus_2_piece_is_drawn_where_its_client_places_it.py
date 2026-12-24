# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Unpacks made up Dofus 2 skins and reads their pieces and places."""

import os
import struct
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from PIL import Image

VECTOR = ('<svg height="%spx" width="%spx" xmlns="http://www.w3.org/2000/svg">'
          '<g transform="matrix(1.0, 0.0, 0.0, 1.0, 12.5, 30.0)"></g></svg>')


def _text(value):
    return struct.pack('>H', len(value)) + value.encode()


def _skin(content, *names):
    return b'\x4c\x01' + struct.pack('>II', 25, len(names)) + b''.join(_text(name) for name in names) + content


class ADofus2PieceIsDrawnWhereItsClientPlacesIt(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
        with mock.patch.object(sys, 'path', [folder] + sys.path):
            import bake_dofus2_skins
        cls.baker = bake_dofus2_skins

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.vectors, self.pictures = self.folder / 'vectors', self.folder / 'pictures'

    def _export(self, name, height=8, width=6, colour=(200, 0, 0, 255), glow=0):
        for folder in (self.vectors, self.pictures):
            (folder / name).mkdir(parents=True)
        (self.vectors / name / '1.svg').write_text(VECTOR % (height, width), encoding='utf-8')
        Image.new('RGBA', (int(width + glow * 2) * 4, int(height + glow * 2) * 4), colour).save(self.pictures / name / '1.png')

    def test_the_flash_file_follows_the_names(self):
        self.assertEqual(self.baker.flash_of(_skin(b'CWS', 'Chapeau_1', 'Chapeau_2')),
                         (['Chapeau_1', 'Chapeau_2'], b'CWS'))
        with self.assertRaises(ValueError):
            self.baker.flash_of(b'CWS')

    def test_the_archives_are_read_one_after_the_other(self):
        sprites = self.folder / 'content' / 'gfx' / 'sprites'
        sprites.mkdir(parents=True)
        archives = {'skins.d2p': (b'..one', {'link': 'skins_1.d2p'}, {'7.swl': (2, 3)}),
                    'skins_1.d2p': (b'twoold', {}, {'8.swl': (0, 3), '7.swl': (3, 3)})}
        for name in archives:
            (sprites / name).write_bytes(b'')
        with mock.patch.object(self.baker, 'read_d2p', side_effect=lambda path: archives[path.name]):
            self.assertEqual(self.baker.client_skins(self.folder, [7, 8, 9]), {7: b'one', 8: b'two'})

    def test_a_piece_is_placed_in_the_units_of_the_preview(self):
        self._export('DefineSprite_4_Chapeau_1')
        image, place = self.baker.pieces_of(self.vectors, self.pictures)['Chapeau_1']
        self.assertEqual(place, {'x': -12.5, 'y': 30, 'w': 28, 'h': 36, 'ppu': 4})
        self.assertEqual((image.size, image.getpixel((1, 1))[3], image.getpixel((2, 2))),
                         ((28, 36), 0, (200, 0, 0, 255)))

    def test_a_glow_does_not_move_the_piece(self):
        self._export('DefineSprite_4_Chapeau_1', glow=5)
        self.assertEqual(self.baker.pieces_of(self.vectors, self.pictures)['Chapeau_1'][1],
                         {'x': -17.5, 'y': 35, 'w': 68, 'h': 76, 'ppu': 4})

    def test_what_cannot_be_worn_is_left_out(self):
        self._export('DefineSprite_1')
        self._export('DefineSprite_2_Color_1_Chapeau_1')
        self._export('DefineSprite_6_Symbole 9')
        self._export('DefineSprite_3_Chapeau_2', colour=(0, 0, 0, 0))
        self._export('DefineSprite_5_Chapeau_3', height=900)
        self.assertEqual(self.baker.pieces_of(self.vectors, self.pictures), {})

    def test_a_part_made_for_one_class_is_kept_with_the_piece(self):
        self._export('DefineSprite_4_Chapeau_121_1')
        self.assertEqual(['Chapeau_121_1'], list(self.baker.pieces_of(self.vectors, self.pictures)))

    def test_a_piece_the_player_tints_is_told_from_its_names(self):
        for name, tinted in (('Color_1_Cape_1', True), ('ColorGray_3_Cape_1', True), ('Cape_1', False)):
            with self.subTest(name=name):
                self.assertEqual(bool(self.baker.TINTED.match(name)), tinted)

    def _drawn_by(self, *options):
        packed = {7: _skin(b'CWS', 'Cape_1'), 8: _skin(b'CWS', 'Cape_1'), 9: _skin(b'CWS', 'Color_1_Cape_1')}
        written, self.asked = [], []

        def export(command, **_):
            self.asked.append(command[command.index('-format') + 1])
            for flash in Path(command[-1]).iterdir():
                (Path(command[-2]) / flash.name).mkdir(parents=True)

        with mock.patch.object(sys, 'argv', ['bake', '--raw-dir', 'raw', '--ffdec-jar', 'jar',
                                             '--out', str(self.folder), *options]), \
                mock.patch.object(self.baker, 'worn_numbers', return_value=[7, 8, 9]), \
                mock.patch.object(self.baker, 'client_skins', return_value=packed), \
                mock.patch.object(self.baker, 'pieces_of', return_value={'Cape_1': None}), \
                mock.patch.object(self.baker, 'write_skin', side_effect=lambda _, folder, _emptied: written.append(folder)), \
                mock.patch.object(self.baker.subprocess, 'run', side_effect=export), \
                mock.patch('builtins.print'):
            self.baker.main()
        return [os.path.basename(folder) for folder in written]

    def test_a_run_that_was_stopped_goes_on(self):
        self.assertEqual(self._drawn_by(), ['dofus2-7', 'dofus2-8'])
        self.assertEqual(self.asked, ['sprite:svg', 'sprite:png'])
        done = self.folder / 'dofus2-7'
        done.mkdir()
        self.assertEqual(self._drawn_by(), ['dofus2-7', 'dofus2-8'])
        (done / ('parts-v%d.json' % self.baker.SKIN_FORMAT)).write_text('{}')
        self.assertEqual(self._drawn_by(), ['dofus2-8'])
        self.assertEqual(self._drawn_by('--again'), ['dofus2-7', 'dofus2-8'])
