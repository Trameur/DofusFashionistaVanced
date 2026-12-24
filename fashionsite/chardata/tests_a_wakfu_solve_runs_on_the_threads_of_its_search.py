# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu solve asks for its CBC threads and reads a late or crashed answer like a Dofus one."""

import contextlib
from types import SimpleNamespace
from unittest import mock

import pulp
from django.test import SimpleTestCase

from fashionistapulp import lpproblem
from fashionistapulp.wakfu_lpproblem import RowTableProblem

LIMIT = 30


class AWakfuSolveRunsOnTheThreadsOfItsSearchTests(SimpleTestCase):
    def setUp(self):
        self.clock = [1000.0]
        for patch in (mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True),
                      mock.patch.object(lpproblem, 'time',
                                        SimpleNamespace(monotonic=lambda: self.clock[0])),
                      mock.patch.object(lpproblem.SOLVER, 'timeLimit', LIMIT)):
            patch.start()
            self.addCleanup(patch.stop)
        self.problem = RowTableProblem()
        self.problem.setup_variable('x', 'hat', 0, 1)
        self.problem.setup_variable('x', 'cape', 0, 1)
        self.problem.restriction_lt_eq(1, [(1, 'x', 'hat'), (1, 'x', 'cape')])
        self.problem.init_objective_function()
        self.problem.add_to_of('x', 'hat', 3)
        self.problem.add_to_of('x', 'cape', 2)
        self.problem.finish_objective_function()
        self.seen = []

    @contextlib.contextmanager
    def taken(self, wanted):
        yield wanted

    def run_with(self, solving):
        """The threads each solve was given, with solving(threads) in place of CBC."""
        lp = self.problem.pulp_lp
        real = lp.solve

        def solve(solver, *args, **kwargs):
            threads = solver.optionsDict.pop('threads', 1)
            self.seen.append((threads, solver.timeLimit))
            solver.optionsDict['threads'] = threads
            return solving(lp, threads, lambda: self.on_one_thread(real, solver, args, kwargs))
        with mock.patch.object(lp, 'solve', solve):
            with lpproblem.threads_for(3, self.taken) as granted:
                self.problem.run()
        return granted

    @staticmethod
    def on_one_thread(real, solver, args, kwargs):
        solver.optionsDict.pop('threads', None)
        return real(solver, *args, **kwargs)

    def test_a_solve_takes_the_threads_of_its_search(self):
        self.assertEqual([3], self.run_with(lambda _lp, _threads, real: real()))
        self.assertEqual([(3, LIMIT)], self.seen)
        self.assertEqual(('Optimal', 3), (self.problem.get_status(),
                                          self.problem.objective_value))

    def test_a_crash_on_threads_is_solved_again_on_one_for_the_time_left(self):
        def solving(_lp, threads, real):
            if threads > 1:
                self.clock[0] += 10
                raise pulp.PulpSolverError('injected crash')
            return real()
        with self.assertLogs(lpproblem.logger, 'WARNING'):
            self.run_with(solving)
        self.assertEqual([(3, LIMIT), (1, LIMIT - 10)], self.seen)
        self.assertEqual('Optimal', self.problem.get_status())

    def infeasible_after(self, seconds):
        def solving(lp, _threads, _real):
            self.clock[0] += seconds
            lp.assignStatus(pulp.LpStatusInfeasible)
        self.run_with(solving)
        return self.problem.get_status()

    def test_an_infeasible_answer_is_a_proof_before_the_limit_only(self):
        self.assertEqual('Infeasible', self.infeasible_after(LIMIT - 1))
        self.assertNotEqual('Infeasible', self.infeasible_after(LIMIT))
