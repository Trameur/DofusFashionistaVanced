# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set called optimal is the best one, on a small problem where the usual cuts of CBC stop too early."""
import contextlib
from unittest import mock

import pulp
from django.test import SimpleTestCase

from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem
from fashionistapulp.lpproblem import LpProblem2
from fashionistapulp.wakfu_lpproblem import RowTableProblem

COLUMNS = 68
BOUNDS = {
    6: (0, 9), 7: (0, 9), 8: (0, 9), 9: (0, 9), 22: (None, None), 23: (None, None),
    24: (None, None), 25: (None, None), 26: (None, 12), 27: (None, 6), 28: (None, None),
    29: (None, None), 30: (None, None), 31: (0, None), 32: (0, 90), 33: (0, 90), 34: (0, 45),
    35: (0, 79), 36: (None, None), 37: (None, None), 47: (0, 0),
}
SCORE = {
    22: -0.058, 23: 0.005, 24: 0.001, 25: 0.011, 28: 0.01, 29: 0.03,
}
AT_MOST = [
    (1, {50: 1, 59: 1, 66: 1}),
    (1, {54: 1, 60: 1}),
    (1, {52: 1, 53: 1, 58: 1, 61: 1}),
    (2, {41: 1, 42: 1, 44: 1, 46: 1, 57: 1, 62: 1, 63: 1}),
    (1, {45: 1, 49: 1, 51: 1, 55: 1, 65: 1}),
    (1, {47: 1, 56: 1, 64: 1}),
    (1, {39: 1, 40: 1}),
    (0, {5: 1, 66: -1}),
    (0, {5: -2, 66: 1}),
    (0, {3: 1, 50: -1}),
    (0, {4: 1, 59: -1}),
    (0, {4: -2, 59: 1}),
    (0, {26: 1, 36: -1}),
    (0, {27: 1, 37: -1}),
    (0, {1: 1, 3: -1}),
    (10000, {4: 10051, 30: -1}),
    (10000, {2: 10091, 25: -1}),
    (-9, {26: -1}),
    (-6, {27: -1}),
    (-1, {43: -1}),
    (495, {31: 1, 32: 2, 33: 3, 34: 4, 35: 5}),
    (1, {10: 2, 11: 2, 14: 1, 15: 2, 18: 2, 20: 2, 67: -19}),
    (19, {38: 1, 67: 19}),
    (0, {38: -6, 48: 1}),
]
EQUAL = [
    (0, {9: -1, 54: 1, 55: 1, 56: 1, 57: 1, 58: 1, 59: 1}),
    (0, {6: -1, 63: 1, 64: 1, 65: 1}),
    (0, {7: -1, 41: 1, 42: 1, 43: 1}),
    (0, {8: -1, 50: 1, 51: 1, 52: 1}),
    (1, {19: 1, 20: 1, 21: 1}),
    (0, {9: -1, 20: 3, 21: 6}),
    (0, {6: -1, 10: 3}),
    (1, {12: 1, 13: 1, 14: 1, 15: 1}),
    (0, {7: -1, 13: 1, 14: 2, 15: 3}),
    (0, {8: -1, 17: 1, 18: 3}),
    (-7, {0: 1, 16: 1, 36: -1, 53: 1, 58: 1}),
    (-3, {1: 1, 18: 1, 21: 1, 37: -1, 39: 1, 47: 1, 56: 1, 61: 1, 64: 1}),
    (0, {10: 4, 28: -1, 51: 9, 53: 2, 56: 4, 59: 3, 64: 3, 65: 3}),
    (0, {11: 20, 18: 40, 20: 30, 21: 60, 29: -1, 35: 1, 44: 25, 45: 50, 52: 20, 54: 50, 55: 40,
     56: 35, 57: 30, 58: 30, 59: 30, 61: 25, 66: -30}),
    (0, {10: 20, 11: 20, 16: 30, 18: 40, 30: -1, 32: 1, 34: 1, 49: 50, 52: 20, 53: 30, 60: -1,
     61: 25, 62: 25, 63: 30, 64: 30, 65: 30, 66: 30}),
    (0, {16: 30, 22: -1, 39: 30, 47: 50, 60: -1, 66: -30}),
    (0, {18: 5, 23: -1, 41: 5, 43: 5, 44: 4, 45: 5, 50: 10, 54: 5, 57: 3}),
    (0, {18: 40, 24: -1, 52: 20, 60: -1, 66: 30}),
    (0, {11: 40, 14: 40, 15: 80, 16: 120, 18: 60, 20: 30, 21: 60, 25: -1, 31: 1, 33: 1, 39: 150,
     40: 250, 41: 20, 42: 20, 43: 30, 44: 40, 46: 60, 47: 150, 48: 60, 49: 80, 50: 48, 51: 30,
     53: 40, 54: 60, 55: 60, 56: 35, 57: 40, 58: 30, 59: 70, 60: 203, 61: 40, 63: 35, 64: 40,
     65: 45, 66: 100}),
]
BEST = 20.358


