# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A global exo sits on no piece: allowing transcendence runes never makes its build impossible, nor costs it a rune."""

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, piece, stat_value
from chardata.transcendence_fixtures import exo_input
from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION

GLOBAL = {'ap_exo': True, 'mp_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL}


class AGlobalExoLeavesEveryPieceToTheRunesTests(BetaModelTestCase):

    def solved(self, runes, **exos):
        model = SmallModel([piece('Hat', {})])
        self.solve(model, exo_input({'vit': 1}, runes, **exos))
        return model

    def test_one_piece_is_enough_for_two_global_exos_with_runes_on_and_off(self):
        for runes in (0, 1, 3):
            with self.subTest(runes=runes):
                model = self.solved(runes, **GLOBAL)
                self.assertEqual((1, 1), (stat_value(model, 'ap'), stat_value(model, 'mp')))

    def test_the_piece_still_takes_its_rune(self):
        plain, exoed = self.solved(1), self.solved(1, **GLOBAL)
        self.assertEqual(1, len(plain.chosen_transcendences()))
        self.assertEqual(plain.chosen_transcendences(), exoed.chosen_transcendences())
