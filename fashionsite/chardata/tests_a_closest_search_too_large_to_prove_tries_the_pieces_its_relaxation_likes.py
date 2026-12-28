# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A closest search whose first solve proves nothing goes on over few pieces: those of its set, then the ones the relaxation likes best."""
from types import SimpleNamespace
from unittest import mock

import pulp

from chardata import fashion_action
from chardata.dracorune_fixtures import BetaModelTestCase, build_input, element_move, piece, stat_id
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_closest_search_out_of_time_keeps_the_set_found_without_runes import (
    _StoppedModel)
from chardata.tests_the_closest_solve_keeps_runes_for_minimums import STAT_NAMES
from fashionistapulp import lpproblem, model as model_module
from fashionistapulp.model import Model

ASKED = 70
NO_SET = pulp.LpStatusNotSolved
COUNTS = (0, 1, 2)


class _WatchedModel(_StoppedModel):
    """freed keeps the pieces each solve could change, relaxations the number of solves before each relaxation, which gives nothing when unliked; each solve takes seconds on the clock, the first one all its time when these are None."""

    def __init__(self, items, ends, without=None, crashes=(), clock=None, seconds=0,
                 unliked=False):
        super().__init__(items, ends, without)
        self.freed = []
        self.relaxations = []
        lp = self.problem.pulp_lp
        solve = lp.solve

        def watched(solver):
            if not solver.mip:
                self.relaxations.append(len(self.freed))
                if unliked:
                    raise pulp.PulpSolverError('injected crash')
                return pulp.LpProblem.solve(lp, solver)
            self.freed.append({item.id for item in items
                               if self.column(item).lowBound != self.column(item).upBound})
            if clock is not None:
                clock.now += solver.timeLimit if seconds is None and not self.limits else seconds or 1
            if len(self.freed) in crashes:
                self.limits.append(solver.timeLimit)
                raise pulp.PulpSolverError('injected crash')
            return solve(solver)
        lp.solve = watched

    def column(self, item):
        return self.problem.pulp_vars['x_%d' % item.id]


@pulp_solver_required
class AClosestSearchTriesThePiecesItsRelaxationLikesTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        counts = mock.patch.object(Model, '_LIKED_PIECES', COUNTS)
        counts.start()
        self.addCleanup(counts.stop)
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: 40})
        self.cloaks = [piece('Cloak', {self.target: value}, number)
                       for number, value in enumerate((10, 20, 30, 5))]
        self.belts = [piece('Belt', {'vit': value}, number) for number, value in enumerate((5, 50))]
        self.items = [self.hat, *self.cloaks, *self.belts]
        self.everything = {item.id for item in self.items}

    def closest(self, ends=(), without=None, runes=1, locked=None, forbidden=(), asked=ASKED,
                crashes=(), seconds=600, unliked=False):
        locked = dict({'hat': self.hat.id}, **(locked or {}))
        model_input = build_input({'vit': 1}, runes, {STAT_NAMES[self.target]: asked}, locked,
                                  forbidden)
        without = {1: self.cloaks[1:]} if without is None else without
        self.model = _WatchedModel(self.items, dict.fromkeys(ends, NO_SET), without, crashes,
                                   unliked=unliked)
        with mock.patch.object(fashion_action, 'Model', return_value=self.model), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {'beta': 1}, clear=True):
            return fashion_action._closest_solve(SimpleNamespace(id=0), model_input, 'time',
                                                 fashion_action.deadline_in(seconds))

    def reached(self, found):
        lines = sum(value for item in self.items if item.id in found['items']
                    for stat, value in item.stats if stat == stat_id(self.target))
        return lines + 40 * len(found['dracorunes'] or ())

    def test_its_own_pieces_come_first_then_those_of_the_relaxation_then_more_of_each_type(self):
        self.closest(asked=ASKED + 1)
        first, held, used, one, two, whole = self.model.freed[:6]
        self.assertEqual([self.everything] * 2, [first, whole])
        self.assertLessEqual(held, {self.hat.id})
        self.assertIn(self.cloaks[2].id, used)
        self.assertLess(len(used), len(self.everything))
        for count, freed in ((1, one), (2, two)):
            self.assertIn(self.cloaks[2].id, freed)
            self.assertGreaterEqual(len(freed & {cloak.id for cloak in self.cloaks}), count)
        self.assertNotIn(self.cloaks[3].id, two)
        self.assertEqual([2, 3], self.model.relaxations[:2])

    def test_it_reaches_the_minimum_the_first_set_misses_without_a_solve_of_everything(self):
        found = self.closest(ends=range(4, 20))
        self.assertEqual(ASKED, self.reached(found))
        self.assertTrue(found['meets_all'])
        self.assertFalse(found['closest_proven'])

    def test_only_a_solve_of_everything_proves_the_closest_set(self):
        found = self.closest(asked=ASKED + 1)
        self.assertTrue(found['closest_proven'])
        self.assertAlmostEqual(1 / (ASKED + 1), found['shortfall'])
        self.assertFalse(self.closest(ends=range(6, 20), asked=ASKED + 1)['closest_proven'])

    def test_a_solve_giving_no_set_a_worse_one_or_a_crash_loses_nothing(self):
        later = range(3, 20)
        for case in ({'ends': later}, {'without': {1: self.cloaks[2:], 3: self.cloaks,
                                                   4: self.cloaks}, 'ends': later[2:]},
                     {'crashes': later}):
            with self.subTest(case=sorted(case)):
                found = self.closest(**case)
                self.assertGreaterEqual(self.reached(found), 50)
                self.assertFalse(found['closest_proven'])

    def test_it_keeps_the_locks_and_the_exclusions(self):
        found = self.closest(locked={'cloak': self.cloaks[0].id}, without={1: []})
        self.assertEqual(50, self.reached(found))
        self.assertIn(self.cloaks[0].id, found['items'])
        found = self.closest(forbidden=[self.cloaks[2].id], without={1: [self.cloaks[1]]})
        self.assertEqual(60, self.reached(found))

    def test_the_tie_break_moves_the_same_way_and_stays_as_close(self):
        found = self.closest(without={1: self.cloaks[1:] + [self.belts[1]]}, asked=ASKED + 1)
        self.assertIn(self.belts[1].id, found['items'])
        self.assertEqual(ASKED, self.reached(found))
        self.assertEqual(3, len(self.model.relaxations))

    def test_a_first_solve_without_a_set_is_followed_by_the_pieces_of_the_relaxation(self):
        for case in ({'ends': [1]}, {'crashes': [1]}):
            with self.subTest(case=sorted(case)):
                found = self.closest(without={}, **case)
                self.assertEqual(ASKED, self.reached(found))
                self.assertLess(len(self.model.freed[1]), len(self.everything))
        self.assertEqual({'state': 'stopped'}, self.closest(ends=range(1, 20), without={}))

    def test_a_relaxation_that_fails_leaves_the_rest_to_a_solve_of_everything(self):
        found = self.closest(unliked=True)
        self.assertEqual(self.everything, self.model.freed[2])
        self.assertEqual(ASKED, self.reached(found))

    def test_a_first_solve_that_proves_its_set_is_the_only_one_without_runes(self):
        found = self.closest(runes=None, without={})
        self.assertEqual([self.everything] * 2, self.model.freed)
        self.assertTrue(found['closest_proven'])
        self.closest(runes=None)
        self.assertGreater(len(self.model.freed), 2)

    def test_the_tie_break_keeps_its_least_time_and_the_shortfall_has_the_rest(self):
        kept = lpproblem.MIN_RERUN_SECONDS + fashion_action.MIN_SOLVE_SECONDS
        for seconds, limit in ((600, fashion_action.CLOSEST_SECONDS), (45.9, 45 - kept),
                               (27.9, 2 * fashion_action.MIN_SOLVE_SECONDS)):
            for runes in (1, None):
                with self.subTest(seconds=seconds, runes=runes):
                    found = self.closest(seconds=seconds, runes=runes, asked=ASKED if runes else 30)
                    self.assertEqual(limit, found['closest_seconds'])
                    self.assertIn('tie_break', found)


