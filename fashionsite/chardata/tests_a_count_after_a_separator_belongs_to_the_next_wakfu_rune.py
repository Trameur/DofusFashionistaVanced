# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import unittest

from chardata import wakfu_text_build
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class CountsBetweenRunesTests(ResultPageCase):

    def runes(self, written):
        draft = wakfu_text_build.read('Iop 110\nGobball Amulet\nRunes: ' + written)
        self.assertEqual([], draft.left)
        shards = get_structure('wakfu').shards
        return [shards[ident].names['en'] for _colour, ident, _tier in draft.pieces[0].runes]

    def test_the_prefix_repeats_melee_mastery(self):
        for written in ('Lock, 2x Melee Mastery', 'Lock; x2 Melee Mastery',
                        'Lock | 2x blue Melee Mastery', 'Lock, 2 Melee Mastery'):
            with self.subTest(written=written):
                self.assertEqual(['Lock', 'Melee Mastery', 'Melee Mastery'], self.runes(written))

    def test_a_suffix_still_repeats_lock(self):
        for written in ('Lock x2, Melee Mastery', 'Lock 2x, Melee Mastery', '2x Lock, Melee Mastery',
                        'Lock (x2), Melee Mastery', 'Lock, x2, Melee Mastery'):
            self.assertEqual(['Lock', 'Lock', 'Melee Mastery'], self.runes(written))
