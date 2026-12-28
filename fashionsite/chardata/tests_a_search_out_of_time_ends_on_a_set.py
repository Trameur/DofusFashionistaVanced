# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search for the best set that runs out of time ends on the set found without runes, else leaves the closest set its time."""
import time
from unittest import mock

import pulp
from django.test import TestCase

from chardata import fashion_action
from chardata.dracorune_fixtures import BetaModelTestCase, build_input, element_move, piece
from chardata.min_stats import set_max_stats, set_min_stats
from chardata.presets import apply_setup_choices
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_closest_search_out_of_time_keeps_the_set_found_without_runes import (
    _StoppedModel)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import _SeededModel, _StopMixin
from chardata.tests_a_set_a_search_holds_outlives_a_later_crash import STOPPED, _ScriptedModel
from chardata.tests_the_closest_solve_keeps_runes_for_minimums import STAT_NAMES
from fashionistapulp import lpproblem

NO_SET = pulp.LpStatusNotSolved
FULL = 90
MOMENT = 60


class _StoppedSearchMixin:

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: 40})
        self.cloak = piece('Cloak', {self.target: 10})

    def search(self, ends=(), without=None, runes=1, minimum=None, moment=None):
        model = _StoppedModel([self.hat, self.cloak], dict(ends), without)
        model.setup(build_input({self.target: 1}, runes,
                                {STAT_NAMES[self.target]: minimum} if minimum else None))
        with mock.patch.object(lpproblem.SOLVER, 'timeLimit', FULL), \
                lpproblem.first_set_by(moment):
            model.run(2)
        return model

    def assert_ends_on(self, model, score, runes):
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertAlmostEqual(score, model.get_search_state()['objective'])
        self.assertEqual(runes, bool(getattr(model.get_result_minimal(), 'dracorunes', None)))


@pulp_solver_required
class ASearchOutOfTimeKeepsTheSetFoundWithoutRunesTests(_StoppedSearchMixin, BetaModelTestCase):

    def assert_kept(self, model):
        self.assert_ends_on(model, 10, False)
        self.assertFalse(model.solution_is_proven())
        state = model.get_search_state()
        self.assertIsNone(state['bound'])
        self.assertTrue(state['kept_runeless'])

    def test_it_is_the_answer_when_no_set_comes_with_runes(self):
        self.assert_kept(self.search({2: NO_SET}))

    def test_it_is_the_answer_when_the_time_ends_on_a_set_worth_less(self):
        self.assert_kept(self.search(without={2: [self.cloak, self.hat]}))

    def test_a_better_set_found_with_runes_is_the_answer(self):
        model = self.search(without={2: [self.cloak]})
        self.assert_ends_on(model, 40, True)
        self.assertNotIn('kept_runeless', model.get_search_state())

    def test_after_a_crash_without_a_start_both_sets_use_the_asked_weights(self):
        hat = piece('Hat', {self.source: 40, 'vit': 50})
        model = _StoppedModel([hat, self.cloak], {1: NO_SET})
        model.setup(build_input({self.target: 1}, 1))
        tries = [mock.DEFAULT, pulp.PulpSolverError('injected crash'), mock.DEFAULT, mock.DEFAULT]
        with mock.patch.object(model.problem, 'run', wraps=model.problem.run, side_effect=tries):
            model.run(1, time_limit=FULL)
        self.assert_ends_on(model, 50, True)
        self.assertNotIn('kept_runeless', model.get_search_state())

    def test_rejecting_the_runeless_set_puts_every_variable_back(self):
        model = self.search(without={2: [self.cloak]})
        before = model.problem.get_result()
        cloak = model.problem.pulp_vars['x_%d' % self.cloak.id]
        model.problem.pulp_lp.addConstraint(cloak == 0)
        self.assertFalse(model._keep_runeless_set())
        self.assertEqual(before, model.problem.get_result())

    def test_a_proof_that_no_set_exists_stands(self):
        model = self.search({2: pulp.LpStatusInfeasible})
        self.assertEqual('Infeasible', model.get_solved_status())

    def test_a_proven_set_is_never_replaced_by_it(self):
        model = self.search()
        self.assertTrue(model.solution_is_proven())
        model.problem.start_objective = model.problem.objective_value + 1
        self.assertFalse(model._runeless_set_is_better())

    def test_its_minimums_are_met(self):
        self.assert_kept(self.search({2: NO_SET}, minimum=10))
        model = self.search({2: NO_SET}, minimum=11)
        self.assertEqual('Not Solved', model.get_solved_status())


