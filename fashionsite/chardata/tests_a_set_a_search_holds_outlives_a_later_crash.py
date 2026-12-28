# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set a search holds is stored, unproven beyond its own solve, when the solver crashes on a later solve of the same search."""
import copy
import itertools
import time
from types import SimpleNamespace
from unittest import mock

import pulp
from django.test import TestCase, override_settings

from chardata import fashion_action, long_search, presets
from chardata.char_blobs import read_char_blob
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, element_move,
                                         piece)
from chardata.fashion_action import _model_input, continuation_input
from chardata.models import LongSearch
from chardata.own_value import OwnValue
from chardata.solver_guard import pulp_solver_required
from chardata.stats_weights import get_stats_weights
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (_Clock, _ElasticModel,
                                                                         _Memory)
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    TIME_LIMIT, _LongMixin, _Remembered)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import _SeededModel
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure

CRASH = 'crash'
STOPPED = 'stopped'


def crash():
    raise pulp.PulpSolverError('injected crash')


class _ScriptedModel(_SeededModel):
    """Each run crashes, stops on time without a set, or ends on the (hat, proven) it is given."""

    def __init__(self, outcomes, seconds=3):
        super().__init__(_Clock(), seconds)
        self.outcomes = list(outcomes)
        self.inputs = []
        self.proven = False

    def run(self, retries, warm_start=None, seed=None):
        self.inputs.append(self.input)
        self.clock.now += self.seconds
        outcome = self.outcomes.pop(0)
        self.status, self.proven, self.items = 'Not Solved', False, []
        if outcome == CRASH:
            crash()
        if outcome != STOPPED:
            self.status = 'Optimal'
            self.items, self.proven = [outcome[0]], outcome[1]

    def solution_is_proven(self):
        return self.proven

    def get_search_state(self):
        found = self.status == 'Optimal'
        return {'values': {'x_%d' % item: 1 for item in self.items},
                'objective': 100.0 if found else None, 'bound': 900.0 if found else None}


class _SearchMixin(_LongMixin):

    def setUp(self):
        super().setUp()
        hats = get_structure(self.version).get_unique_items_by_type_and_level('Hat', 200)
        self.other_hat = next(item for item in hats if item.id != self.hat.id)

    def search(self, outcomes, priority=None, memory=None, seconds=3):
        """(model, memory, job, char) of one High search whose solves end on outcomes."""
        char = self.build()
        if priority:
            presets.apply_setup_choices(char, {'str'}, priority=priority, set_minimums=False)
        job = self.queue(char, 'high')
        job = long_search.claim_next()
        model = _ScriptedModel(outcomes, seconds)
        memory = memory(char, model) if memory else _Memory(None)
        self.solve(job, model, _ElasticModel(model.clock, [(4, 'Infeasible')], []), memory)
        char.refresh_from_db()
        self.assertEqual([], model.outcomes)
        return model, memory, job, char

    def worn(self, char):
        return read_char_blob(char.minimal_solution, None, 'minimal_solution', char)

    def assert_found(self, job, char, hat):
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual(hat.id, self.worn(char).item_per_slot['hat'])

    def assert_can_go_on(self, char):
        self.assertIsNotNone(
            continuation_input(long_search._stand_in(char), char, self.worn(char)))


class ASearchWithNothingInHandTests(_SearchMixin, TestCase):

    def test_it_still_fails(self):
        with self.assertLogs('chardata.long_search', 'ERROR'):
            _model, _memory, job, char = self.search([CRASH])
        self.assertEqual(LongSearch.FAILED, job.state)
        self.assertFalse(char.minimal_solution)


