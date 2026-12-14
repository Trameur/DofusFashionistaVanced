# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve CBC crashed on is retried with Vitality weighed one more; what comes back is read under the asked weights and never called proven."""

from unittest import mock

import pulp
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.dracorune_fixtures import (VERSION, BetaModelTestCase, SmallModel, build_input,
                                         piece, stat_value)
from chardata.solution import get_solver_facts
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_priority_keeps_the_safeguard_share_of_the_balanced_build import (
    _EmptyMemory)
from fashionistapulp.structure import set_current_game_version

WEIGHTS = {'str': 1, 'vit': 0}


def pieces():
    """A Strength hat the asked weights prefer, and a Vitality hat the nudged weights prefer."""
    return [piece('Hat', {'str': 50, 'vit': 5}, 0), piece('Hat', {'vit': 60}, 1)]


def crash_first(model, times=1):
    """CBC raises on the first times solves of the model, then solves."""
    lp = model.problem.pulp_lp
    solve = lp.solve
    calls = []

    def crashing(*args, **kwargs):
        calls.append(None)
        if len(calls) <= times:
            raise pulp.PulpSolverError('injected crash')
        return solve(*args, **kwargs)
    lp.solve = crashing
    return calls


def asked_score(model):
    return sum(weight * stat_value(model, key) for key, weight in WEIGHTS.items())


@pulp_solver_required
class ARetriedSolveTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.model = SmallModel(pieces())
        self.model_input = build_input(WEIGHTS)
        self.model.setup(self.model_input)

    def test_a_retried_solve_ends_unproven_and_scored_under_the_asked_weights(self):
        calls = crash_first(self.model)
        self.model.run(2)
        self.assertEqual(2, len(calls))
        self.assertEqual('Optimal', self.model.get_solved_status())
        self.assertFalse(self.model.solution_is_proven())
        self.assertEqual('Solution Found', self.model.get_solution_status())
        state = self.model.get_search_state()
        self.assertIsNone(state['bound'])
        self.assertAlmostEqual(asked_score(self.model), state['objective'])

    def test_the_caller_weights_are_unchanged_after_a_retry(self):
        weights = self.model_input.objective_values
        crash_first(self.model, 2)
        self.model.run(2)
        self.assertIs(weights, self.model_input.objective_values)
        self.assertEqual(WEIGHTS, self.model_input.objective_values)
        self.assertEqual(WEIGHTS, self.model.input['objective_values'])

    def test_a_retried_warm_solve_prices_its_start_under_the_asked_weights(self):
        self.model.run()
        self.assertTrue(self.model.solution_is_proven())
        start = self.model.get_search_state()['values']
        self.assertAlmostEqual(50, asked_score(self.model))
        crash_first(self.model)
        self.model.run(2, warm_start=start)
        self.assertAlmostEqual(50, self.model.get_search_state()['start_objective'])

    def test_a_crashed_solve_leaves_no_proof_of_the_solve_before_it(self):
        self.model.run()
        self.assertTrue(self.model.solution_is_proven())
        crash_first(self.model)
        with self.assertRaises(pulp.PulpSolverError):
            self.model.run()
        self.assertNotEqual('Optimal', self.model.get_solved_status())
        self.assertFalse(self.model.solution_is_proven())


@pulp_solver_required
class TheSiteStoresARetriedSolveUnprovenTests(TestCase):

    def setUp(self):
        set_current_game_version(VERSION)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('retry', 'retry@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)

    def test_the_stored_set_of_a_retried_solve_is_not_proven(self):
        request = RequestFactory().post('/')
        request.user = self.owner
        char = create_build(request, 'Iop', 200, {'str'}, VERSION)
        model = SmallModel(pieces())
        crash_first(model)
        setups = []
        setup = model.setup

        def record(model_input):
            setups.append((model_input, dict(model_input.objective_values)))
            model_input.minimum_stats = {}
            setup(model_input)
        model.setup = record
        with mock.patch('chardata.fashion_action.MEMORY', _EmptyMemory()), \
                mock.patch('chardata.fashion_action.borrow_model', return_value=model), \
                mock.patch('chardata.fashion_action.return_model'):
            response = self.client.get('/%s/fashion/%d/' % (VERSION, char.pk))
        self.assertEqual(302, response.status_code)
        char.refresh_from_db()
        proven, _seconds, _pool = get_solver_facts(char.minimal_solution)
        self.assertIs(False, proven)
        model_input, weights = setups[0]
        self.assertEqual(weights, model_input.objective_values)
