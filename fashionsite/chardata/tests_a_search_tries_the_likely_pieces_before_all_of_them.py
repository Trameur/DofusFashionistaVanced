# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search among many pieces first solves over the ones its relaxation likes, then only over those a better set could still wear."""
import random
import time
from copy import deepcopy
from unittest import mock

import pulp

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, piece, stat_id,
                                         structure)
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_closest_search_too_large_to_prove_tries_the_pieces_its_relaxation_likes import (
    _WatchedModel)
from fashionistapulp import lpproblem
from fashionistapulp.model import Model

NO_SET = pulp.LpStatusNotSolved
NEVER = 10 ** 6
LIMIT = 90
PER_TYPE = 7
WEIGHTS = {'str': 1}


def set_of(items, bonus, number=0):
    item_set = deepcopy(structure().get_sets_list()[number])
    item_set.items = [item.id for item in items]
    item_set.bonus = bonus
    item_set.max_caps = []
    for item in items:
        item.set = item_set.id
    return item_set


def offered(types, lines):
    return [piece(type_name, one, number) for type_name in types
            for number, one in enumerate(lines)]


class _ManyPieces(BetaModelTestCase):

    many, counts = 0, (1, 2)

    def setUp(self):
        super().setUp()
        for name, value in (('_MANY_PIECES', self.many), ('_MANY_RUNELESS_PIECES', self.many),
                            ('_LIKELY_PIECES', self.counts)):
            patch = mock.patch.object(Model, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_model(self, items, minimums=None, ends=(), without=None, limit=LIMIT, start=None,
                  crashes=(), unliked=False, **kwargs):
        model = _WatchedModel(items, dict(ends), without, crashes, unliked=unliked)
        model.setup(build_input(WEIGHTS, None, minimums, **kwargs))
        before = self.bounds(model)
        model.run(2, warm_start=start, time_limit=limit)
        self.assertEqual(before, self.bounds(model))
        return model

    @staticmethod
    def bounds(model):
        return {column.name: (column.lowBound, column.upBound)
                for column in model.problem.pulp_lp.variables()}


@pulp_solver_required
class ASetProvenOverTheLikelyPiecesTests(_ManyPieces):

    counts = (2, 3)

    def setUp(self):
        super().setUp()
        self.items = offered(('Hat', 'Cloak'), [{'str': value} for value in (50, 40, 10)])
        self.likely = {self.items[at].id for at in (0, 1, 3, 4)}

    def test_no_other_piece_can_beat_it_so_one_more_solve_over_the_same_pieces_confirms_it(self):
        model = self.run_model(self.items)
        self.assertEqual([self.likely] * 2, model.freed)
        self.assertEqual(100, model.problem.objective_value)
        self.assertTrue(model.solution_is_proven())

    def test_with_no_time_for_more_it_is_proven_by_that_solve(self):
        model = self.run_model(self.items, limit=lpproblem.MIN_RERUN_SECONDS - 1)
        self.assertEqual([self.likely], model.freed)
        self.assertTrue(model.solution_is_proven())

    def test_a_worse_set_that_solve_calls_proven_is_not_the_answer(self):
        model = _WatchedModel(self.items, {})
        solve, column = model.problem.pulp_lp.solve, model.column(self.items[0])

        def wrong_once(solver):
            if not solver.mip or len(model.freed) != 0:
                return solve(solver)
            bound, column.upBound = column.upBound, 0
            status = solve(solver)
            column.upBound = bound
            return status
        model.problem.pulp_lp.solve = wrong_once
        model.setup(build_input(WEIGHTS, None, None))
        model.run(2, time_limit=LIMIT)
        self.assertEqual(2, len(model.freed))
        self.assertEqual(100, model.problem.objective_value)
        self.assertTrue(model.solution_is_proven())

    def test_few_pieces_are_all_solved_at_once(self):
        with mock.patch.object(Model, '_MANY_RUNELESS_PIECES', len(self.items)):
            model = self.run_model(self.items)
        self.assertEqual([], model.relaxations)
        self.assertEqual([{item.id for item in self.items}], model.freed)
        self.assertNotIn('likely_tried', model.get_search_state())

    def test_pieces_the_build_cannot_wear_are_not_counted(self):
        with mock.patch.object(Model, '_MANY_RUNELESS_PIECES', len(self.items) - 1):
            self.assertEqual([0], self.run_model(self.items).relaxations)
            model = self.run_model(self.items, forbidden=[self.items[0].id])
        self.assertEqual([], model.relaxations)
        self.assertEqual(90, model.problem.objective_value)

    def test_a_relaxation_that_fails_leaves_everything_to_one_solve(self):
        model = self.run_model(self.items, unliked=True)
        self.assertEqual([{item.id for item in self.items}], model.freed)
        self.assertTrue(model.solution_is_proven())

    def test_a_relaxation_cut_by_time_leaves_everything_to_one_solve(self):
        solve = lpproblem._solve

        def cut(lp, *args, whole=True, **kwargs):
            solve(lp, *args, whole=whole, **kwargs)
            if not whole:
                lp.sol_status = pulp.LpSolutionIntegerFeasible
        with mock.patch.object(lpproblem, '_solve', cut):
            model = self.run_model(self.items)
        self.assertEqual([{item.id for item in self.items}], model.freed)
        self.assertTrue(model.solution_is_proven())

    def test_a_build_with_nothing_to_gain_still_gets_a_set(self):
        model = _WatchedModel(self.items, {})
        model.setup(build_input({'vit': 0}, None, {'Strength': 60}))
        model.run(2, time_limit=LIMIT)
        self.assertEqual('Optimal', model.get_solved_status())


@pulp_solver_required
class ASetOfTheLikelyPiecesAnotherCouldBeatTests(_ManyPieces):

    MINIMUM = {'Vitality': 100}

    def setUp(self):
        super().setUp()
        lines = [{'str': 60}, {'str': 35, 'vit': 45}, {'str': 28, 'vit': 52}, {'vit': 90}, {'str': 1}]
        self.items = offered(('Hat', 'Cloak'), lines)
        self.useless = {self.items[4].id, self.items[9].id}

    def searched(self, **kwargs):
        return self.run_model(self.items, self.MINIMUM, **kwargs)

    def whole(self):
        with mock.patch.object(Model, '_MANY_RUNELESS_PIECES', NEVER):
            return self.searched()

    def test_the_whole_solve_follows_without_the_pieces_that_cannot_and_leaves_a_third_of_the_time(self):
        model, whole = self.searched(), self.whole()
        self.assertEqual(2, len(model.freed))
        self.assertFalse(self.useless & model.freed[1])
        self.assertLessEqual(model.limits[1], LIMIT * 2 / 3)
        self.assertTrue(model.solution_is_proven())
        self.assertAlmostEqual(whole.problem.objective_value, model.problem.objective_value)

    def test_it_stays_unproven_when_the_whole_solve_gives_nothing_or_denies_it(self):
        for end in (NO_SET, pulp.LpStatusInfeasible):
            with self.subTest(end=end):
                model = self.searched(ends={2: end})
                self.assertEqual('Optimal', model.get_solved_status())
                self.assertFalse(model.solution_is_proven())
                state = model.get_search_state()
                self.assertGreaterEqual(state['bound'], self.whole().problem.objective_value)
                self.assertNotIn('kept_runeless', state)

    def test_it_also_stays_when_nothing_could_be_removed_before_the_whole_solve(self):
        with mock.patch.object(Model, '_ceilings', return_value={}):
            model = self.searched(ends={2: pulp.LpStatusInfeasible})
        self.assertEqual(2, len(model.freed))
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertFalse(model.solution_is_proven())

    def test_with_no_time_for_more_it_is_the_answer_under_the_bound_of_the_relaxation(self):
        model = self.searched(limit=lpproblem.MIN_RERUN_SECONDS - 1)
        self.assertEqual(1, len(model.freed))
        self.assertFalse(model.solution_is_proven())
        state = model.get_search_state()
        best = self.whole().problem.objective_value
        self.assertGreaterEqual(state['bound'], best)
        self.assertLessEqual(state['objective'], best)

    def test_without_a_set_fewer_pieces_then_more_then_all_are_tried(self):
        best = self.whole().problem.objective_value
        for case in ({'ends': dict.fromkeys((1, 2, 3), NO_SET)}, {'crashes': (1, 2, 3)}):
            with self.subTest(case=sorted(case)):
                model = self.searched(**case)
                first, second, third, last = model.freed
                self.assertLess(second, first)
                self.assertLess(second, third)
                self.assertEqual({item.id for item in self.items}, last)
                self.assertTrue(model.solution_is_proven())
                self.assertAlmostEqual(best, model.problem.objective_value)

    def test_a_first_set_left_unproven_is_kept_by_the_solve_over_fewer_pieces(self):
        worn = [self.items[at] for at in (0, 4, 5, 9)]
        model = self.searched(without={1: worn})
        self.assertEqual(3, len(model.freed))
        self.assertLess(model.freed[1], {item.id for item in self.items})
        self.assertTrue(model.solution_is_proven())
        self.assertAlmostEqual(self.whole().problem.objective_value, model.problem.objective_value)

    def test_a_small_solve_that_calls_proven_a_set_under_the_one_in_hand_is_not_believed(self):
        best = [self.items[at] for at in (1, 2, 6, 7)]
        with mock.patch.object(Model, '_LIKELY_PIECES', (5, 5)):
            model = _WatchedModel(self.items, {}, {1: [self.items[4]]})
            solve, columns = model.problem.pulp_lp.solve, [model.column(item) for item in best]

            def worse(solver):
                if not solver.mip or len(model.freed) != 1:
                    return solve(solver)
                bounds = [column.upBound for column in columns]
                for column in columns:
                    column.upBound = 0
                status = solve(solver)
                for column, bound in zip(columns, bounds):
                    column.upBound = bound
                return status
            model.problem.pulp_lp.solve = worse
            model.setup(build_input(WEIGHTS, None, self.MINIMUM))
            model.run(2, time_limit=LIMIT)
        self.assertGreater(len(model.freed), 1)
        self.assertAlmostEqual(self.whole().problem.objective_value, model.problem.objective_value)

    def test_the_set_in_hand_at_a_crash_outlives_a_worse_one_found_on_other_weights(self):
        first = self.searched(limit=lpproblem.MIN_RERUN_SECONDS - 1).problem.objective_value
        for crashes in ((2,), (2, 3)):
            with self.subTest(crashes=crashes):
                model = self.searched(crashes=crashes)
                self.assertGreater(len(model.freed), 2)
                self.assertFalse(model.solution_is_proven())
                self.assertGreaterEqual(model.problem.objective_value, first)

    def test_the_first_solve_is_short_and_the_next_leaves_a_third_of_a_long_search(self):
        for limit, most, least in ((LIMIT, LIMIT * 2 / 3, 0), (LIMIT / 3, LIMIT / 3, LIMIT / 3 - 5)):
            with self.subTest(limit=limit):
                first, second = self.searched(limit=limit, ends={1: NO_SET}).limits[:2]
                self.assertLessEqual(first, Model._LIKELY_SECONDS)
                self.assertLessEqual(second, most)
                self.assertGreater(second, least)

    def test_a_first_set_due_soon_shortens_them(self):
        with lpproblem.first_set_by(time.monotonic() + 20):
            self.assertLessEqual(max(self.searched(ends={1: NO_SET}).limits[:2]), 20)

    def test_a_first_set_due_now_ends_them_and_leaves_the_rest_to_the_closest_one(self):
        with lpproblem.first_set_by(time.monotonic()), \
                mock.patch.object(Model, '_runeless_start', side_effect=AssertionError):
            model = self.searched(ends={1: NO_SET})
        self.assertEqual(1, len(model.freed))
        self.assertEqual('Not Solved', model.get_solved_status())
        self.assertTrue(model.get_search_state()['likely_tried'])

    def test_a_build_with_runes_starts_with_the_fewest(self):
        plain = self.searched()
        with mock.patch.object(Model, '_rune_columns', return_value=['rune']):
            model = self.searched()
        self.assertLess(model.freed[0], plain.freed[0])
        self.assertGreater(model.limits[0], Model._LIKELY_SECONDS)

    def test_a_build_with_runes_needs_fewer_pieces_for_them(self):
        with mock.patch.object(Model, '_MANY_RUNELESS_PIECES', NEVER):
            self.assertEqual([], self.searched().relaxations)
            with mock.patch.object(Model, '_rune_columns', return_value=['rune']):
                self.assertEqual([0], self.searched().relaxations)

    def test_the_pieces_of_a_given_start_are_in_it_and_the_start_is_the_one_compared(self):
        start = {'x_%d' % item.id: 1 for item in (self.items[2], self.items[7])}
        start.update({'p' + name[1:]: 1 for name in start})
        model = self.searched(start=start)
        self.assertLessEqual({self.items[2].id, self.items[7].id}, model.freed[0])
        self.assertEqual(model._worth(start), model.get_search_state()['start_objective'])

    def test_the_search_for_the_closest_set_keeps_its_own_solves(self):
        model = _WatchedModel(self.items, {})
        model.setup(build_input(WEIGHTS, None, {'Vitality': 1000}))
        shortfalls = model.add_elastic_minimums({'Vitality': 1000}, 200)
        model.minimise_shortfall(shortfalls)
        with mock.patch.object(Model, '_best_of_likely_pieces', side_effect=AssertionError):
            model.run(2, time_limit=LIMIT)
            model.hold_shortfall(shortfalls, model.get_shortfall(shortfalls))
            model.run(2, warm_start=model.get_search_state()['values'], time_limit=LIMIT)
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertTrue(model.solution_is_proven())

    def test_only_a_column_of_whole_values_gets_a_whole_ceiling(self):
        model = self.searched()
        for name, category in (('part', pulp.LpContinuous), ('whole', pulp.LpInteger)):
            model.problem.pulp_lp.addVariable(pulp.LpVariable(name, 0, cat=category))
        ceilings = model._ceilings({'part': (0, -2), 'whole': (0, -2)}, {}, 3)
        self.assertEqual({'part': 1.5, 'whole': 1},
                         {column.name: highest for column, highest in ceilings.items()})


@pulp_solver_required
class TheSameBestSetIsFoundTests(_ManyPieces):

    counts = (2, 4)
    TYPES = ('Hat', 'Cloak', 'Belt', 'Boots', 'Amulet', 'Ring')

    def build(self, seed, runes=None):
        rng = random.Random(seed)
        items = offered(self.TYPES, [{}] * PER_TYPE)
        for item in items:
            item.stats = [(stat_id(key), rng.randint(0, most))
                          for key, most in (('str', 60), ('vit', 60), ('int', 30))]
            if runes and rng.random() < 0.4:
                del item.stats[0]
        sets = [set_of([items[at * PER_TYPE + number] for at in rng.sample(range(len(self.TYPES)), 4)],
                       [(count, stat_id(rng.choice(('str', 'vit'))), rng.randint(20, 90))
                        for count in (2, 3, 4)], number)
                for number in range(2)]
        minimums = {'Vitality': rng.randint(120, 260), 'Intelligence': rng.randint(40, 90)}
        return SmallModel(items, sets), minimums

    def solved(self, seed, many, runes=None):
        model, minimums = self.build(seed, runes)
        locked = {'ring1': model.items_list[-1].id} if seed % 3 == 0 else None
        model.setup(build_input(WEIGHTS, runes, minimums, locked))
        with mock.patch.object(Model, '_MANY_RUNELESS_PIECES', many), \
                mock.patch.object(Model, '_MANY_PIECES', many), \
                mock.patch.object(Model, '_spend_fewest_runes'), \
                mock.patch.object(model.problem, 'run', wraps=model.problem.run) as run:
            model.run(2, time_limit=LIMIT)
        return (model.get_solved_status(), model.solution_is_proven(),
                model.problem.objective_value, run.call_count)

    def test_with_or_without_the_small_solve(self):
        for runes, seeds in ((None, 12), (2, 6)):
            for seed in range(seeds):
                with self.subTest(runes=runes, seed=seed):
                    status, proven, score, _count = self.solved(seed, NEVER, runes)
                    again = self.solved(seed, 0, runes)
                    self.assertEqual((status, proven), again[:2])
                    if score is not None:
                        self.assertAlmostEqual(score, again[2])
                        self.assertGreater(again[3], 1)

    def test_wearing_a_piece_costs_at_least_the_loss_it_is_removed_for(self):
        def relaxed(model):
            with model._worn_piece_rows():
                found = model.problem.relaxation()
            return found and (found, model._worth({name: value for name, (value, _cost) in found.items()}))
        checked = 0
        for seed in range(4):
            model, minimums = self.build(seed)
            model.setup(build_input(WEIGHTS, None, minimums))
            found, top = relaxed(model)
            losses = {name: loss for pieces in model._least_losses(found).values()
                      for name, loss in pieces.items() if loss > 1}
            for name in random.Random(seed).sample(sorted(losses), min(10, len(losses))):
                column = model.problem.pulp_vars[name]
                column.lowBound = 1
                forced = relaxed(model)
                column.lowBound = 0
                if forced:
                    checked += 1
                    self.assertLessEqual(forced[1], top - losses[name] + 1e-3)
        self.assertGreater(checked, 20)


@pulp_solver_required
class TheRelaxationWearsAWholeSetTests(BetaModelTestCase):

    def test_one_worn_piece_brings_no_share_of_a_bonus_of_three(self):
        items = offered(('Hat', 'Cloak', 'Belt'), [{'str': 1}])
        model = SmallModel(items, [set_of(items, [(3, stat_id('str'), 90)])])
        model.setup(build_input(WEIGHTS, forbidden=[items[1].id, items[2].id]))
        rows = list(model.problem.pulp_lp.constraints)
        with model._worn_piece_rows():
            relaxed = model.problem.relaxation()
        self.assertAlmostEqual(1, model._worth({name: value for name, (value, _cost)
                                                in relaxed.items()}))
        self.assertEqual(rows, list(model.problem.pulp_lp.constraints))