def small_problem():
    problem = LpProblem2()
    problem.init_objective_function()
    for column in range(COLUMNS):
        problem.setup_variable('x', '%02d' % column, *BOUNDS.get(column, (0, 1)))
    for column, weight in SCORE.items():
        problem.add_to_of('x', '%02d' % column, weight)
    problem.finish_objective_function()
    for add, rows in ((problem.restriction_lt_eq, AT_MOST), (problem.restriction_eq, EQUAL)):
        for bound, row in rows:
            add(bound, [(factor, 'x', '%02d' % column) for column, factor in row.items()])
    return problem


@pulp_solver_required
class OptimalMeansTheBestSetTests(SimpleTestCase):

    def options_given(self, lp, run, crash_on_threads=False):
        given = []
        real = lp.solve

        def solving(solver, *args, **kwargs):
            given.append(list(solver.options))
            if solver.optionsDict.get('threads'):
                raise pulp.PulpSolverError('injected crash')
            return real(solver, *args, **kwargs)

        @contextlib.contextmanager
        def taken(wanted):
            yield wanted
        with mock.patch.object(lp, 'solve', solving), \
                mock.patch.object(lpproblem, '_THREADS_SUPPORTED', crash_on_threads), \
                lpproblem.threads_for(3 if crash_on_threads else 1, taken):
            run()
        return given

    def assert_sound(self, options):
        self.assertIn('knapsackCuts off', options)
        self.assertIn('probingCuts off', options)

    def test_the_set_called_optimal_is_the_best_on_every_seed(self):
        for seed in (None, 1, 2):
            with self.subTest(seed=seed):
                problem = small_problem()
                problem.run(seed=seed)
                self.assertTrue(problem.solution_is_proven())
                self.assertAlmostEqual(BEST, problem.objective_value, places=6)

    def test_a_solve_with_a_seed_and_a_start_keeps_the_two_cut_families_off(self):
        problem = small_problem()
        options, = self.options_given(problem.pulp_lp,
                                      lambda: problem.run(warm_start={}, seed=7))
        self.assert_sound(options)
        self.assertIn('randomSeed 7', options)

    def test_the_solve_after_a_threaded_crash_keeps_them_off_too(self):
        problem = small_problem()
        crashed, again = self.options_given(problem.pulp_lp, problem.run, crash_on_threads=True)
        self.assert_sound(crashed)
        self.assert_sound(again)

    def test_the_shared_solver_and_the_wakfu_solve_keep_their_options(self):
        usual = list(lpproblem.SOLVER.options)
        small_problem().run()
        self.assertEqual(usual, lpproblem.SOLVER.options)
        wakfu = RowTableProblem()
        wakfu.declare_variable('a', 0, 5)
        wakfu.add_row([(2, 'a')], '<=', 7)
        wakfu.set_objective([(1, 'a')])
        self.assertEqual([usual], self.options_given(wakfu.pulp_lp, wakfu.run))
