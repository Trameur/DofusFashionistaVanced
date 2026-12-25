# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search aimed at a monster grade follows its resistances and its own turn; without an aim the solver input stays."""
import copy
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata import fashion_action, fight_value
from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.crit_curve import SetView
from chardata.fight_value import (AIM_OPTION, HARMLESS, ROUNDS, Aim, Fight, Trade, aimed_input, aimed_weights,
                                  best_fight, fight_score, harmless_turn, own_trade, read_aim, read_fight)
from chardata.models import SolutionMemory
from chardata.options import set_setup_choices
from chardata.presets import PERCENT_RESIST_KEYS, WEIGHTS_ONLY_OPTION, apply_setup_choices
from chardata.solution_memory import DatabaseSolutionMemory, EmptySolutionMemory
from chardata.solver_guard import pulp_solver_required
from chardata.spell_combo import castable_spells
from chardata.stats_weights import get_stats_weights
from chardata.targets import ELEMENTS, Target, _monster_index
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import STATS as MONSTER_STATS, row, spell, target
from chardata.version_copy import copy_build
from chardata.weapon_terms import TurnReader
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY, percent_resist_cap
from fashionistapulp.structure import set_current_game_version

ROW_ELEMENT = {'neut': 0, 'earth': 1, 'fire': 2, 'water': 3, 'air': 4}
EVEN_STATS = {key: 0 for key in MONSTER_STATS}
EVEN_STATS['action_points'] = 10
WEIGHTS = dict({key: 240 for key in PERCENT_RESIST_KEYS}, str=120, int=120, agi=10, pow=200, dam=700, earthdam=400,
               firedam=400, ch=240, cridam=100, hp=20, vit=20, ap=20000, mp=2400, range=1000, crires=4,
               **{element + 'res': 20 for element in ELEMENTS})


def monster(percent=(0,) * 5, flat=(0,) * 5, hits=None, **fields):
    """The Aim at a monster of these resistances whose one spell hits for {element: damage}."""
    spells = [spell([row(damage, element=ROW_ELEMENT[element], zone='P') for element, damage in (hits or {}).items()],
                    cost=5)]
    held = Target(version='dofus3', kind='monster', ref=('m', 1, 1), level=200, hp=5000, percent=percent, flat=flat,
                  **fields)
    return Aim(held, (spells, frozenset(), EVEN_STATS), load_rules('dofus3'))


def set_view(char, _solution, on=None):
    stats = {key: 0 for key in STAT_NAME_TO_KEY.values()}
    stats.update(ch=20, cridam=20, ap=11, dam=60, pow=100, **char.played)
    reader = TurnReader(stats, castable_spells(char.char_class, 200, 'dofus3'), 11, 'dofus3', 200, target=on)
    return SetView(reader, None, stats)


class _AimedWeights(SimpleTestCase):

    def weights(self, aim, build=None, played=None, typed=None):
        char = SimpleNamespace(id=1, char_class='Iop', level=200, game_version='dofus3', options=None, aspects=None,
                               played=played or {'str': 900})
        with mock.patch.object(fight_value, '_set_view', side_effect=set_view), \
                mock.patch.object(fight_value, 'build_target', return_value=build or target()), \
                mock.patch.object(fight_value, '_standard_weights', return_value=WEIGHTS):
            return aimed_weights(char, dict(WEIGHTS, **(typed or {})), None, aim)


