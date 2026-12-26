# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A closest search with runes that finds no closer set in its time answers with the one its solve without runes found."""
from types import SimpleNamespace
from unittest import mock

import pulp

from chardata import fashion_action
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, element_move,
                                         piece, stat_id)
from chardata.solver_guard import pulp_solver_required
from chardata.tests_the_closest_solve_keeps_runes_for_minimums import STAT_NAMES
from fashionistapulp.model import MAXIMUM_ABSOLUTE

ASKED = 40


class _StoppedModel(SmallModel):
    """The solves numbered in ends give no set and that status, those in without stop on a set lacking those items; limits keeps the seconds each had."""

    def __init__(self, items, ends, without=None):
        super().__init__(items)
        self.limits = []
        lp = self.problem.pulp_lp
        solve = lp.solve

        def solve_or_stop(solver):
            self.limits.append(solver.timeLimit)
            missing = (without or {}).get(len(self.limits))
            if missing is not None:
                worn = [self.problem.pulp_vars['x_%d' % item.id] for item in missing]
                bounds = [column.upBound for column in worn]
                for column in worn:
                    column.upBound = 0
                solve(solver)
                for column, bound in zip(worn, bounds):
                    column.upBound = bound
                lp.sol_status = pulp.LpSolutionIntegerFeasible
                return lp.status
            if len(self.limits) not in ends:
                return solve(solver)
            for variable in lp.variables():
                variable.varValue = 0
            lp.status, lp.sol_status = ends[len(self.limits)], pulp.LpSolutionNoSolutionFound
            return lp.status
        lp.solve = solve_or_stop


@pulp_solver_required
class AClosestSearchOutOfTimeKeepsTheSetFoundWithoutRunesTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: ASKED, 'vit': 50})
        self.cloaks = [piece('Cloak', {self.target: value}, number)
                       for number, value in enumerate((10, 20, 30))]

    def closest(self, ends, seconds=600, locked=None, forbidden=(), maximums=None, runes=1,
                without=None):
        model_input = build_input({'vit': 1}, runes, {STAT_NAMES[self.target]: ASKED}, locked, forbidden)
        model_input.maximum_stats = maximums or {}
        self.model = _StoppedModel([self.hat] + self.cloaks, ends, without)
        with mock.patch.object(fashion_action, 'Model', return_value=self.model), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {'beta': 1}, clear=True):
            return fashion_action._closest_solve(SimpleNamespace(id=0), model_input, 'time',
                                                 fashion_action.deadline_in(seconds))

    def stopped(self, *numbers):
        return dict.fromkeys(numbers, pulp.LpStatusNotSolved)

    def assert_short(self, found, worn, reached):
        self.assertEqual('found', found['state'])
        self.assertIn(worn.id, found['items'])
        self.assertEqual(reached, sum(value for item in [self.hat] + self.cloaks if item.id in found['items']
                                      for stat, value in item.stats if stat == stat_id(self.target)))
        self.assertAlmostEqual((ASKED - reached) / ASKED, found['shortfall'])
        self.assertFalse(found['closest_proven'])
        self.assertFalse(found['dracorunes'])

    def test_it_is_the_answer_and_never_called_proven(self):
        self.assert_short(self.closest(self.stopped(2, 3)), self.cloaks[2], 30)

    def test_it_is_the_answer_when_the_time_ends_on_a_set_further_from_the_minimums(self):
        found = self.closest(self.stopped(3, 4), without={2: [self.hat, self.cloaks[2]]})
        self.assert_short(found, self.cloaks[2], 30)

    def test_a_closer_set_found_with_runes_is_the_answer(self):
        found = self.closest(self.stopped(3, 4), without={2: [self.cloaks[2]]})
        self.assertNotIn(self.cloaks[2].id, found['items'])
        self.assertTrue(found['dracorunes'])

    def test_the_tie_break_starts_from_it(self):
        found = self.closest(self.stopped(2))
        self.assertIn('tie_break', found)
        self.assertLessEqual(found['shortfall'], 0.25 + 1e-5)
        self.assertFalse(found['closest_proven'])

    def test_it_keeps_the_locks_the_exclusions_and_the_maximums(self):
        self.assert_short(self.closest(self.stopped(2, 3), locked={'cloak': self.cloaks[0].id}),
                          self.cloaks[0], 10)
        self.assert_short(self.closest(self.stopped(2, 3), forbidden=[self.cloaks[2].id]),
                          self.cloaks[1], 20)
        found = self.closest(self.stopped(2, 3), maximums={'Vitality': (0, MAXIMUM_ABSOLUTE)})
        self.assert_short(found, self.cloaks[2], 30)
        self.assertNotIn(self.hat.id, found['items'])

    def test_without_one_the_search_ends_as_stopped(self):
        self.assertEqual({'state': 'stopped'}, self.closest(self.stopped(1, 2)))
        self.assertEqual({'state': 'stopped'}, self.closest(self.stopped(1), runes=None))

    def test_a_proof_that_no_set_exists_stands(self):
        self.assertEqual({'state': 'locks'}, self.closest({2: pulp.LpStatusInfeasible}))

    def test_it_takes_no_solve_and_no_second_more(self):
        self.closest(self.stopped(2, 3))
        self.assertEqual(3, len(self.model.limits))
        self.assertLessEqual(self.model.limits[1], fashion_action.CLOSEST_SECONDS)
        found = self.closest(self.stopped(2), seconds=fashion_action.MIN_SOLVE_SECONDS + 1.5)
        self.assertEqual('found', found['state'])
        self.assertLessEqual(self.model.limits[1], fashion_action.MIN_SOLVE_SECONDS + 1.5)

    def test_a_search_for_the_best_set_still_ends_without_one(self):
        model = _StoppedModel([self.hat] + self.cloaks, self.stopped(2))
        model.setup(build_input({self.target: 1}, 1))
        model.run()
        self.assertEqual('Not Solved', model.get_solved_status())