class TheFirstSetOutlivesACrashOfTheWeaponSolveTests(_SearchMixin, TestCase):

    def searched(self, second, proven=False):
        with mock.patch.object(fashion_action, 'weapon_hit_terms', return_value={1: 5.0}):
            return self.search([(self.hat.id, proven), second])

    def test_what_is_stored_is_what_a_stop_on_time_leaves(self):
        for proven in (False, True):
            with self.subTest(proven=proven):
                _model, stopped_memory, _job, char = self.searched(STOPPED, proven)
                stopped = vars(self.worn(char))
                model, memory, job, char = self.searched(CRASH, proven)
                self.assert_found(job, char, self.hat)
                crashed = vars(self.worn(char))
                self.assertEqual({1: 5.0}, model.inputs[1].item_terms)
                self.assertEqual(proven, crashed['proven'])
                self.assertEqual(stopped, crashed)
                self.assertEqual(len(stopped_memory.stored), len(memory.stored))
                self.assertEqual(1, len(memory.stored))

    def test_its_search_can_go_on_without_the_prices_it_was_not_solved_on(self):
        _model, _memory, _job, char = self.searched(CRASH)
        self.assertIsNone(self.worn(char).search['item_terms'])
        self.assert_can_go_on(char)


@override_settings(PRICE_SPELL_MODIFIERS=True)
class TheUnpricedSetOutlivesACrashOfThePricedSolveTests(_SearchMixin, TestCase):

    def test_it_is_stored_with_its_own_proof(self):
        def priced(char, solve_input, reference):
            one = copy.copy(solve_input)
            one.modifier_values = {'priced': 1}
            return one

        with mock.patch.object(fashion_action, '_priced_input', side_effect=priced):
            model, memory, job, char = self.search([(self.hat.id, True), CRASH])
        self.assertEqual({'priced': 1}, model.inputs[1].modifier_values)
        self.assert_found(job, char, self.hat)
        self.assertIs(True, self.worn(char).proven)
        self.assertEqual(1, len(memory.stored))


class TheBalancedSetOutlivesACrashOfThePrioritySolvesTests(_SearchMixin, TestCase):

    def facts(self, char):
        return self.worn(char).guard

    def test_a_crash_under_the_safeguard_is_solved_without_it_like_a_stop_on_time(self):
        kept = []
        for second in (STOPPED, CRASH):
            _model, _memory, job, char = self.search(
                [(self.hat.id, False), second, (self.other_hat.id, True)], 'damage')
            self.assert_found(job, char, self.other_hat)
            kept.append(self.facts(char))
        self.assertTrue(kept[1]['fallback'])
        self.assertFalse(kept[1]['out_of_time'])
        self.assertEqual(kept[0], kept[1])

    def test_the_balanced_set_is_stored_as_such_when_no_later_solve_gives_a_set(self):
        for later in itertools.product((CRASH, STOPPED), repeat=2):
            with self.subTest(later=later):
                model, _memory, job, char = self.search([(self.hat.id, False), *later], 'damage')
                self.assert_found(job, char, self.hat)
                facts = self.facts(char)
                self.assertTrue(facts['fallback'])
                self.assertTrue(facts['out_of_time'])
                self.assertIsNone(facts['kept'])
                self.assertEqual([], facts['short'])
                self.assertEqual(6, facts['other_seconds'])
                self.assertIs(False, self.worn(char).proven)
                self.assertEqual(model.inputs[0].objective_values,
                                 self.worn(char).search['objective_values'])
                self.assert_can_go_on(char)

    def test_it_is_stored_when_the_search_without_the_safeguard_stops_on_a_set_worth_less(self):
        def values(char, results, model_input):
            return [OwnValue(worth[result.item_per_slot['hat']], 0, 0, 0, 0) for result in results]

        for balanced, other, proven, kept in ((9, 5, False, self.hat), (5, 9, False, self.other_hat),
                                              (9, 5, True, self.other_hat)):
            worth = {self.hat.id: balanced, self.other_hat.id: other}
            with self.subTest(balanced=balanced, proven=proven), \
                    mock.patch.object(fashion_action, 'own_values', side_effect=values):
                _model, _memory, job, char = self.search(
                    [(self.hat.id, False), STOPPED, (self.other_hat.id, proven)], 'damage')
                self.assert_found(job, char, kept)
                self.assertEqual(kept is self.hat, self.facts(char)['out_of_time'])