class AttackWeightsFollowTheMonsterTests(_AimedWeights):

    def test_the_same_percent_in_every_element_leaves_the_attack_weights(self):
        aimed = self.weights(monster(percent=(30,) * 5))
        for key in ('str', 'pow', 'dam', 'earthdam'):
            with self.subTest(key=key):
                self.assertAlmostEqual(1, aimed[key] / WEIGHTS[key], delta=0.04)

    def test_a_fixed_resistance_raises_what_a_point_adds_to_the_turn(self):
        aimed = self.weights(monster(flat=(60,) * 5))
        for key in ('str', 'dam', 'earthdam'):
            with self.subTest(key=key):
                self.assertGreater(aimed[key], 1.04 * WEIGHTS[key])

    def test_the_element_the_monster_resists_least_gains_on_the_other(self):
        played = {'str': 600, 'int': 600}
        on_fire = self.weights(monster(percent=(60, -30, 0, 0, 60)), played=played)
        on_earth = self.weights(monster(percent=(-30, 60, 0, 0, -30)), played=played)
        self.assertGreater(on_fire['int'] / on_fire['str'], 1.5 * on_earth['int'] / on_earth['str'])
        self.assertGreater(on_fire['firedam'] / on_fire['earthdam'], on_earth['firedam'] / on_earth['earthdam'])

    def test_every_other_stat_keeps_its_weight(self):
        aimed = self.weights(monster(percent=(60, -30, 0, 0, 60), hits={'fire': 400}))
        self.assertEqual({key: WEIGHTS[key] for key in ('hp', 'vit', 'ap', 'mp', 'range')},
                         {key: aimed[key] for key in ('hp', 'vit', 'ap', 'mp', 'range')})


class DefenseWeightsFollowTheMonstersTurnTests(_AimedWeights):

    def test_a_turn_spread_over_the_five_elements_leaves_the_percent_weights(self):
        aimed = self.weights(monster(hits={element: 400 for element in ELEMENTS}))
        for key in PERCENT_RESIST_KEYS:
            with self.subTest(key=key):
                self.assertAlmostEqual(1, aimed[key] / WEIGHTS[key], delta=0.05)

    def test_a_turn_in_one_element_puts_the_whole_worth_on_it(self):
        aimed = self.weights(monster(hits={'fire': 400}))
        self.assertAlmostEqual(5, aimed['fireresper'] / WEIGHTS['fireresper'], delta=0.2)
        self.assertGreater(aimed['fireres'], WEIGHTS['fireres'])
        for element in ('neut', 'earth', 'water', 'air'):
            with self.subTest(element=element):
                self.assertEqual((0, 0), (aimed[element + 'resper'], aimed[element + 'res']))

    def test_a_resistance_is_worth_its_elements_share_of_the_turn(self):
        aimed = self.weights(monster(hits={'fire': 600, 'water': 200}))
        self.assertAlmostEqual(3, aimed['fireresper'] / aimed['waterresper'], delta=0.2)

    def test_many_small_hits_make_the_fixed_resistance_worth_more_than_one_large(self):
        small = [spell([row(30, element=2, zone='P')], cost=1)]
        large = [spell([row(300, element=2, zone='P')], cost=10)]
        fixed = [self.weights(monster()._replace(attacker=(spells, frozenset(), EVEN_STATS)))['fireres']
                 for spells in (small, large)]
        self.assertGreater(fixed[0], 5 * fixed[1])

    def test_a_resistance_at_its_cap_keeps_the_worth_that_holds_it_there(self):
        cap = percent_resist_cap('dofus3')
        aimed = self.weights(monster(hits={'fire': 400}), build=target().replace(percent=(20, cap + 8, 20, 20, 20)))
        self.assertGreater(aimed['fireresper'], 4 * WEIGHTS['fireresper'])

    def test_a_resistance_is_worth_less_the_further_the_turn_falls_below_a_harmless_one(self):
        weak, weaker = (self.weights(monster(hits={'fire': damage}), build=target(hp=20000))['fireresper']
                        for damage in (400, 200))
        self.assertLess(weak, 5 * WEIGHTS['fireresper'] * 0.9)
        self.assertLess(weaker, 0.7 * weak)

    def test_a_monster_that_deals_nothing_leaves_the_defense_weights(self):
        aimed = self.weights(monster(percent=(30,) * 5))
        for key in PERCENT_RESIST_KEYS + ('fireres', 'crires'):
            self.assertEqual(WEIGHTS[key], aimed[key])