@pulp_solver_required
class ASolveWithoutAStartStopsAtTheMomentTests(_StoppedSearchMixin, BetaModelTestCase):

    def by_moment(self, **kwargs):
        return self.search(moment=time.monotonic() + MOMENT, **kwargs)

    def test_only_a_solve_with_no_set_to_start_from_is_cut(self):
        model = self.by_moment(ends={2: NO_SET}, minimum=40)
        self.assertEqual(2, len(model.limits))
        self.assertLessEqual(model.limits[1], MOMENT)
        self.assertGreater(self.by_moment().limits[1], MOMENT)
        self.assertGreater(self.search({2: NO_SET}, minimum=40).limits[1], MOMENT)
        self.assertEqual([FULL], self.search(runes=None).limits)
        self.assertLessEqual(self.by_moment(runes=None).limits[0], MOMENT)

    def test_with_a_moment_a_solve_without_runes_stopped_on_time_is_the_last(self):
        self.assertEqual(2, len(self.search({1: NO_SET}).limits))
        model = self.by_moment(ends={1: NO_SET})
        self.assertEqual(1, len(model.limits))
        self.assertEqual('Not Solved', model.get_solved_status())
        self.assertFalse(model.solution_is_proven())

    def test_a_crash_of_the_solve_without_runes_is_no_stop_on_time(self):
        model = _StoppedModel([self.hat, self.cloak], {})
        model.setup(build_input({self.target: 1}, 1))
        with mock.patch.object(model.problem, 'run', wraps=model.problem.run,
                               side_effect=[pulp.PulpSolverError('injected crash'), mock.DEFAULT,
                                            mock.DEFAULT]), \
                lpproblem.first_set_by(time.monotonic() + MOMENT):
            model.run(2)
        self.assert_ends_on(model, 50, True)

    def test_past_the_moment_minimums_only_runes_meet_get_the_least_solve(self):
        model = self.search(minimum=40, moment=time.monotonic() - 1)
        self.assertEqual(lpproblem.MIN_RERUN_SECONDS, model.limits[1])
        self.assert_ends_on(model, 50, True)

    def test_a_set_found_by_then_is_searched_on_from_for_the_time_left(self):
        model = self.by_moment(without={2: []}, minimum=40)
        self.assertGreater(model.limits[2], MOMENT)
        self.assertLess(model.limits[2], FULL)
        self.assertTrue(model.get_search_state()['start_objective'])
        self.assertTrue(model.solution_is_proven())
        self.assert_ends_on(model, 50, True)

    def test_a_set_found_by_then_without_any_rune_allowed_is_searched_on_from_too(self):
        model = self.by_moment(runes=None, without={1: [self.cloak]})
        self.assertEqual(2, len(model.limits))
        self.assertIsNotNone(model.get_search_state()['start_objective'])
        self.assert_ends_on(model, 10, False)

    def test_a_set_found_by_then_stands_when_the_rest_gives_none(self):
        model = self.by_moment(ends={3: NO_SET}, without={2: [self.cloak]}, minimum=40)
        self.assert_ends_on(model, 40, True)
        self.assertFalse(model.solution_is_proven())

    def test_a_proof_by_then_ends_the_search(self):
        self.assertEqual(2, len(self.by_moment(minimum=40).limits))


class _UntilTheMoment(_SeededModel):
    """Finds no set by the moment a first set is due."""

    def run(self, retries, seed=None):
        self.seconds = lpproblem._first_set_moment - self.clock.now
        super().run(retries, seed)


