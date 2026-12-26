# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Under a worn cap, a stat weighed below zero is scored on what the sheet shows, never on a loss that did not happen."""

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, piece, stat_id,
                                         stat_value)
from chardata.solver_guard import pulp_solver_required


@pulp_solver_required
class ANegativeWeightNeverPaysForPointsTheSetKeepsTests(BetaModelTestCase):

    def capped(self, mp, cap):
        boots = piece('Boots', {'mp': mp, 'vit': 100})
        boots.max_caps = ((stat_id('mp'), cap),)
        return boots

    def solved(self, boots, minimums=None):
        model = SmallModel([boots, piece('Hat', {'vit': 1})])
        self.solve(model, build_input({'vit': 1, 'mp': -10}, minimums=minimums,
                                      locked={'boots': boots.id}))
        return model

    def test_points_under_the_cap_are_all_counted(self):
        model = self.solved(self.capped(2, 3))
        self.assertEqual(2, stat_value(model, 'mp'))
        self.assertAlmostEqual(101 - 20, model.problem.objective_value, places=4)

    def test_points_above_the_cap_count_up_to_it(self):
        model = self.solved(self.capped(5, 3))
        self.assertEqual(3, stat_value(model, 'mp'))
        self.assertAlmostEqual(101 - 30, model.problem.objective_value, places=4)