class TheBuildsOwnChoicesWinTests(_AimedWeights):

    def test_a_weight_typed_by_hand_is_left_as_typed(self):
        typed = {'int': 119, 'pow': 150, 'waterresper': 5, 'fireres': 3, 'dam': 0}
        aimed = self.weights(monster(percent=(60, -30, 0, 0, 60), flat=(60,) * 5, hits={'fire': 400}),
                             played={'str': 600, 'int': 600}, typed=typed)
        self.assertEqual(typed, {key: aimed[key] for key in typed})
        self.assertNotEqual(WEIGHTS['fireresper'], aimed['fireresper'])
        self.assertNotEqual(WEIGHTS['str'], aimed['str'])

    def test_the_minimums_locks_and_bans_reach_the_aimed_solve_untouched(self):
        plain = SimpleNamespace(objective_values=dict(WEIGHTS), item_terms={}, aim=None, minimum_stats={'AP': 12},
                                locked_equips={'hat': 8}, forbidden_equips={9}, maximum_stats={'HP': (1, 'a')})
        before = copy.deepcopy(plain)
        with mock.patch.multiple(fight_value, _solution_of=mock.Mock(), aimed_weights=mock.Mock(return_value={'str': 1}),
                                 range_hinges=mock.Mock(return_value=()), weapon_hit_terms=mock.Mock(return_value={}),
                                 crit_hinges=mock.Mock(return_value=None)):
            aimed = aimed_input(SimpleNamespace(), plain, 'a set', monster())
        self.assertEqual(before, plain)
        self.assertEqual({'str': 1}, aimed.objective_values)
        for field in ('minimum_stats', 'locked_equips', 'forbidden_equips', 'maximum_stats'):
            with self.subTest(field=field):
                self.assertIs(getattr(plain, field), getattr(aimed, field))

    def test_the_trade_of_hp_against_damage_is_the_one_the_weights_make(self):
        char = SimpleNamespace(id=1, char_class='Iop', level=200, game_version='dofus3', played={'str': 900})
        totals = dict({key: 20 for key in PERCENT_RESIST_KEYS}, hp=4000)
        solution = SimpleNamespace(get_stats_total=lambda: totals)
        with mock.patch.object(fight_value, '_set_view', side_effect=set_view):
            even = own_trade(char, WEIGHTS, solution)
            careful = own_trade(char, dict(WEIGHTS, hp=40), solution)
            reckless = own_trade(char, dict(WEIGHTS, hp=0, **{key: 0 for key in PERCENT_RESIST_KEYS}), solution)
        self.assertAlmostEqual(2 * even.hp, careful.hp)
        self.assertEqual(even.taken, careful.taken)
        self.assertEqual((0, 0), reckless)