class ARememberedSetOutlivesACrashOfTheLongerSearchTests(_SearchMixin, TestCase):

    def remembered(self, char, model):
        model_input = _model_input(long_search._stand_in(char), char, get_stats_weights(char))
        result = ModelResultMinimal.from_item_id_list(
            [self.hat.id], model_input.get_old_input(), model.get_stats())
        result.proven = False
        result.search = {'objective': 100, 'limit': TIME_LIMIT}
        self.result = result
        return _Remembered(('Optimal', model.get_stats(), result))

    def test_it_is_stored_and_no_longer_search_is_noted_on_it(self):
        with mock.patch.object(fashion_action, '_overwrite_memory') as overwritten:
            _model, memory, job, char = self.search([CRASH], memory=self.remembered)
        self.assert_found(job, char, self.hat)
        self.assertIs(False, self.worn(char).proven)
        self.assertEqual([], memory.kept + memory.put_back)
        overwritten.assert_not_called()
        self.assertEqual(TIME_LIMIT, fashion_action.searched_seconds(self.worn(char)))


class _CrashingTieBreakModel(_ElasticModel):
    """Meets every minimum, then crashes on its tie-break, whose start is worth 120."""

    def __init__(self, clock, items, shortfall=0.0):
        super().__init__(clock, [(4, 'Optimal'), (3, 'Optimal')], items, shortfall)

    def run(self, retries, warm_start=None, seed=None):
        super().run(retries, warm_start, seed)
        if warm_start is not None:
            crash()

    def get_search_state(self):
        return dict(super().get_search_state(), objective=None, bound=None, start_objective=120.0,
                    start_accepted=None)


class AClosestSetMeetingEveryMinimumOutlivesACrashOfItsTieBreakTests(_SearchMixin, TestCase):

    def closest_after_a_stop(self, shortfall):
        char = self.build({'Vitality': 10})
        clock = _Clock()
        elastic = _CrashingTieBreakModel(clock, [self.hat.id], shortfall)
        self.no_worker()
        with self.solving(_SeededModel(clock, 30), elastic):
            response = self.client.get('/fashion/%d/' % char.pk)
        char.refresh_from_db()
        return char, response

    def test_it_is_stored_unproven_and_its_search_can_go_on(self):
        char, response = self.closest_after_a_stop(0.0)
        self.assertIn('/solution/%d/' % char.pk, response.url)
        worn = self.worn(char)
        self.assertEqual(self.hat.id, worn.item_per_slot['hat'])
        self.assertIs(False, worn.proven)
        self.assertEqual((120.0, None), (worn.search['objective'], worn.search['bound']))
        self.assertEqual({'x_%d' % self.hat.id: 1},
                         fashion_action._unpack_start(worn.search['start']))
        self.assert_can_go_on(char)

    def test_one_short_of_a_minimum_waits_on_the_failure_page(self):
        char, response = self.closest_after_a_stop(0.4)
        self.assertIn('/infeasible/%d/' % char.pk, response.url)
        self.assertFalse(char.minimal_solution)


class _CrashingSmallModel(SmallModel):
    """CBC raises on the solves whose number is in crashes; starts keeps the columns each was given."""

    def __init__(self, items, crashes):
        super().__init__(items)
        self.starts = []
        lp = self.problem.pulp_lp
        solve = lp.solve

        def solve_or_crash(solver):
            self.starts.append({variable.name: variable.varValue for variable in lp.variables()
                                if variable.varValue}
                               if solver.optionsDict['warmStart'] else None)
            if len(self.starts) in crashes:
                crash()
            return solve(solver)
        lp.solve = solve_or_crash