class ASearchWithoutASetLeavesTheClosestSetItsTimeTests(_StopMixin, TestCase):

    def test_only_standard_sets_a_moment_for_the_first_set(self):
        for scale in (0.5, 1, 2, 4):
            with self.subTest(scale=scale), fashion_action.longer_search(scale), \
                    mock.patch.object(lpproblem, 'first_set_by', wraps=lpproblem.first_set_by) as by:
                self.stop(self.build())
                by.assert_called_once()
                self.assertEqual(scale <= 1, by.call_args.args[0] is not None)

    def test_only_a_closest_solve_that_will_run_gets_time_reserved(self):
        char = self.build()
        set_min_stats(char, {})
        with mock.patch.object(lpproblem, 'first_set_by', wraps=lpproblem.first_set_by) as by:
            self.stop(char, runs=[])
            self.assertEqual('skipped', self.entry(char)['state'])
            maximum = {'value': 100, 'mode': fashion_action.MAXIMUM_ABSOLUTE}
            set_max_stats(char, {'Vitality': maximum})
            self.stop(char, seconds=FULL, runs=[])
            char = self.build()
            self.stop(char)
            self.assertEqual('found', self.entry(char)['state'])
            clock = _Clock()
            with self.solving(_SeededModel(clock), _ElasticModel(clock, [], [])):
                self.client.post('/searchagain/%d/' % char.pk)
            self.assertEqual('found', self.entry(char)['state'])
        self.assertEqual([True, False, False, True],
                         [call.args[0] is None for call in by.call_args_list])

    def test_the_closest_set_gets_both_its_solves_inside_the_budget(self):
        char = self.build()
        clock = _Clock()
        began = clock.now
        least = fashion_action.MIN_SOLVE_SECONDS
        elastic = _ElasticModel(clock, [(2 * least, 'Optimal'), (least, 'Optimal')],
                                [self.hat.id], build_seconds=least)
        with mock.patch.dict(fashion_action._BUILD_SECONDS, {}, clear=True), \
                self.solving(_UntilTheMoment(clock), elastic):
            self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual([2 * least, least], elastic.limits)
        self.assertEqual('found', self.entry(char)['state'])
        self.assertLessEqual(clock.now - began, fashion_action.GUARD_BUDGET_SECONDS)

    def test_after_likely_pieces_in_vain_the_closest_set_gets_the_rest_at_once(self):
        for scale, state, solves in ((1, {'likely_tried': True}, 1), (1, {}, 2),
                                     (2, {'likely_tried': True}, 2)):
            with self.subTest(scale=scale, state=state), fashion_action.longer_search(scale), \
                    mock.patch.object(_SeededModel, 'get_search_state', return_value=state,
                                      create=True):
                char = self.build()
                apply_setup_choices(char, {'str'}, priority='damage', set_minimums=False)
                _response, pooled, _elastic = self.stop(char)
                self.assertEqual(solves, len(pooled.seeds))
                self.assertEqual('found', self.entry(char)['state'])

    def test_a_longer_search_gives_the_closest_set_its_time_after_its_own(self):
        reserve = fashion_action.CLOSEST_RESERVE_SECONDS
        for scale, left, state in ((1, 0, 'no_time'), (2, 0, 'found'), (4, 0, 'found'),
                                   (2, 2 * reserve, 'found')):
            with self.subTest(scale=scale, left=left), fashion_action.longer_search(scale):
                char = self.build()
                seconds = scale * fashion_action.GUARD_BUDGET_SECONDS - left
                _response, _pooled, elastic = self.stop(char, seconds=seconds)
                self.assertEqual(state, self.entry(char)['state'])
                if state == 'found':
                    self.assertGreater(elastic.limits[0], fashion_action.MIN_SOLVE_SECONDS)
                    self.assertLessEqual(elastic.limits[0], left or reserve)


class OnlyASearchWithNothingInHandIsCutTests(_StopMixin, TestCase):

    def test_the_solves_after_a_first_set_keep_all_their_time(self):
        char = self.build()
        model = _ScriptedModel([(self.hat.id, False), STOPPED])
        with self.solving(model, _ElasticModel(model.clock, [], [])), \
                mock.patch.object(fashion_action, 'weapon_hit_terms', return_value={1: 5.0}), \
                mock.patch.object(lpproblem, 'first_set_by', wraps=lpproblem.first_set_by) as by:
            self.client.get('/fashion/%d/' % char.pk)
        moments = [call.args[0] for call in by.call_args_list]
        self.assertEqual([False, True], [moment is None for moment in moments])

    def test_a_safeguard_solve_in_vain_is_followed_by_the_one_without_it(self):
        char = self.build()
        apply_setup_choices(char, {'str'}, priority='damage', set_minimums=False)
        model = _ScriptedModel([(self.hat.id, False), STOPPED, (self.hat.id, False)])
        with self.solving(model, _ElasticModel(model.clock, [], [])), \
                mock.patch.object(model, 'get_search_state', create=True,
                                  side_effect=lambda: {'objective': None, 'likely_tried': True}), \
                mock.patch.object(model, 'run', wraps=model.run) as run:
            self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(3, run.call_count)

    def test_a_remembered_set_without_a_start_also_counts(self):
        char = self.build()
        model = _SeededModel(_Clock(), items=[self.hat.id])

        def remembered(model_input):
            if model_input.item_terms:
                return None
            model.setup(model_input)
            return 'Optimal', model.get_stats(), model.get_result_minimal()

        memory = mock.Mock()
        memory.get.side_effect = remembered
        with self.solving(model, _ElasticModel(model.clock, [], []), memory), \
                mock.patch.object(fashion_action, 'weapon_hit_terms', return_value={1: 5.0}), \
                mock.patch.object(lpproblem, 'first_set_by', wraps=lpproblem.first_set_by) as by:
            self.client.get('/fashion/%d/' % char.pk)
        by.assert_called_once_with(None)
