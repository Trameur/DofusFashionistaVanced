# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import pickle
import threading
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from chardata import fashion_action, last_swaps as swaps, long_search, long_search_view, proof
from chardata.solution_scores import BuildScore
from chardata.weight_tuning import Credit
from fashionistapulp.model import SOLVER_RULES_REVISION


def _set(hat, points=10):
    return SimpleNamespace(item_per_slot={'hat': hat, 'ring1': 9}, stats={'str': points})


class LastSwapsTests(TestCase):

    def patch(self, module, name, **kwargs):
        patch = mock.patch.object(module, name, **kwargs)
        self.addCleanup(patch.stop)
        return patch.start()

    def setUp(self):
        self.char = SimpleNamespace(id=1, game_version='dofus3', stats_weight=True,
                                    minimal_solution=None, weapon_forge='')
        self.first = _set(1)
        self.first.proven = True
        self.first.data_version = 'example'
        self.input = SimpleNamespace(locked_equips={'ring1': 9}, forbidden_equips={3},
                                     stat_overrides={}, options={}, aim=None,
                                     cache_key=lambda: 'asked')
        self.worker = SimpleNamespace(ends=500, cancelled=threading.Event())
        self.clock = self.patch(swaps, 'time')
        self.clock.monotonic.return_value = 100
        self.model = mock.Mock()
        self.model.input = vars(self.input)
        self.model.get_solved_status.return_value = 'Optimal'
        self.model._solution_holds.return_value = True
        self.model._could_be_worn.return_value = True
        self.confirmed = _set(2, 20)
        self.model.get_result_minimal.return_value = self.confirmed
        self.items = {i: SimpleNamespace(id=i, type='Ring' if i >= 9 else 'Hat', removed=False)
                      for i in (1, 2, 3, 9, 10)}
        structure = self.model.structure
        structure.get_available_items_list.return_value = list(self.items.values())
        structure.get_type_name_by_id.side_effect = lambda kind: kind
        structure.get_item_by_id.side_effect = self.items.get
        self.patch(swaps, 'get_structure', return_value=structure)
        self.patch(swaps, 'borrow_model', return_value=self.model)
        self.patch(swaps, 'return_model')
        self.split = self.patch(swaps, 'best_split', side_effect=lambda char, stats, one: (stats, one))
        self.patch(swaps, 'get_min_stats_digested_by_key', return_value={})
        self.patch(swaps, 'reasons_the_build_cannot_wear', return_value=[])
        self.minimums = self.patch(swaps, 'minimum_rows', return_value=[])
        self.maximums = self.patch(swaps, 'maximum_rows', return_value=[])
        self.patch(swaps, '_solution_of', side_effect=self.solution)
        self.patch(swaps, 'weights_input', return_value=SimpleNamespace(objective_values={}))
        self.patch(swaps, 'range_hinges', return_value=((2, 1), (4, 3)))
        self.terms = self.patch(swaps, 'weapon_hit_terms', return_value={2: 37})
        crit = SimpleNamespace(ch=5, hinges=((7, 2),), cridam=10)
        self.patch(swaps, 'crit_hinges', return_value=crit)
        self.prices = self.patch(swaps, '_prices', wraps=swaps._prices)
        self.values = self.patch(swaps, 'swap_values', return_value=lambda item: item.id)
        self.patch(swaps, 'load_effect_table', return_value={})
        self.effect_points = self.patch(swaps, 'worn_effect_points', return_value=0)
        self.patch(swaps, 'credited_parts', side_effect=lambda char, sol, effects:
                   Credit(sol.reading.turn, sol.reading.hp))
        self.scores = self.patch(swaps, 'project_build_score',
                                 side_effect=lambda char, sol: BuildScore(sol.reading.score, 10))
        self.worth = self.patch(swaps, 'own_values', side_effect=lambda char, sets, model_input:
                                [(one.item_per_slot['hat'],) for one in sets])
        self.patch(swaps, 'beats', side_effect=lambda one, other: one > other)
        self.model._FEWEST_RUNES_SECONDS = 10
        self.patch(swaps, 'effective_hp', side_effect=lambda totals: totals['hp'])
        self.shown_turn = self.patch(swaps, '_shown_turn',
                                     side_effect=lambda char, sol: sol.reading.shown.turn)
        self.base = self.reading(1000, 100, 1000, 11, 6)
        self.preview = self.after = self.reading(1010, 102, 940, 11, 6)

    def reading(self, score, turn, hp, ap, mp, shown=()):
        levels = swaps.Levels(turn, hp, ap, mp)
        return swaps.Reading(score, *levels, levels._replace(**dict(shown)))

    def solution(self, char, minimal):
        reading = self.after if minimal is self.confirmed else self.preview
        if minimal.item_per_slot['hat'] == 1:
            reading = self.base
        totals = dict(hp=reading.shown.hp, ap=reading.shown.ap, mp=reading.shown.mp)
        return SimpleNamespace(reading=reading, get_stats_total=lambda: totals,
                               get_all_project_violations=lambda *_: [])

    def improve(self, deadline=400):
        return swaps.improve(self.char, self.input, self.first.stats, self.first,
                             deadline, self.worker)

    def test_only_the_unlocked_slot_can_change_and_the_solver_gets_the_whole_set(self):
        stats, result = self.improve()
        self.assertIs(result, self.confirmed)
        self.assertEqual({'str': 20}, stats)
        self.assertEqual({'ring1': 9}, self.input.locked_equips)
        self.assertEqual({'hat': 1, 'ring1': 9}, self.first.item_per_slot)
        self.model.setup.assert_called_once_with(self.input)
        self.model.modify_locked_equip_constraints.assert_called_once_with({'hat': 2, 'ring1': 9})
        self.model.problem.run.assert_called_once_with(time_limit=4)
        self.assertEqual(['hat', 'hat'], [call.args[1] for call in self.values.call_args_list])
        self.assertEqual([self.first, result], [call.args[1] for call in self.terms.call_args_list])
        self.assertEqual(4, self.terms.call_args.kwargs['range_total'])
        prices = self.values.call_args.args[2]
        self.assertEqual({2: 37}, prices.item_terms)
        self.assertEqual(((7, 2),), prices.crit_hinges)
        self.assertEqual(((2, 1), (4, 3)), prices.range_hinges)

    def test_a_confirmed_set_is_read_and_kept_with_its_points_at_their_best_split(self):
        moved = _set(2, 25)
        self.split.side_effect = lambda char, stats, one: (moved.stats, moved)
        stats, result = self.improve()
        self.split.assert_called_once_with(self.char, self.confirmed.stats, self.confirmed)
        self.assertIs(result, moved)
        self.assertEqual({'str': 25}, stats)

    def test_the_score_must_rise_and_the_turn_ap_and_mp_must_hold_after_confirmation(self):
        for change in (dict(score=1000), dict(score=999), dict(ap=10), dict(mp=5),
                       dict(turn=99), dict(hp=939)):
            with self.subTest(change=change):
                values = dict(dict(score=1010, turn=102, hp=940, ap=11, mp=6), **change)
                self.after = self.reading(**values)
                self.assertIs(self.first, self.improve()[1])
        self.assertEqual(6, self.model.problem.run.call_count)

    def test_an_effect_counted_in_points_never_pays_for_what_the_page_shows_lost(self):
        for lost in (dict(turn=99), dict(ap=10), dict(mp=5), dict(hp=939)):
            with self.subTest(lost=lost):
                self.after = self.reading(1010, 102, 940, 11, 6, lost)
                self.effect_points.side_effect = lambda char, sol, effects, stat: (
                    11 if stat == 'ap' else 6) - sol.get_stats_total()[stat]
                self.assertIs(self.first, self.improve()[1])
        self.assertEqual(4, self.model.problem.run.call_count)

    def test_a_two_percent_turn_gain_pays_for_at_most_six_percent_effective_hp(self):
        self.assertTrue(swaps._better(self.base, self.preview))
        self.assertFalse(swaps._better(self.base, self.preview._replace(hp=939)))
        self.assertFalse(swaps._better(self.base, self.preview._replace(turn=100, hp=999)))
        self.assertFalse(swaps._better(self.base._replace(turn=0), self.preview))
        self.preview = self.preview._replace(hp=939)
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_not_called()

    def test_ap_and_mp_an_item_effect_is_worth_hold_too(self):
        self.effect_points.side_effect = lambda char, sol, effects, stat: (
            1 if stat == 'ap' and sol.reading is self.base else 0)
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_not_called()

    def test_the_score_is_read_only_on_a_set_that_holds_the_turn_and_the_points(self):
        self.preview = self.preview._replace(turn=99)
        self.assertIs(self.first, self.improve()[1])
        self.scores.assert_called_once()

    def test_a_set_without_a_turn_is_left_alone(self):
        self.patch(swaps, 'credited_parts', return_value=None)
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_not_called()

    def test_a_score_that_rises_only_because_its_own_prices_did_is_refused(self):
        self.worth.side_effect = lambda char, sets, model_input: [
            (-one.item_per_slot['hat'],) for one in sets]
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_called_once()

    def test_half_of_the_time_left_is_kept_to_confirm_the_best_set_read(self):
        rows = [(i, 'hat', i) for i in range(60, 10, -1)]
        self.patch(swaps, '_ranked', return_value=rows)
        self.model.structure.get_item_by_id.side_effect = lambda i: self.items[2]

        def legal(*args):
            self.clock.monotonic.return_value += 8
            return []

        self.minimums.side_effect = legal
        swaps.improve(self.char, self.input, self.first.stats, self.first, 400, self.worker, steps=1)
        self.assertEqual(4, self.minimums.call_count)
        self.assertEqual(4, self.model.problem.run.call_count)

    def test_the_model_goes_back_to_the_pool_when_the_time_ran_out(self):
        self.model.problem.run.side_effect = lambda time_limit: self.worker.cancelled.set()
        self.improve()
        swaps.return_model.assert_called_once_with(self.model)

    def worn_after_a_pass(self, **changes):
        self.worn = _set(2, 20)
        facts = dict(swapped=True, proven=None, settings_key='settings', data_version='example',
                     swapped_for=swaps._input_key(self.char, self.input), solve_seconds=33,
                     rules=SOLVER_RULES_REVISION, **changes)
        vars(self.worn).update(facts)
        self.patch(swaps, 'read_char_blob', return_value=self.worn)
        self.patch(swaps, '_solution_of', side_effect=lambda char, one: self.solution(
            char, self.confirmed if one is self.worn else one))

    def test_a_later_search_keeps_the_better_set_an_earlier_pass_left_worn(self):
        self.worn_after_a_pass()
        for steps in (0, 3):
            with self.subTest(steps=steps):
                stats, result = swaps.improve(self.char, self.input, self.first.stats, self.first,
                                              400, self.worker, 'settings', steps)
                self.assertIs(self.worn, result)
                self.assertEqual({'str': 20}, stats)
                self.assertTrue(result.swapped)
        self.assertIs(self.first, swaps.improve(self.char, self.input, self.first.stats, self.first,
                                                400, self.worker, 'other settings', 0)[1])
        self.worn.rules = SOLVER_RULES_REVISION - 1
        self.assertIs(self.first, swaps.improve(self.char, self.input, self.first.stats, self.first,
                                                400, self.worker, 'settings', 0)[1])

    def test_the_worn_set_is_compared_with_its_points_at_their_best_split(self):
        self.worn_after_a_pass()
        moved = _set(2, 25)
        moved.swapped = True
        self.split.side_effect = lambda char, stats, one: (moved.stats, moved)
        stats, result = swaps.improve(self.char, self.input, self.first.stats, self.first,
                                      400, self.worker, 'settings', 0)
        self.assertIs(result, moved)
        self.assertEqual({'str': 25}, stats)
        self.assertIs(self.worn, self.split.call_args.args[2])

    def test_a_worn_set_an_earlier_pass_left_goes_once_a_ban_the_owned_items_or_the_forge_changed(self):
        self.worn_after_a_pass()
        self.first.solve_seconds = 12

        def kept():
            return swaps.improve(self.char, self.input, self.first.stats, self.first,
                                 400, self.worker, 'settings', 0)[1]

        self.assertIs(self.worn, kept())
        self.assertEqual(33, self.worn.solve_seconds)
        self.char.weapon_forge = 'fire'
        self.assertIs(self.first, kept())
        self.char.weapon_forge = ''
        self.input.cache_key = lambda: 'one more item forbidden'
        self.assertIs(self.first, kept())

    def test_a_worn_set_an_earlier_pass_left_goes_when_the_search_found_better(self):
        self.worn_after_a_pass()
        self.after = self.after._replace(score=900)
        self.assertIs(self.first, swaps.improve(self.char, self.input, self.first.stats, self.first,
                                                400, self.worker, 'settings', 0)[1])

    def test_a_different_set_or_an_unmet_condition_is_never_kept(self):
        self.confirmed.item_per_slot['ring1'] = 10
        self.assertIs(self.first, self.improve()[1])
        self.confirmed.item_per_slot['ring1'] = 9
        self.maximums.side_effect = [[], [{'met': False}]]
        self.assertIs(self.first, self.improve()[1])
        self.maximums.side_effect = None
        self.minimums.return_value = [{'met': False}]
        self.assertIs(self.first, self.improve()[1])
        self.assertEqual(2, self.model.problem.run.call_count)

    def test_a_solver_result_that_loses_a_locked_exo_is_refused(self):
        self.input.options[swaps.EXO_LOCKS] = {'ring1': 'ap'}
        self.assertIs(self.first, self.improve()[1])
        self.confirmed.placed_exos = {'ring1': (9, 'ap')}
        self.assertIs(self.confirmed, self.improve()[1])

    def test_an_exception_on_the_second_step_restores_the_original_set_and_proof(self):
        self.prices.side_effect = ['prices', ValueError('bad prices')]
        with self.assertLogs(swaps.logger, level='WARNING'):
            stats, result = self.improve()
        self.assertIs(self.first, result)
        self.assertIs(self.first.stats, stats)
        self.assertTrue(result.proven)

    def test_sixty_seconds_for_all_steps_keeps_the_last_confirmed_set(self):
        def read_prices(*args):
            self.clock.monotonic.return_value += 30

        self.prices.side_effect = read_prices
        self.assertIs(self.confirmed, self.improve()[1])
        self.assertEqual(160, self.clock.monotonic.return_value)
        self.model.problem.run.assert_called_once()

    def test_an_earlier_deadline_or_cancellation_stops_before_cbc(self):
        self.assertIs(self.first, self.improve(deadline=101)[1])
        self.worker.ends = 101
        self.assertIs(self.first, self.improve()[1])
        self.worker.ends = 500
        self.prices.side_effect = lambda *args: self.worker.cancelled.set()
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_not_called()

    def test_cancellation_during_a_solve_prevents_the_next_confirmation(self):
        def cancel(time_limit):
            self.worker.cancelled.set()

        self.model.problem.run.side_effect = cancel
        self.assertIs(self.first, self.improve()[1])
        self.model.problem.run.assert_called_once()

    def test_a_late_confirmation_does_not_count(self):
        def solve(time_limit):
            self.assertEqual(2, time_limit)
            self.clock.monotonic.return_value = 103

        self.model.problem.run.side_effect = solve
        self.assertIs(self.first, self.improve(deadline=103)[1])
        self.model.problem.run.assert_called_once()

    def test_only_forty_legal_sets_are_read_and_four_are_confirmed_per_step(self):
        rows = [(i, 'hat', i) for i in range(60, 10, -1)]
        self.patch(swaps, '_ranked', return_value=rows)
        self.model.structure.get_item_by_id.side_effect = lambda i: self.items[2]
        self.minimums.side_effect = [[{'met': False}]] + [[]] * 40
        self.model.get_solved_status.return_value = 'Infeasible'
        self.assertIs(self.first, self.improve()[1])
        self.assertEqual(41, self.minimums.call_count)
        self.assertEqual(4, self.model.problem.run.call_count)

    def test_three_successive_improvements_end_the_pass(self):
        steps = self.patch(swaps, '_next', side_effect=[(_set(i), self.preview) for i in (2, 3, 4)])
        self.assertEqual(4, self.improve()[1].item_per_slot['hat'])
        self.assertEqual(3, steps.call_count)

    def prepare_search(self):
        self.input.cache_key = lambda: 'key'
        self.request = SimpleNamespace()
        self.memory = self.patch(fashion_action, 'MEMORY')
        self.memory.get.return_value = ('Optimal', self.first.stats, self.first)
        self.patch(fashion_action, 'get_stats_weights', return_value={'str': 1})
        self.patch(fashion_action, '_model_input', return_value=self.input)
        self.patch(fashion_action, 'remove_cache_for_char')
        self.patch(fashion_action, 'settings_key', return_value='settings')
        self.patch(fashion_action, 'search_turn', return_value=fashion_action.PLAIN_TURN)
        self.plan = self.patch(fashion_action, 'guard_plan', return_value=None)
        self.damage = self.patch(fashion_action, 'counts_damage', return_value=True)
        self.patch(fashion_action, 'solves_per_search', return_value=1)
        self.patch(fashion_action, 'solve_with_weapon_hits',
                   side_effect=lambda char, once, mi, *args: once(mi))
        self.patch(fashion_action, '_finished_solve',
                   side_effect=lambda char, mi, solved, *args: solved)
        self.patch(fashion_action, '_guarded_solve', return_value=self.memory.get.return_value)
        self.patch(fashion_action, 'store_weapon_hits')
        self.patch(fashion_action, '_to_the_set')
        self.store = self.patch(fashion_action, '_store_unless_changed', return_value=True)
        self.patch(fashion_action, 'time', new=self.clock)

    def test_only_max_on_an_unaimed_unguarded_damage_build_in_dofus_three_runs(self):
        self.prepare_search()
        for version, level, damage, plan, aim in (
                ('dofus3', 'standard', True, None, None), ('dofus3', 'high', True, None, None),
                ('touch', 'max', True, None, None), ('retro', 'max', True, None, None),
                ('dofus3', 'max', False, None, None), ('dofus3', 'max', True, None, 'monster'),
                ('dofus3', 'max', True, ('effective_hp', 10), None)):
            with self.subTest(version=version, level=level, damage=damage, plan=plan, aim=aim):
                self.char.game_version, self.input.aim = version, aim
                self.plan.return_value, self.damage.return_value = plan, damage
                fashion_action._fashion(self.request, 1, self.char, False, None, level=level)
                self.assertIs(self.first, self.store.call_args.args[-1])
        self.model.problem.run.assert_not_called()

    def test_an_old_max_proof_can_start_the_search_but_cannot_answer_it(self):
        self.prepare_search()
        self.confirmed.proven = True
        self.confirmed.search = {'start': b'locked'}
        self.assertTrue(fashion_action.remembered_in_full(self.request, self.char, 2))
        self.assertFalse(fashion_action.remembered_in_full(self.request, self.char, 4))
        self.model.problem.run.assert_not_called()
        store = mock.Mock()
        job = SimpleNamespace(level='max', scale=4, kind=long_search.SOLVE, worker_beat=self.worker)
        long_search._solve(job, self.request, self.char, {}, store, [])
        char, stats, result = store.call_args.args
        stored = pickle.loads(pickle.dumps(result))
        self.assertEqual({'str': 20}, stats)
        self.assertEqual(2, stored.item_per_slot['hat'])
        self.assertIsNone(stored.proven)
        self.assertTrue(stored.swapped)
        self.patch(proof, '_since_the_search', return_value=None)
        self.assertEqual(proof.SWAPPED, proof.proof_scope(char, stored))
        self.assertEqual((None, None), proof.shown_proof(char, stored))
        self.assertIsNone(getattr(stored, 'search', None))
        self.assertEqual('settings', stored.settings_key)
        self.assertTrue(self.first.proven)
        self.memory.put.assert_not_called()
        self.memory.keep_better.assert_not_called()

    def test_without_a_queue_max_reaches_the_same_pass(self):
        self.prepare_search()
        self.patch(long_search_view, 'queue_open', return_value=False)
        self.patch(fashion_action, 'solver_turn')
        long_search_view._solve_at(self.request, self.char, 'max', 4)
        self.assertIs(self.confirmed, self.store.call_args.args[-1])

    def test_posting_max_when_the_queue_just_closed_still_runs_the_pass(self):
        self.prepare_search()
        self.request.method = 'POST'
        self.request.POST = {'level': 'max'}
        self.patch(long_search_view, 'get_char_or_raise', return_value=self.char)
        self.patch(long_search_view, 'answered_at_once', return_value=False)
        self.patch(long_search_view, 'queue', return_value=(None, long_search.CLOSED))
        self.patch(fashion_action, 'solver_turn')
        long_search_view.start_long_search(self.request, 1)
        self.assertIs(self.confirmed, self.store.call_args.args[-1])
