# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve run again after a crash gives up the better set found before it at no size of score."""
import pulp

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.solver_guard import pulp_solver_required

WEIGHT = 50000
STRENGTH = 50


class _CrashingModel(SmallModel):
    """The solves numbered in crashes crash."""

    def __init__(self, items, crashes):
        super().__init__(items)
        self.solves = 0
        lp = self.problem.pulp_lp
        solve = lp.solve

        def solve_or_crash(solver):
            self.solves += 1
            if self.solves in crashes:
                raise pulp.PulpSolverError('injected crash')
            return solve(solver)
        lp.solve = solve_or_crash


@pulp_solver_required
class ACrashRetryKeepsTheBetterSetAtAHighScoreTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.better = piece('Hat', {'str': STRENGTH})
        self.worse = piece('Hat', {'str': STRENGTH - 1, 'vit': 2}, 1)

    def solved(self, crashes, base=100):
        model_input = build_input({'int': WEIGHT, 'str': 1, 'vit': 0}, 1, {'Strength': STRENGTH - 1})
        model_input.base_stats_by_attr['Intelligence'] = base
        model = _CrashingModel([self.better, self.worse], crashes)
        model.setup(model_input)
        model.run(2)
        self.assertEqual('Optimal', model.get_solved_status())
        return model

    def test_the_set_of_the_solve_before_the_crash_stays(self):
        for base in (1, 100, 1000):
            with self.subTest(score=base * WEIGHT):
                model = self.solved({2}, base)
                self.assertGreater(model.solves, 2)
                self.assertEqual(self.better.id, model.get_result_minimal().item_per_slot['hat'])
                self.assertEqual(base * WEIGHT + STRENGTH, model.get_search_state()['objective'])
                self.assertFalse(model.solution_is_proven())

    def test_without_a_crash_the_better_set_is_proven(self):
        model = self.solved(())
        self.assertEqual(self.better.id, model.get_result_minimal().item_per_slot['hat'])
        self.assertTrue(model.solution_is_proven())