@pulp_solver_required
class TheSetFoundWithoutRunesOutlivesTheCrashesOfTheRuneSolveTests(BetaModelTestCase):

    def ready(self, crashes, runes=1):
        source, target = element_move()
        self.cloak = piece('Cloak', {target: 10})
        model = _CrashingSmallModel([piece('Hat', {source: 40}), self.cloak], crashes)
        model.setup(build_input({target: 1}, runes))
        return model

    def test_a_retry_starts_from_it(self):
        model = self.ready({2})
        model.run(2)
        self.assertEqual(3, len(model.starts))
        self.assertIsNone(model.starts[0])
        self.assertEqual(1, model.starts[1]['x_%d' % self.cloak.id])
        self.assertEqual(model.starts[1], model.starts[2])
        self.assertTrue(model.get_result_minimal().dracorunes)
        state = model.get_search_state()
        self.assertAlmostEqual(10, state['start_objective'])
        self.assertAlmostEqual(50, state['objective'])
        self.assertNotIn('kept_runeless', state)

    def test_it_stands_unproven_when_every_try_crashes(self):
        model = self.ready({2, 3, 4})
        model.run(2)
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertFalse(model.solution_is_proven())
        minimal = model.get_result_minimal()
        self.assertIn(self.cloak.id, minimal.item_per_slot.values())
        self.assertFalse(getattr(minimal, 'dracorunes', None))
        state = model.get_search_state()
        self.assertAlmostEqual(10, state['objective'])
        self.assertIsNone(state['bound'])
        self.assertTrue(state['kept_runeless'])

    def test_the_next_solve_of_the_model_is_not_marked(self):
        model = self.ready({2})
        model.run()
        self.assertTrue(model.get_search_state()['kept_runeless'])
        model.run()
        self.assertNotIn('kept_runeless', model.get_search_state())
        self.assertTrue(model.solution_is_proven())

    def test_a_solve_without_runes_still_raises(self):
        for runes, crashes in ((None, {1, 2, 3}), (1, {1, 2, 3, 4, 5, 6})):
            with self.subTest(runes=runes):
                with self.assertRaises(pulp.PulpSolverError):
                    self.ready(crashes, runes).run(2)

    def test_a_start_given_by_the_caller_is_not_called_a_result(self):
        model = self.ready({2, 3, 4})
        model.run()
        with self.assertRaises(pulp.PulpSolverError):
            model.run(1, warm_start=model.get_search_state()['values'])


@pulp_solver_required
class ACrashedTieBreakLeavesASearchThatGoesOnTests(BetaModelTestCase):

    def test_the_continued_search_starts_at_the_score_kept(self):
        hats = [piece('Hat', {'str': 50, 'vit': 5}, 0), piece('Hat', {'str': 80, 'vit': 5}, 1)]
        model_input = build_input({'str': 1, 'vit': 0}, None, {'Strength': 40})
        char = SimpleNamespace(id=0, game_version='beta')
        model = _CrashingSmallModel(hats, {2, 3, 4})
        with mock.patch.object(fashion_action, 'Model', return_value=model), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {}, clear=True), \
                mock.patch.object(fashion_action, 'settings_key', return_value='settings'), \
                mock.patch.object(fashion_action, 'guard_plan', return_value=None):
            found = fashion_action._closest_solve(char, model_input, 'time',
                                                  time.monotonic() + 600)
            answer = fashion_action._answer_of(char, model_input, found)
        worn = 50 if hats[0].id in answer.item_per_slot.values() else 80
        self.assertAlmostEqual(worn, answer.search['objective'])
        going_on = SmallModel(hats)
        lp = going_on.problem.pulp_lp
        solve = lp.solve
        held = []

        def handed(solver):
            held.append(lp.valid(1e-6))
            return solve(solver)
        lp.solve = handed
        with mock.patch.object(fashion_action, 'borrow_model', return_value=going_on), \
                mock.patch.object(fashion_action, 'return_model'), \
                mock.patch.object(fashion_action, '_keep_in_memory'), \
                mock.patch.object(fashion_action, 'store_weapon_hits'), \
                mock.patch.object(fashion_action, '_save_search') as save:
            fashion_action._continue_search(None, char, None, answer, model_input,
                                            time.monotonic() + 600)
        self.assertEqual([True], held)
        self.assertAlmostEqual(worn, going_on.get_search_state()['start_objective'])
        saved = save.call_args[0][3]
        self.assertIn(hats[1].id, saved.item_per_slot.values())
        self.assertTrue(saved.proven)


class ASetKeptWithoutRunesIsNotRememberedTests(_SearchMixin, TestCase):

    def stored_after(self, kept):
        state = _ScriptedModel.get_search_state

        def marked(model):
            return dict(state(model), **kept)
        with mock.patch.object(_ScriptedModel, 'get_search_state', marked):
            _model, memory, job, char = self.search([(self.hat.id, False)])
        self.assert_found(job, char, self.hat)
        self.assert_can_go_on(char)
        return memory.stored

    def test_the_build_gets_it_and_the_memory_does_not(self):
        self.assertEqual(1, len(self.stored_after({})))
        self.assertEqual([], self.stored_after({'kept_runeless': True}))