class TheBetterFightIsKeptTests(SimpleTestCase):

    AIM = monster()

    def kept(self, fights, proven=None, finished=True, trade=Trade(0.25, 0.25)):
        results = [SimpleNamespace(proven=one) for one in proven or [True] * len(fights)]
        tried = [('Optimal', {}, result) for result in results]
        with mock.patch.multiple(fight_value, _solution_of=mock.Mock(side_effect=lambda _char, result: result),
                                 own_trade=mock.Mock(return_value=trade),
                                 read_fight=mock.Mock(side_effect=fights)):
            return best_fight(None, {}, tried, self.AIM, finished)[2], results

    def test_the_set_that_fights_best_is_kept_and_the_plain_one_on_a_tie(self):
        plain, worse, better = Fight(3000, 500, 4000, 5000), Fight(3100, 900, 4000, 5000), Fight(3000, 400, 4000, 5000)
        for fights, index in (([plain, worse], 0), ([plain, worse, better], 2), ([plain, plain], 0)):
            with self.subTest(index=index, tried=len(fights)):
                result, results = self.kept(fights)
                self.assertIs(results[index], result)
                self.assertEqual(index, result.aim['kept'])

    def test_an_aimed_set_replaces_the_plain_one_only_from_one_percent_better(self):
        plain = Fight(3000, 500, 4000, 5000)
        for dealt, index in ((3000 * 1.0099, 0), (3000 * 1.0101, 1)):
            with self.subTest(dealt=dealt):
                self.assertEqual(index, self.kept([plain, plain._replace(dealt=dealt)])[0].aim['kept'])
        between, best = plain._replace(dealt=3000 * 1.005), plain._replace(dealt=3000 * 1.012)
        self.assertEqual(2, self.kept([plain, between, best])[0].aim['kept'])

    def test_damage_and_hp_are_never_given_up_against_a_turn_already_harmless(self):
        for plain, aimed, trade in (
                (Fight(3374, 103, 4829, 6439), Fight(3227, 21, 3923, 5042), Trade(0.46, 0.85)),
                (Fight(3216, 62, 4829, 6439), Fight(2641, 0, 4001, 4820), Trade(0.46, 0.85)),
                (Fight(734, 18, 711, 733), Fight(580, 0, 606, 622), Trade(0.11, 0.22))):
            with self.subTest(plain=plain):
                self.assertEqual(0, self.kept([plain, aimed], trade=trade)[0].aim['kept'])

    def test_against_a_monster_that_hits_no_set_hp_is_worth_what_the_build_pays_for_it(self):
        plain, frail = Fight(3000, 0, 4000, 5000), Fight(3060, 0, 3000, 3750)
        for trade, index in ((Trade(0.5, 0), 0), (Trade(0, 0.5), 1)):
            with self.subTest(trade=trade):
                self.assertEqual(index, self.kept([plain, frail], trade=trade)[0].aim['kept'])

    def test_a_set_without_a_turn_never_wins(self):
        result, results = self.kept([Fight(0, 1, 9000, 9000), Fight(100, 900, 900, 900)])
        self.assertIs(results[1], result)

    def test_an_aimed_set_is_neither_proven_nor_unproven_and_the_plain_one_keeps_its_own_proof(self):
        fights = [Fight(3000, 500, 4000, 5000), Fight(3500, 500, 4000, 5000)]
        for proven in ([True, False], [False, True]):
            with self.subTest(proven=proven):
                result, _results = self.kept(fights, proven)
                self.assertIsNone(result.proven)
                self.assertIs(False, result.aim['proven'])
                plain, _results = self.kept(fights[::-1], proven)
                self.assertIs(proven[0], plain.proven)
                self.assertIs(False, plain.aim['proven'])
        self.assertIsNone(self.kept(fights)[0].proven)
        self.assertIs(True, self.kept(fights)[0].aim['proven'])
        self.assertIs(False, self.kept(fights, finished=False)[0].aim['proven'])

    def test_the_score_pays_one_percent_of_damage_for_four_of_the_turn_taken(self):
        even = Trade(0.25, 0.25)
        before = fight_score(Fight(1000, 500, 4000, 5000), even, 200)
        self.assertAlmostEqual(before, fight_score(Fight(1000 * 1.1, 500 * 1.1 ** 4, 4000, 5000), even, 200))
        self.assertAlmostEqual(before, fight_score(Fight(1000 / 1.1, 500, 4000 * 1.1 ** 4, 5000), even, 200))

    def test_a_turn_already_harmless_earns_nothing_more_for_shrinking(self):
        trade = Trade(0.25, 0.9)
        harmless = harmless_turn([Fight(1000, 1, 4000, 5000)])
        self.assertEqual(HARMLESS * 4000, harmless)
        scores = [fight_score(Fight(1000, taken, 4000, 5000), trade, harmless)
                  for taken in (0, 1, harmless, 2 * harmless)]
        self.assertEqual(scores[0], scores[1])
        self.assertEqual(scores[0], scores[2])
        self.assertLess(scores[3], scores[2])


