# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve CBC crashed on with several threads runs again on one for the time left, with the same objective and start, before the Vitality retry is tried."""
import contextlib
import os
import shutil
import tempfile
from types import SimpleNamespace
from unittest import mock

import pulp
from django.test import override_settings

from chardata import solver_threads
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, piece,
                                         stat_value)
from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem

WEIGHTS = {'str': 1, 'vit': 0}


def pieces():
    """A Strength hat the asked weights prefer, and a Vitality hat the nudged weights prefer."""
    return [piece('Hat', {'str': 50, 'vit': 5}, 0), piece('Hat', {'vit': 60}, 1)]


def asked_score(model):
    return sum(weight * stat_value(model, key) for key, weight in WEIGHTS.items())


@pulp_solver_required
class AThreadedCrashTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.model = SmallModel(pieces())
        self.model_input = build_input(WEIGHTS)
        self.model.setup(self.model_input)
        self.clock = [1000.0]
        self.calls = []
        self.wanted = []
        self.solving_costs = 0.0
        self.single_crashes = 0
        self.during_solve = None
        self.lp = self.model.problem.pulp_lp
        real = self.lp.solve

        def solving(solver, *args, **kwargs):
            threads = solver.optionsDict.get('threads')
            self.calls.append({'threads': threads, 'limit': solver.timeLimit,
                               'sense': self.lp.sense, 'warm': solver.optionsDict['warmStart'],
                               'directory': solver.tmpDir})
            with open(os.path.join(solver.tmpDir, 'left-by-the-solve-pulp.mps'), 'w') as handle:
                handle.write('rows')
            if self.during_solve is not None:
                self.during_solve(threads)
            if threads:
                self.clock[0] += self.solving_costs
                raise pulp.PulpSolverError('injected crash')
            if self.single_crashes:
                self.single_crashes -= 1
                raise pulp.PulpSolverError('injected crash on one thread')
            return real(solver, *args, **kwargs)
        self.lp.solve = solving

        @contextlib.contextmanager
        def taken(wanted):
            self.wanted.append(wanted)
            yield wanted
        self.taken = taken
        for patch in (mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True),
                      mock.patch.object(lpproblem, 'time',
                                        SimpleNamespace(monotonic=lambda: self.clock[0])),
                      mock.patch.object(lpproblem.SOLVER, 'timeLimit', 90)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_crash_on_three_threads_is_solved_again_on_one_and_the_set_stays_proven(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual([3, None], [call['threads'] for call in self.calls])
        self.assertEqual('Optimal', self.model.get_solved_status())
        self.assertTrue(self.model.solution_is_proven())
        self.assertIsNone(self.model.get_search_state()['bound'])

    def test_the_rerun_keeps_the_asked_weights_and_is_no_vitality_retry(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run(2)
        self.assertEqual(2, len(self.calls))
        self.assertEqual(WEIGHTS, self.model.input['objective_values'])
        self.assertAlmostEqual(50, asked_score(self.model))

    def test_the_rerun_gets_only_the_seconds_the_crashed_solve_left(self):
        self.solving_costs = 30.0
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual([90, 60], [call['limit'] for call in self.calls])

    def test_after_a_threaded_crash_the_rest_of_the_search_runs_on_one_thread(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
            self.model.run()
        self.assertEqual([3, 1, 1], self.wanted)
        self.assertEqual([3, None, None], [call['threads'] for call in self.calls])

    def test_the_next_search_asks_for_its_threads_again(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual([3, 1, 3, 1], self.wanted)

    def test_with_under_five_seconds_left_the_crash_falls_to_the_vitality_retry_on_one_thread(self):
        self.solving_costs = 86.0
        with lpproblem.threads_for(3, self.taken):
            self.model.run(2)
        self.assertEqual([3, None], [call['threads'] for call in self.calls])
        self.assertFalse(self.model.solution_is_proven())
        self.assertEqual(WEIGHTS, self.model.input['objective_values'])

    def test_with_exactly_five_seconds_left_the_solve_runs_again(self):
        self.solving_costs = 85.0
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual([90, 5], [call['limit'] for call in self.calls])
        self.assertTrue(self.model.solution_is_proven())

    def test_a_crash_of_the_rerun_too_is_raised_as_before(self):
        self.single_crashes = 1
        with lpproblem.threads_for(3, self.taken):
            with self.assertRaises(pulp.PulpSolverError):
                self.model.run()
        self.assertEqual([3, None], [call['threads'] for call in self.calls])
        self.assertNotEqual('Optimal', self.model.get_solved_status())

    def test_a_crash_of_the_rerun_is_retried_by_the_vitality_retry_on_one_thread(self):
        self.single_crashes = 1
        with lpproblem.threads_for(3, self.taken):
            self.model.run(2)
        self.assertEqual([3, None, None], [call['threads'] for call in self.calls])
        self.assertFalse(self.model.solution_is_proven())
        self.assertEqual(WEIGHTS, self.model.input['objective_values'])

    def test_a_warm_threaded_crash_puts_the_maximised_objective_back(self):
        self.model.run()
        start = self.model.get_search_state()['values']
        objective = self.lp.objective
        self.calls.clear()
        with lpproblem.threads_for(3, self.taken):
            self.model.run(0, warm_start=start)
        self.assertEqual([3, None], [call['threads'] for call in self.calls])
        self.assertEqual([True, True], [call['warm'] for call in self.calls])
        self.assertEqual([pulp.LpMinimize, pulp.LpMinimize], [call['sense'] for call in self.calls])
        self.assertEqual(pulp.LpMaximize, self.lp.sense)
        self.assertIs(objective, self.lp.objective)
        self.assertAlmostEqual(50, self.model.get_search_state()['start_objective'])
        self.assertTrue(self.model.solution_is_proven())

    def test_a_crash_on_one_thread_with_no_threads_asked_is_raised_as_before(self):
        self.single_crashes = 1
        with self.assertRaises(pulp.PulpSolverError):
            self.model.run()
        self.assertEqual([None], [call['threads'] for call in self.calls])

    def test_a_crashed_solve_leaves_no_temp_directory_behind(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual(2, len(self.calls))
        for call in self.calls:
            self.assertFalse(os.path.exists(call['directory']))

    def test_a_crash_that_is_raised_leaves_no_temp_directory_behind(self):
        self.single_crashes = 1
        with lpproblem.threads_for(3, self.taken):
            with self.assertRaises(pulp.PulpSolverError):
                self.model.run()
        self.assertEqual(2, len(self.calls))
        for call in self.calls:
            self.assertFalse(os.path.exists(call['directory']))

    def test_the_solves_of_one_run_each_get_a_temp_directory_of_their_own(self):
        with lpproblem.threads_for(3, self.taken):
            self.model.run()
        self.assertEqual(2, len({call['directory'] for call in self.calls}))

    def test_during_the_rerun_only_one_core_is_held(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        free = []

        def free_cores(_threads):
            held = []
            try:
                solver_threads._take_cores(3, 3, held)
                free.append(len(held))
            finally:
                solver_threads._release_cores(held)
        self.during_solve = free_cores
        with override_settings(SOLVER_SLOT_DIR=directory, SOLVER_CORES=3), \
                mock.patch.object(solver_threads, 'headroom_mb', return_value=4000.0), \
                lpproblem.threads_for(3, solver_threads.take):
            self.model.run()
        self.assertEqual([0, 2], free)
        self.assertTrue(self.model.solution_is_proven())
