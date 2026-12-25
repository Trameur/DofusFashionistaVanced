# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The closest set counts a Lock above its maximum in whole points, as the sheet shows it, not in tenths."""
from types import SimpleNamespace
from unittest import mock

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.fashion_action import _closest_solve, deadline_in
from chardata.solver_guard import pulp_solver_required
from fashionistapulp.model import MAXIMUM_ABSOLUTE


@pulp_solver_required
class TheClosestSetWeighsAnExcessInWholePointsTests(BetaModelTestCase):

    def closest(self, *hats):
        model_input = build_input({'vit': 1}, minimums={'Vitality': 100})
        model_input.maximum_stats = {'Lock': (5, MAXIMUM_ABSOLUTE)}
        with mock.patch('chardata.fashion_action.Model', return_value=SmallModel(hats)):
            return _closest_solve(SimpleNamespace(id=1), model_input, 'proof', deadline_in(120))

    def test_ten_vitality_missing_beat_one_lock_too_many(self):
        too_locked = piece('Hat', {'vit': 100, 'agi': 60}, 0)
        short_of_life = piece('Hat', {'vit': 90}, 1)
        found = self.closest(too_locked, short_of_life)
        self.assertEqual([short_of_life.id], found['items'])
        self.assertAlmostEqual(0.1, found['shortfall'])
        self.assertTrue(found['closest_proven'])

    def test_a_lock_too_many_counts_one_point(self):
        too_locked = piece('Hat', {'vit': 100, 'agi': 60}, 0)
        found = self.closest(too_locked, piece('Hat', {'vit': 70}, 1))
        self.assertEqual([too_locked.id], found['items'])
        self.assertAlmostEqual(0.2, found['shortfall'])
