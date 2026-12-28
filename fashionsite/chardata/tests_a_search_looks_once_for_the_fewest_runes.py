# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search looks once for the fewest runes, on the set it answers with."""
from unittest import mock

from chardata.dracorune_fixtures import BetaModelTestCase, build_input, piece, stat_value
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_closest_search_out_of_time_keeps_the_set_found_without_runes import (
    _StoppedModel)
from fashionistapulp import lpproblem

LINE = 50


@pulp_solver_required
class ASearchLooksOnceForTheFewestRunesTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.hat = piece('Hat', {'str': LINE})
        self.cloak = piece('Cloak', {'agi': LINE})
        self.boots = piece('Boots', {'int': 10})

    def searched(self, without=None, first=20):
        """The model after a search whose first solves stop early, and the score each look for fewer runes started from."""
        model = _StoppedModel([self.hat, self.cloak, self.boots], {}, without)
        model.setup(build_input({'int': 1}, 2, {'Intelligence': 2 * LINE}))
        looks, look = [], model._spend_fewest_runes

        def watched():
            looks.append(model.problem.objective_value)
            look()
        model._spend_fewest_runes = watched
        with mock.patch.object(lpproblem, 'seconds_for_a_first_set', lambda seconds: min(seconds, first)):
            model.run(time_limit=90)
        return model, looks

    def test_a_better_set_kept_from_before_is_the_only_one_looked_at(self):
        model, looks = self.searched({2: [], 3: [self.boots]})
        self.assertEqual(2 * LINE + 10, stat_value(model, 'int'))
        self.assertFalse(model.solution_is_proven())
        self.assertEqual([2 * LINE + 10], looks)

    def test_a_set_the_last_solve_found_is_looked_at_once(self):
        model, looks = self.searched()
        self.assertEqual(2 * LINE + 10, stat_value(model, 'int'))
        self.assertTrue(model.solution_is_proven())
        self.assertEqual([2 * LINE + 10], looks)
