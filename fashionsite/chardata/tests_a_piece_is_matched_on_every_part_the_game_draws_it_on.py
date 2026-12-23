# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Which skins the icon matcher offers to each kind of piece."""

import os
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from PIL import Image

PARTS = {11: ['Cape_1', 'CapeBas_1'], 12: ['Sac_1', 'Sac_5'], 13: ['Bouclier_1', 'Sac_1'], 14: ['Tete_1'],
         15: ['Chapeau_1', 'ChapeauB_1'], 16: ['Masque_1', 'MasqueB_1'], 17: ['Bandeau_1', 'BandeauB_1'],
         18: ['AileD_1', 'AileG_1'], 19: ['Cole_1', 'ColeUL_1'],
         20: ['Thorax_1', 'Cole_1', 'Sac_1'], 21: ['Crane_1', 'Masque_1']}


class FakeSkin(object):

    def __init__(self, path):
        self.id = int(os.path.basename(path)[5:-7])

    def part_names(self):
        return PARTS[self.id]


def _matcher():
    folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
    with mock.patch.object(sys, 'path', [folder] + sys.path):
        import match_item_skins
    return match_item_skins


class APieceIsMatchedOnEveryPartTheGameDrawsItOn(SimpleTestCase):

    def setUp(self):
        self.drawn = []
        renderer = SimpleNamespace(Skin=FakeSkin, rasterise=self._rasterise)
        with tempfile.TemporaryDirectory() as folder:
            for skin in PARTS:
                open(os.path.join(folder, 'skin_%d.bundle' % skin), 'w').close()
            self.found = {kind: [skin for skin, _ in skins]
                          for kind, skins in _matcher().read_skins(folder, renderer).items()}

    def _rasterise(self, skin, part, size, scale):
        self.drawn.append((skin.id, part))
        return Image.new('RGBA', (8, 8), (200, 40, 40, 255))

    def test_a_cloak_is_compared_with_capes_bags_wings_and_collars(self):
        self.assertEqual(self.found['Cloak'], [11, 12, 13, 18, 19])

    def test_a_hat_is_compared_with_hats_masks_and_headbands(self):
        self.assertEqual(self.found['Hat'], [15, 16, 17])

    def test_the_mask_or_bag_of_a_body_is_not_a_piece(self):
        self.assertFalse({20, 21} & {skin for skin, _ in self.drawn})

    def test_a_skin_that_draws_two_kinds_is_offered_to_both(self):
        self.assertEqual(self.found['Shield'], [13])

    def test_only_the_piece_itself_is_compared(self):
        behind = {'ChapeauB_1', 'CapeBas_1', 'MasqueB_1', 'BandeauB_1', 'ColeUL_1'}
        self.assertFalse(behind & {part for _, part in self.drawn})