class TheAimedSolvesFollowThePlainOneTests(SimpleTestCase):

    def run_it(self, aim, sets, seconds=1000, reading=None, proven=True):
        """(the solve kept, the inputs the aimed solves ran on, the results each was weighed on)."""
        self.finished = None
        plain = ('Optimal', {}, SimpleNamespace(item_per_slot={'hat': 'plain'}))
        left = [('Optimal', {}, worn and SimpleNamespace(item_per_slot={'hat': worn}, proven=proven)) for worn in sets]
        asked, weighed_on = [], []

        def solve(solve_input, deadline=None, longest=None):
            asked.append(solve_input)
            return left.pop(0)

        def aimed(_char, _input, result, _aim):
            weighed_on.append(result.item_per_slot['hat'])
            if reading is not None:
                raise reading
            return 'aimed %d' % len(weighed_on)

        def best(_char, _weights, tried, _aim, finished):
            self.finished = finished
            return tried[-1]

        with mock.patch.object(fashion_action, 'aimed_input', side_effect=aimed), \
                mock.patch.object(fashion_action, 'best_fight', side_effect=best):
            kept = fashion_action._aimed_solve(SimpleNamespace(id=1), SimpleNamespace(objective_values={}), plain, solve,
                                               fashion_action.deadline_in(seconds), aim)
        return kept, asked, weighed_on, plain

    def test_a_build_without_an_aim_keeps_its_solve_and_reads_nothing(self):
        kept, asked, weighed_on, plain = self.run_it(None, [])
        self.assertIs(plain, kept)
        self.assertEqual(([], []), (asked, weighed_on))

    def test_each_aimed_solve_is_weighed_on_the_set_before_it(self):
        worn = ['set %d' % number for number in range(ROUNDS)]
        kept, asked, weighed_on, _plain = self.run_it(monster(), worn)
        self.assertEqual(['plain'] + worn[:-1], weighed_on)
        self.assertEqual(ROUNDS, len(asked))
        self.assertEqual(worn[-1], kept[2].item_per_slot['hat'])

    def test_the_solves_stop_on_a_set_already_seen_or_none(self):
        for sets in (['plain'], [None]):
            with self.subTest(sets=sets):
                kept, asked, _weighed_on, plain = self.run_it(monster(), sets)
                self.assertIs(plain, kept)
                self.assertEqual(1, len(asked))

    def test_no_aimed_solve_starts_without_the_time_for_one(self):
        kept, asked, _weighed_on, plain = self.run_it(monster(), ['other'], seconds=1)
        self.assertIs(plain, kept)
        self.assertEqual([], asked)

    def test_no_aimed_solve_starts_once_its_reading_took_the_time_left(self):
        clock, asked = [0.0], []

        def slow(*_args):
            clock[0] += 12
            return 'aimed'
        plain = ('Optimal', {}, SimpleNamespace())
        with mock.patch.object(fashion_action, 'time', SimpleNamespace(monotonic=lambda: clock[0])), \
                mock.patch.object(fashion_action, 'aimed_input', side_effect=slow), \
                mock.patch.object(fashion_action, 'best_fight', side_effect=lambda _char, _weights, tried, *_rest: tried[0]):
            kept = fashion_action._aimed_solve(SimpleNamespace(id=1), SimpleNamespace(objective_values={}), plain,
                                               lambda *args: asked.append(args), 20, monster())
        self.assertIs(plain, kept)
        self.assertEqual([], asked)

    def test_the_rounds_are_finished_only_when_they_ran_out_or_settled_on_a_proven_solve(self):
        every = ['set %d' % number for number in range(ROUNDS)]
        for sets, seconds, proven, finished in ((every, 1000, True, True), (['plain'], 1000, True, True),
                                                (['plain'], 1000, False, False), ([None], 1000, True, False),
                                                ([every[0], None], 1000, True, False), ([], 1, True, False)):
            with self.subTest(sets=sets, seconds=seconds, proven=proven):
                self.run_it(monster(), sets, seconds=seconds, proven=proven)
                self.assertIs(finished, self.finished)

    def test_a_reading_that_fails_keeps_the_plain_set(self):
        with self.assertLogs('chardata.fashion_action', 'ERROR'):
            kept, asked, _weighed_on, plain = self.run_it(monster(), ['other'], reading=ValueError('unreadable'))
        self.assertIs(plain, kept)
        self.assertEqual([], asked)

    def test_an_aimed_solve_that_fails_keeps_the_plain_set_and_one_the_memory_lacks_asks_for_the_solver(self):
        plain = ('Optimal', {}, SimpleNamespace())

        def run(error):
            with mock.patch.object(fashion_action, 'aimed_input', return_value='aimed'), \
                    mock.patch.object(fashion_action, 'best_fight', side_effect=lambda _char, _weights, tried, *_rest: tried[0]):
                return fashion_action._aimed_solve(SimpleNamespace(id=1), SimpleNamespace(objective_values={}), plain,
                                                   mock.Mock(side_effect=error), fashion_action.deadline_in(1000), monster())
        with self.assertLogs('chardata.fashion_action', 'ERROR'):
            self.assertIs(plain, run(RuntimeError('no solver')))
        self.assertRaises(fashion_action.SearchNeeded, run, fashion_action.SearchNeeded())

    def test_an_aimed_input_is_solved_once_on_the_prices_it_came_with(self):
        solve_once = mock.Mock(return_value=('Optimal', {}, 'a set'))
        with mock.patch.object(fashion_action, 'counts_damage', return_value=True), \
                mock.patch.object(fashion_action, 'range_hinges', side_effect=AssertionError('read again')), \
                mock.patch.object(fashion_action, 'weapon_hit_terms', side_effect=AssertionError('read again')):
            fashion_action.solve_with_weapon_hits(None, solve_once, SimpleNamespace(aim=monster()))
        self.assertEqual(1, solve_once.call_count)

    def test_a_priority_build_is_aimed_under_the_floors_of_its_safeguard(self):
        aim, floors, asked = monster(), {'HP': 3000}, []

        def aimed(_char, solve_input, solved, _solve, _deadline, given):
            asked.append((solve_input.minimum_stats, given))
            return solved

        with mock.patch.multiple(fashion_action, balanced_weights=mock.Mock(return_value={'hp': 1}),
                                 guard_reading=mock.Mock(return_value={'value': 1, 'totals': {}}),
                                 guarded_stats=mock.DEFAULT, stat_floors=mock.DEFAULT, get_char_aspects=mock.DEFAULT,
                                 guard_minimums=mock.Mock(return_value=floors), _settle_guard=mock.DEFAULT,
                                 _priced_solve=lambda _char, _input, unpriced, _solve, _deadline: unpriced,
                                 _aimed_solve=aimed):
            fashion_action._guarded_solve(
                SimpleNamespace(id=1), SimpleNamespace(objective_values={'str': 1}, minimum_stats={}),
                ('effective_hp', 10), mock.Mock(return_value=('Optimal', {}, SimpleNamespace())), aim)
        self.assertEqual([(floors, aim)], asked)


