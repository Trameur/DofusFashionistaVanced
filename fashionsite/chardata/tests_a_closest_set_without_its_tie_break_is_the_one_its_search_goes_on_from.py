# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A closest set that misses nothing and had no tie-break shows the runes its search goes on from."""
import time
from types import SimpleNamespace
from unittest import mock

import pulp

from chardata import fashion_action
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, element_key,
                                         element_move, piece, stat_value)
from chardata.solver_guard import pulp_solver_required

GIVEN = 40


class _RunedModel(SmallModel):
    """Its closest solve ends on the set wearing the rune, and each solve after it crashes or gives no set when after says so."""

    def __init__(self, items, rune, after=None):
        super().__init__(items)
        self.rune, self.closest = rune, True
        lp = self.problem.pulp_lp
        solve = lp.solve

        def solve_or_end(solver):
            if self.closest or after is None:
                return solve(solver)
            if after == 'crash':
                raise pulp.PulpSolverError('no solver')
            for variable in lp.variables():
                variable.varValue = 0
            lp.status, lp.sol_status = pulp.LpStatusNotSolved, pulp.LpSolutionNoSolutionFound
            return lp.status
        lp.solve = solve_or_end

    def run(self, *args, **kwargs):
        self.closest = bool(self._shortfall_objective)
        column = self.problem.pulp_vars[self.rune]
        column.lowBound = 1 if self.closest else 0
        try:
            super().run(*args, **kwargs)
        finally:
            column.lowBound = 0


@pulp_solver_required
class AClosestSetWithoutItsTieBreakIsTheOneItsSearchGoesOnFromTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: GIVEN, 'vit': 10})
        self.key = element_key(self.source, self.target)
        self.rune = next(name for name, pair in self.model_of(None).dracorune_columns.items()
                         if pair == (self.hat.id, self.key))
        self.char = SimpleNamespace(id=0, game_version='beta')

    def input(self):
        return build_input({self.target: 1, 'vit': 0}, 1, {'Vitality': 10}, {'hat': self.hat.id})

    def model_of(self, rune, after=None):
        model = _RunedModel([self.hat], rune, after)
        if rune is None:
            model.setup(self.input())
        return model

    def closest(self, after):
        """The answer of a closest search whose tie-break has no time, crashes or gives nothing."""
        clock = SimpleNamespace(now=1000.0)
        clock.monotonic = lambda: clock.now
        model = self.model_of(self.rune, after)
        run = model.run

        def timed(*args, **kwargs):
            run(*args, **kwargs)
            if after is None:
                clock.now += 595

        with mock.patch.object(model, 'run', timed), \
                mock.patch.object(fashion_action, 'Model', return_value=model), \
                mock.patch.object(fashion_action, 'time', clock), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {'beta': 1}, clear=True), \
                mock.patch.object(fashion_action, 'settings_key', return_value='settings'), \
                mock.patch.object(fashion_action, 'guard_plan', return_value=None):
            found = fashion_action._closest_solve(self.char, self.input(), 'time', clock.now + 600)
            self.assertTrue(found['meets_all'])
            self.assertFalse(found['tie_break']['proven'])
            return fashion_action._answer_of(self.char, self.input(), found)

    def go_on(self, answer):
        """What the search that goes on saves, and the set and proof it remembers."""
        model = SmallModel([self.hat])
        with mock.patch.object(fashion_action, 'borrow_model', return_value=model), \
                mock.patch.object(fashion_action, 'return_model'), \
                mock.patch.object(fashion_action, '_keep_in_memory') as kept, \
                mock.patch.object(fashion_action, '_save_search') as save:
            fashion_action._continue_search(None, self.char, None, answer, self.input(),
                                            time.monotonic() + 600)
        self.assertEqual(GIVEN, stat_value(model, self.target))
        return save.call_args[0][3], kept.call_args[0][2:]

    def test_the_set_shown_wears_the_rune_its_stored_score_counts(self):
        for after in (None, 'crash', 'nothing'):
            with self.subTest(after=after):
                answer = self.closest(after)
                self.assertEqual(GIVEN, answer.search['objective'])
                self.assertEqual({'hat': (self.hat.id, self.key)}, answer.dracorunes)

    def test_the_set_called_proven_is_worth_what_was_proven(self):
        for after in (None, 'crash', 'nothing'):
            with self.subTest(after=after):
                saved, (remembered, proven) = self.go_on(self.closest(after))
                self.assertTrue(saved.proven)
                self.assertTrue(proven)
                for one in (saved, remembered):
                    self.assertEqual({'hat': (self.hat.id, self.key)}, one.dracorunes)
