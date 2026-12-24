# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Bakes a small made up Touch skin and reads the drawing and its place."""

import json
import os
import sys
import tempfile
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from PIL import Image

from chardata.character_assets import ATLAS_NAME, SKIN_FORMAT

RED, GREEN = (200, 0, 0, 255), (0, 200, 0, 255)


def _shape(left):
    return {'isGraphic': True, 'x': 5, 'y': 5, 'w': 10, 'h': 10, 'sx': left, 'sy': 0, 'sw': 20, 'sh': 20}


def _drawing(name, *children):
    return {'className': name, 'children': [
        {'id': symbol, 'frames': [first], 'transforms': [transform], 'colors': [colour]}
        for symbol, first, transform, colour in children]}


PLACEMENT = {
    'symbols': {
        '1': _shape(0), '2': _shape(20),
        '3': _drawing('Chapeau_1', (1, 0, 0, 0), (2, 0, 1, 1), (99, 0, 0, 0), (1, 4, 2, 0)),
        '4': _drawing('Chapeau_2'),
        '5': _drawing('Tete_1', (1, 0, 0, 0)),
    },
    'transforms': [[1, 0, 0, 1, 0, 0], [1, 0, 0, 1, 10, 0], [1, 0, 0, 1, 500, 500]],
    'colors': [[1, 1, 1, 1, 0, 0, 0, 0], [1, 0.5, 1, 1, 0, 0, 0.2, 0]],
}


class ATouchPieceIsDrawnWhereItsClientPlacesIt(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
        with mock.patch.object(sys, 'path', [folder] + sys.path):
            import bake_touch_skins
        cls.baker = bake_touch_skins
        atlas = Image.new('RGBA', (40, 20), RED)
        atlas.paste(GREEN, (20, 0, 40, 20))
        with tempfile.TemporaryDirectory() as temporary:
            cls.names = bake_touch_skins.bake(PLACEMENT, atlas, temporary)
            with open(os.path.join(temporary, 'parts-v%d.json' % SKIN_FORMAT), encoding='utf-8') as handle:
                cls.places = json.load(handle)
            with Image.open(os.path.join(temporary, ATLAS_NAME)) as sheet:
                cls.sheet = sheet.convert('RGBA')

    def test_only_worn_pieces_are_kept_and_an_empty_one_hides_its_node(self):
        self.assertEqual((self.names, list(self.places)), (['Chapeau_1'], ['Chapeau_1', 'Chapeau_2']))
        self.assertEqual([], self.places['Chapeau_2'])

    def test_the_place_is_the_first_frame_in_the_units_of_the_preview(self):
        place = self.places['Chapeau_1']
        self.assertEqual({key: place[key] for key in ('x', 'y', 'w', 'h', 'ppu')},
                         {'x': -5, 'y': 5, 'w': 84, 'h': 44, 'ppu': 4})

    def test_each_shape_is_at_its_place_with_its_colour(self):
        place = self.places['Chapeau_1']
        seen = [self.sheet.getpixel((place['sx'] + across, place['sy'] + 22)) for across in (22, 62)]
        self.assertEqual(seen, [RED, (0, 100, 51, 255)])

    def _drawn(self, **effect):
        placement = {'symbols': {'1': _shape(0), '2': _shape(20), '3': _drawing('Chapeau_1', (2, 0, 0, 0), (1, 0, 0, 0))},
                     'transforms': [[1, 0, 0, 1, 0, 0]], 'colors': [[1, 1, 1, 1, 0, 0, 0, 0]]}
        placement['symbols']['3']['children'][0].update(effect)
        atlas = Image.new('RGBA', (40, 20), RED)
        atlas.paste((100, 100, 0, 255), (20, 0, 40, 20))
        return self.baker.draw(placement, atlas, 3)[0].getpixel((22, 22))

    def test_the_first_shape_listed_covers_the_next_ones(self):
        self.assertEqual(self._drawn(), (100, 100, 0, 255))

    def test_a_glow_adds_its_light_to_what_it_covers(self):
        self.assertEqual(self._drawn(blendModes=[8]), (255, 100, 0, 255))
        self.assertEqual(self._drawn(blendModes=[3]), (78, 0, 0, 255))

    def test_a_filter_recolours_what_it_is_put_on(self):
        swapped = [0, 0, 1, 0, 9, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0]
        self.assertEqual(self._drawn(filters=[[{'type': 'color matrix', 'matrix': swapped}]]), (9, 100, 100, 255))

    def test_the_skins_to_bake_are_the_ones_the_decisions_name(self):
        decisions = {'touch': {'1': {'skin': 'touch-12'}, '2': {'skin': 7}, '3': {'skin': None},
                               '4': {'skin': 'touch-3'}, '5': {'skin': 'touch-12'}}}
        self.assertEqual(self.baker.own_skins(decisions), [3, 12])