@pulp_solver_required
class TheSolvesOfAClosestSearchEndInItsTimeTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: 40})
        self.cloak = piece('Cloak', {self.target: 10})

    def shortfall_model(self, limit, seconds=1, runes=1):
        clock = SimpleNamespace(now=0.0, monotonic=lambda: clock.now)
        model_input = build_input({'vit': 1}, runes, {STAT_NAMES[self.target]: ASKED})
        model = _WatchedModel([self.hat, self.cloak], {}, {1: [self.hat if runes else self.cloak]},
                              (), clock, seconds)
        model.setup(model_input)
        model.minimise_shortfall(model.add_elastic_minimums(model_input.minimum_stats, 200))
        self.before = self.read(model)
        with mock.patch.object(model_module, 'time', clock):
            model.run(time_limit=limit)
        self.assertEqual('Optimal', model.get_solved_status())
        return model, clock

    def read(self, model):
        lp = model.problem.pulp_lp
        return ({variable.name: (variable.lowBound, variable.upBound)
                 for variable in lp.variables()}, dict(lp.objective), lp.sense)

    def test_the_last_solve_starts_with_time_for_it(self):
        model, clock = self.shortfall_model(limit=21, seconds=6)
        self.assertEqual(3, len(model.limits))
        self.assertLessEqual(clock.now, 21)
        self.assertEqual([Model._LIKED_SECONDS] * 2, model.limits[1:])
        self.assertFalse(model.solution_is_proven())

    def test_without_runes_the_last_solve_has_more_time_to_prove_than_the_first(self):
        model, clock = self.shortfall_model(fashion_action.CLOSEST_SECONDS, None, runes=None)
        self.assertGreater(len(model.limits), 2)
        self.assertGreater(model.limits[-1], model.limits[0])
        self.assertTrue(model.solution_is_proven())
        self.assertLessEqual(clock.now, fashion_action.CLOSEST_SECONDS)

    def test_the_pieces_and_the_objective_are_back_at_the_end(self):
        model, _clock = self.shortfall_model(limit=60)
        self.assertEqual(self.before, self.read(model))
        self.assertGreater(len(model.limits), 2)

    def test_no_time_for_a_solve_after_the_first_leaves_its_set(self):
        model, _clock = self.shortfall_model(limit=10, seconds=6)
        self.assertEqual(1, len(model.limits))
        self.assertEqual([self.cloak.id],
                         [item for item in model.get_result_minimal().item_per_slot.values() if item])
        self.assertLess(10 - 6, lpproblem.MIN_RERUN_SECONDS)
