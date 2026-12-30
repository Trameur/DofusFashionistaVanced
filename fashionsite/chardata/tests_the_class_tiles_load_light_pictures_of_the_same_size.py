# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each class tile asks for a WebP that has the size of the PNG kept beside it and weighs less."""
import os

from django.test import SimpleTestCase
from PIL import Image

from chardata.home_view import quick_start_classes

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')


class TheTilesAskForTheLightPictureTests(SimpleTestCase):

    def test_every_tile_picture_is_a_lighter_copy_of_the_png(self):
        figures = {entry['key']: entry['figure'] for version in ('dofus3', 'beta')
                   for entry in quick_start_classes(version) if entry['figure']}
        self.assertGreaterEqual(len(figures), 19)
        for key, figure in figures.items():
            with self.subTest(character_class=key):
                self.assertTrue(figure.endswith('.webp'), figure)
                light = os.path.join(STATIC, *figure.split('/static/', 1)[1].split('/'))
                full = light[:-len('webp')] + 'png'
                self.assertLess(os.path.getsize(light), os.path.getsize(full))
                with Image.open(light) as copy, Image.open(full) as original:
                    self.assertEqual('WEBP', copy.format)
                    self.assertEqual(original.size, copy.size)
