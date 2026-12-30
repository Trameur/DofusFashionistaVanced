# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A problem too large to be copied for each CBC thread is solved on one thread, a lighter one on all the threads it asks for."""
import contextlib
from unittest import mock

import pulp
from django.test import SimpleTestCase

from fashionistapulp import lpproblem

COLUMNS = 1000


@contextlib.contextmanager
def every_thread(wanted):
    yield wanted


class TheThreadsOfALargeProblemTests(SimpleTestCase):

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True))
        self.columns = [pulp.LpVariable('x%d' % index, cat='Binary') for index in range(COLUMNS)]

    def threads_of_a_problem(self, rows):
        """The threads CBC is started with and the count the search stores."""
        problem = pulp.LpProblem('sized', pulp.LpMaximize)
        for index in range(rows):
            problem.addConstraint(pulp.LpAffineExpression((column, 1) for column in self.columns)
                                  <= index + 1)
        started = []

        def solving(solver):
            started.append(solver.optionsDict.get('threads', 1))
            problem.status = pulp.LpStatusOptimal
        problem.solve = solving
        with lpproblem.threads_for(3, every_thread) as granted:
            lpproblem._solve(problem, False)
        return started, granted

    def test_a_problem_of_a_million_coefficients_runs_on_one_thread(self):
        self.assertEqual(([1], [1]), self.threads_of_a_problem(1000))

    def test_a_problem_of_three_hundred_thousand_coefficients_keeps_its_three_threads(self):
        self.assertEqual(([3], [3]), self.threads_of_a_problem(300))
