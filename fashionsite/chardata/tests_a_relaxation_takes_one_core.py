# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A relaxation, solved on one thread, takes one core from the searches beside it."""
import contextlib
from unittest import mock

import pulp

from django.test import SimpleTestCase

from fashionistapulp import lpproblem


class ARelaxationTakesOneCoreTests(SimpleTestCase):

    def asked(self, solve):
        """The cores a solve asked for, those it recorded and the threads CBC was given."""
        asked, threads = [], []

        @contextlib.contextmanager
        def taker(wanted):
            asked.append(wanted)
            yield wanted

        def solved(lp, solver):
            threads.append(solver.optionsDict.get('threads') or 1)
            lp.status, lp.sol_status = pulp.LpStatusOptimal, pulp.LpSolutionOptimal
            return lp.status

        problem = lpproblem.LpProblem2()
        column = pulp.LpVariable('x_1', 0, 1, pulp.LpInteger)
        problem.pulp_lp += column
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True), \
                mock.patch.object(pulp.LpProblem, 'solve', solved), \
                lpproblem.threads_for(3, taker) as granted:
            solve(problem)
        return asked, granted, threads

    def test_a_relaxation_asks_for_one(self):
        self.assertEqual(([1], [1], [1]), self.asked(lambda problem: problem.relaxation()))

    def test_a_whole_solve_asks_for_all_it_may_use(self):
        self.assertEqual(([3], [3], [3]), self.asked(lambda problem: problem.run()))
