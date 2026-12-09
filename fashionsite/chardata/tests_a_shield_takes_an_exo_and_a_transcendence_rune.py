# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A shield is a forgeable piece: it holds an exo point or a transcendence rune in the solver."""

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, piece, stat_value
from chardata.transcendence_fixtures import exo_input, exo_value, plain_piece, trans_input


class AShieldTakesAnExoAndATranscendenceRuneTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.shield = plain_piece('Shield', {})

    def test_a_lone_shield_takes_a_transcendence_rune(self):
        model = SmallModel([self.shield])
        self.solve(model, trans_input({'vit': 1}, 1))
        self.assertIn(self.shield.id, model.transcendence_candidates)
        self.assertEqual(1, len(model.chosen_transcendences()))
        self.assertGreater(stat_value(model, 'vit'), 0)

    def test_a_shield_and_a_hat_take_the_exo_and_a_rune(self):
        model = SmallModel([self.shield, piece('Hat', {})])
        self.solve(model, exo_input({'ap': 1000, 'vit': 1}, 1, ap_exo=True))
        self.assertEqual(1, exo_value(model, 'ap'))
        self.assertEqual(1, len(model.chosen_transcendences()))
