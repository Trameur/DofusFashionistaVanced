# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Puts one drawing of the Dofus 2 client in the cache and dresses each version."""

import os
import tempfile
from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings
from PIL import Image

from chardata import character_assets
from chardata.character_look import get_character_look
from fashionistapulp.structure import get_structure


def _hat(version):
    structure = get_structure(version)
    return min((item for item in structure.get_items_list()
                if isinstance(item.skin, int) and structure.get_type_name_by_id(item.type) == 'Hat'),
               key=lambda item: item.id)


def _drawn(version, item):
    char = SimpleNamespace(char_class='Iop', gender=0, colors='', hidden_parts='')
    worn = SimpleNamespace(item_list=[SimpleNamespace(slot='hat', id=item.id, item_added=True)])
    return get_character_look(char, worn, version)['gear']['Chapeau']


@override_settings(CHARACTER_PREVIEW=True, CHARACTER_BUNDLE_DIR=None)
class AVersionIsDrawnWithTheArtOfItsOwnClient(SimpleTestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name
        change = override_settings(CHARACTER_CACHE_DIR=temporary.name)
        change.enable()
        self.addCleanup(change.disable)

    def _bake(self, skin):
        folder = os.path.join(self.folder, 'parts', skin)
        os.makedirs(folder)
        with open(os.path.join(folder, 'parts-v%d.json' % character_assets.SKIN_FORMAT), 'w') as handle:
            handle.write('{"Chapeau_1": [{"w": 1, "h": 1, "ppu": 1}]}')
        Image.new('RGB', (1, 1)).save(os.path.join(folder, character_assets.ATLAS_NAME))

    def test_dofus_2_and_touch_wear_the_dofus_2_drawing(self):
        for version in ('dofus2', 'touch', 'touchbeta'):
            with self.subTest(version=version):
                hat = _hat(version)
                own = 'dofus2-%d' % hat.skin
                if not character_assets.has_skin(own):
                    self._bake(own)
                self.assertEqual(_drawn(version, hat), own)

    def test_a_piece_without_one_keeps_the_dofus_3_drawing(self):
        for version in ('dofus2', 'touch', 'touchbeta'):
            with self.subTest(version=version):
                hat = _hat(version)
                self.assertEqual(_drawn(version, hat), hat.skin)

    def test_dofus_3_and_its_beta_never_wear_it(self):
        for version in ('dofus3', 'beta'):
            with self.subTest(version=version):
                hat = _hat(version)
                if not character_assets.has_skin('dofus2-%d' % hat.skin):
                    self._bake('dofus2-%d' % hat.skin)
                self.assertEqual(_drawn(version, hat), hat.skin)