class _ABuild(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.request = RequestFactory().get('/')
        self.request.user = User.objects.create_user('aimer', 'aimer@test.local', 'pw-aimer-1')
        self.request.game_version = 'dofus3'
        self.request.session = {}
        self.char = create_build(self.request, 'Iop', 60, {'str'}, 'dofus3')

    def aim_at(self, token, version='dofus3'):
        set_setup_choices(self.char, {AIM_OPTION: token and {'version': version, 'target': token}})

    def model_input(self):
        return fashion_action._model_input(self.request, self.char, get_stats_weights(self.char))

    def tokens(self, count, level=60):
        """count tokens of monsters near the level that can be aimed at, two grades of the first among them."""
        found = []
        for monster_id, _names, grades in _monster_index('dofus3')[0]:
            near = ['m%d.%d' % (monster_id, grade) for grade, at, _hp in grades if at and abs(at - level) <= 10]
            if len(near) < 2:
                continue
            for token in near[:1 if found else 2]:
                self.aim_at(token)
                aim = read_aim(self.char)[0]
                if aim is not None and any(one.rows for one in aim.attacker[0]):
                    found.append(token)
            if len(found) >= count:
                self.aim_at(None)
                return found
        raise AssertionError('not enough monsters to aim at')


class TheDefaultWeightsAreNotReadAsTypedTests(_ABuild):

    def test_a_build_left_on_its_defaults_has_no_weight_typed_by_hand_whatever_its_priority(self):
        for level in (60, 200):
            for priority in ('balanced', 'damage', 'defense', 'heals'):
                char = create_build(self.request, 'Iop', level, {'str'}, 'dofus3')
                apply_setup_choices(char, {'str'}, priority=priority, reset=True)
                weights = get_stats_weights(char)
                with self.subTest(level=level, priority=priority):
                    self.assertEqual(set(), fight_value._typed_by_hand(char, weights))
                    self.assertEqual({'pow'}, fight_value._typed_by_hand(char, dict(weights, pow=weights['pow'] + 1)))


class TheKeyTellsTheAimsApartTests(_ABuild):

    def test_a_build_without_an_aim_keeps_the_key_of_an_input_that_never_had_one(self):
        asked = self.model_input()
        before = copy.copy(asked)
        del before.aim
        self.assertEqual((before.cache_key(), hash(before)), (asked.cache_key(), hash(asked)))

    def test_dropping_the_aim_gives_the_key_and_the_input_back(self):
        before = self.model_input()
        self.aim_at(self.tokens(1)[0])
        self.assertNotEqual(before.cache_key(), self.model_input().cache_key())
        self.aim_at(None)
        self.assertEqual(vars(before), vars(self.model_input()))

    def test_every_monster_and_every_grade_has_its_own_key(self):
        keys, hashes = {self.model_input().cache_key()}, {hash(self.model_input())}
        tokens = self.tokens(4)
        for token in tokens:
            self.aim_at(token)
            keys.add(self.model_input().cache_key())
            hashes.add(hash(self.model_input()))
        self.assertEqual((len(tokens) + 1,) * 2, (len(keys), len(hashes)))

    def test_the_same_monster_has_the_same_key_twice(self):
        self.aim_at(self.tokens(1)[0])
        self.assertEqual(self.model_input().cache_key(), self.model_input().cache_key())

    def test_a_refused_aim_leaves_the_input_of_a_build_without_one(self):
        before = self.model_input()
        for token, version in (('m999999999.1', 'dofus3'), ('nonsense', 'dofus3'), (self.tokens(1)[0], 'beta')):
            self.aim_at(token, version)
            with self.subTest(token=token, version=version):
                self.assertEqual(before.cache_key(), self.model_input().cache_key())

    def test_an_aimed_input_reads_back_from_the_solution_memory(self):
        self.aim_at(self.tokens(1)[0])
        asked = self.model_input()
        memory = DatabaseSolutionMemory()
        memory.get(asked)
        memory.put(asked, ('Infeasible', None, None))
        kept = read_char_blob(SolutionMemory.objects.get(input_hash=asked.cache_key()).input, None, 'input')
        self.assertEqual(asked.cache_key(), kept.cache_key())
        self.assertEqual(asked.aim.attacker, kept.aim.attacker)

    def test_a_copy_to_the_sibling_version_leaves_the_aim_behind(self):
        self.aim_at(self.tokens(1)[0])
        self.request.session = SessionStore()
        copied = copy_build(self.request, self.char, 'beta')[0]
        options = read_char_blob(copied.options, {}, 'options', copied)
        self.assertNotIn(AIM_OPTION, options)
        self.assertIn('ap_exo', options)

    def test_a_stopped_aimed_search_is_not_searched_on(self):
        self.aim_at(self.tokens(1)[0])
        asked = self.model_input()
        stopped = SimpleNamespace(proven=False, item_per_slot={}, data_version=fashion_action.current_data_version('dofus3'), search={
            'start': b'x', 'key': asked.cache_key(), 'plan': fashion_action.guard_plan(self.char)})
        self.assertIsNone(fashion_action.continuation_input(self.request, self.char, stopped))
        self.aim_at(None)
        stopped.search['key'] = self.model_input().cache_key()
        self.assertIsNotNone(fashion_action.continuation_input(self.request, self.char, stopped))


class WhatCannotBeAimedAtTests(_ABuild):

    def refusal(self, token, version='dofus3'):
        self.aim_at(token, version)
        aim, why = read_aim(self.char)
        self.assertIsNone(aim)
        return why

    def test_each_refusal_says_why(self):
        token = self.tokens(1)[0]
        self.assertEqual((None, ''), read_aim(self.char))
        self.assertEqual('version', self.refusal(token, 'beta'))
        self.assertEqual('monster', self.refusal('m999999999.1'))
        self.assertEqual('grade', self.refusal(token.split('.')[0] + '.99'))
        self.assertEqual('malformed', self.refusal('m1'))
        self.assertEqual('malformed', self.refusal(12))
        self.assertEqual('kind', self.refusal('c0.0.0.0.0_0.0.0.0.0_0_0_0_m'))

    def test_a_monster_without_its_characteristics_is_refused(self):
        token = self.tokens(1)[0]
        with mock.patch.object(fight_value, 'read_attacker', return_value=None):
            self.assertEqual('characteristics', self.refusal(token))

    def test_a_build_that_leaves_its_best_turn_out_is_searched_on_its_weights_alone(self):
        token = self.tokens(1)[0]
        set_setup_choices(self.char, {WEIGHTS_ONLY_OPTION: True})
        before = self.model_input().cache_key()
        self.assertEqual('weights', self.refusal(token))
        self.assertEqual(before, self.model_input().cache_key())

    def test_a_game_whose_files_hold_no_characteristics_is_refused(self):
        for version in ('dofus2', 'touch', 'retro'):
            self.char.game_version = version
            with self.subTest(version=version):
                self.assertEqual('version', self.refusal('m1.1', version))


@pulp_solver_required
class AnAimedSearchEndsOnTheBetterFightTests(_ABuild):

    def search(self, memory=None):
        kept = []
        with mock.patch.object(fashion_action, 'MEMORY', memory or EmptySolutionMemory()):
            fashion_action._fashion(self.request, self.char.id, self.char, False, None,
                                    store=lambda _char, _stats, result: kept.append(result))
        return kept[0]

    def test_the_set_kept_never_fights_the_monster_worse_than_the_plain_set(self):
        (token,) = self.tokens(2)[:1]
        plain = self.search()
        self.assertFalse(hasattr(plain, 'aim'))
        self.aim_at(token)
        aim = read_aim(self.char)[0]
        aimed = self.search()
        self.assertEqual(token, aimed.aim['target'])
        self.assertGreater(aimed.aim['solves'], 1)
        sets = [fight_value._solution_of(self.char, result) for result in (plain, aimed)]
        trade = own_trade(self.char, get_stats_weights(self.char), sets[0])
        fights = [read_fight(self.char, one, aim) for one in sets]
        before, after = (fight_score(fight, trade, harmless_turn(fights)) for fight in fights)
        self.assertGreaterEqual(after, before)

    def test_an_aimed_search_leaves_what_the_plain_one_remembers(self):
        memory = DatabaseSolutionMemory()
        plain = self.search(memory)
        self.aim_at(self.tokens(2)[0])
        self.assertGreater(self.search(memory).aim['solves'], 1)
        self.aim_at(None)
        again = self.search(memory)
        self.assertFalse(hasattr(again, 'aim'))
        self.assertEqual((plain.proven, plain.item_per_slot), (again.proven, again.item_per_slot))
