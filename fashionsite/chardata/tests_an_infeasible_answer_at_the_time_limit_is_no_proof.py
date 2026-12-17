# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""CBC 2.10 can write "Integer infeasible" on a model that has a set when its time ends in the preprocessing: an infeasible answer is a proof only when it came before the limit."""
from types import SimpleNamespace
from unittest import mock

import pulp

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from fashionistapulp import lpproblem

LIMIT = 30


class ALateInfeasibleAnswerTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.model = SmallModel([piece('Hat', {'str': 50}, 0)])
        self.model.setup(build_input({'str': 1}))
        self.clock = [1000.0]
        self.answer = pulp.LpStatusInfeasible
        for patch in (mock.patch.object(lpproblem, 'time',
                                        SimpleNamespace(monotonic=lambda: self.clock[0])),
                      mock.patch.object(lpproblem.SOLVER, 'timeLimit', LIMIT)):
            patch.start()
            self.addCleanup(patch.stop)

    def answered_after(self, seconds, **options):
        lp = self.model.problem.pulp_lp

        def solving(_solver, *_args, **_kwargs):
            self.clock[0] += seconds
            lp.assignStatus(self.answer)
        with mock.patch.object(lp, 'solve', solving):
            self.model.problem.run(**options)
        return self.model.get_solved_status()

    def test_an_answer_before_the_limit_is_a_proof(self):
        self.assertEqual('Infeasible', self.answered_after(LIMIT - 1))

    def test_an_answer_at_the_limit_is_no_proof(self):
        self.assertEqual('Not Solved', self.answered_after(LIMIT))
        self.assertFalse(self.model.solution_is_proven())

    def test_the_limit_is_the_one_of_this_solve(self):
        self.assertEqual('Not Solved', self.answered_after(12, time_limit=10))

    def test_a_set_found_at_the_limit_is_kept(self):
        self.answer = pulp.LpStatusOptimal
        self.assertEqual('Optimal', self.answered_after(LIMIT + 5))
