# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The second solve of a Ranged build carries the range hinges read on its first set, and a stopped search keeps them."""
import copy
import pickle
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.fashion_action import (_bind_search, _new_search, continuation_input, search_turn,
                                     solve_with_weapon_hits)
from chardata.range_hinges import lowest_range, range_hinges
from chardata.turn_reach import DISTANCE_OPTION, MELEE, MIXED, OPTION, RANGED
from chardata.weapon_terms import weapon_hit_terms
from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY
from fashionistapulp.model import SOLVER_RULES_REVISION, ModelInput
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

FAR_DEADLINE = 10 ** 9
MINOTOT_SCEPTRE = 8275
WEIGHTS = {'str': 10, 'int': 0, 'cha': 0, 'agi': 120, 'ch': 50, 'hp': 25}
HINGES = ((2, 310.5), (4, 120.25))
DISTANCE = 10
OWN_REACH = 7


def _char(reach=RANGED, distance=DISTANCE, game_version='dofus3', char_class='Cra'):
    return SimpleNamespace(id=1, game_version=game_version, char_class=char_class, level=200,
                           options=pickle.dumps({'priority': 'damage', OPTION: reach,
                                                 DISTANCE_OPTION: distance}),
                           aspects=pickle.dumps({'agi'}))


def _input(**fields):
    given = dict(objective_values=dict(WEIGHTS), item_terms={}, forbidden_equips=set(), locked_equips={},
                 empty_slot_types=[], minimum_stats={}, maximum_stats={}, options={})
    given.update(fields)
    return SimpleNamespace(**given)


def _run(model_input, hinges, second='second', terms=None):
    calls = []

    def solve_once(solve_input, deadline=None, longest=None):
        calls.append((copy.copy(solve_input), deadline, longest))
        return 'Optimal', {}, 'first' if len(calls) == 1 else second

    with mock.patch('chardata.fashion_action.weapon_hit_terms',
                    terms or mock.Mock(return_value={})), \
            mock.patch('chardata.fashion_action.crit_hinges', return_value=None), \
            mock.patch('chardata.fashion_action.range_hinges', return_value=hinges) as read:
        solved = solve_with_weapon_hits(_char(), solve_once, model_input, FAR_DEADLINE, 6)
    return solved, calls, read


class TheSecondSolveCarriesTheRangeHingesTests(SimpleTestCase):

    def test_the_hinges_go_to_the_second_solve_only(self):
        model_input = _input()
        solved, calls, read = _run(model_input, HINGES)
        self.assertEqual('second', solved[2])
        self.assertEqual(2, len(calls))
        self.assertEqual(HINGES, calls[1][0].range_hinges)
        self.assertFalse(hasattr(calls[0][0], 'range_hinges'))
        self.assertFalse(hasattr(model_input, 'range_hinges'))
        self.assertEqual(WEIGHTS, calls[1][0].objective_values)
        self.assertEqual('first', read.call_args[0][1])

    def test_no_hinge_sets_no_attribute_and_solves_once(self):
        solved, calls, _read = _run(_input(), ())
        self.assertEqual('first', solved[2])
        self.assertEqual(1, len(calls))
        self.assertFalse(hasattr(calls[0][0], 'range_hinges'))

    def test_the_weapon_terms_are_read_at_the_range_of_the_highest_hinge(self):
        terms = mock.Mock(return_value={})
        model_input = _input()
        _run(model_input, HINGES, terms=terms)
        self.assertEqual(mock.call(_char(), 'first', model_input, range_total=4), terms.call_args)

    def test_without_hinges_the_weapon_terms_are_read_as_before(self):
        terms = mock.Mock(return_value={})
        model_input = _input()
        _run(model_input, (), terms=terms)
        self.assertEqual(mock.call(_char(), 'first', model_input), terms.call_args)

    def test_hinges_that_cannot_be_read_leave_the_first_solve_as_it_is(self):
        calls = []

        def solve_once(solve_input, deadline=None, longest=None):
            calls.append(solve_input)
            return 'Optimal', {}, 'first'

        with mock.patch('chardata.fashion_action.weapon_hit_terms', return_value={}), \
                mock.patch('chardata.fashion_action.crit_hinges', return_value=None), \
                mock.patch('chardata.fashion_action.range_hinges', side_effect=ValueError('bad set')), \
                self.assertLogs('chardata.fashion_action', 'ERROR'):
            solved = solve_with_weapon_hits(_char(), solve_once, _input(), FAR_DEADLINE, 6)
        self.assertEqual('first', solved[2])
        self.assertEqual(1, len(calls))


class AStoppedSearchCarriesTheRangeHingesTests(SimpleTestCase):

    STATE = {'objective': 10.0, 'bound': 12.0, 'values': {'x_1': 1}}
    PLAN = ('turn', 10)

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')

    def plain(self):
        return ModelInput(200, {'agi': 900}, {'ap': 12}, {}, {7, 9}, dict(WEIGHTS),
                          {'ap_exo': False}, 'Cra', 0)

    def weighed(self):
        return _run(self.plain(), HINGES)[1][1][0]

    def stopped(self, solve_input):
        minimal = ModelResultMinimal({'weapon': MINOTOT_SCEPTRE}, {}, {})
        minimal.proven = False
        minimal.data_version = '3.7'
        minimal.rules = SOLVER_RULES_REVISION
        minimal.search = _new_search(self.STATE, solve_input, 90)
        _bind_search(minimal, self.plain(), self.PLAN, search_turn(_char()))
        return pickle.loads(pickle.dumps(minimal))

    def continued(self, solve_input):
        stored = self.stopped(solve_input)
        with mock.patch('chardata.fashion_action.current_data_version', return_value='3.7'), \
                mock.patch('chardata.fashion_action.get_stats_weights', return_value=dict(WEIGHTS)), \
                mock.patch('chardata.fashion_action._model_input', return_value=self.plain()), \
                mock.patch('chardata.fashion_action.guard_plan', return_value=self.PLAN):
            return continuation_input(None, _char(), stored)

    def test_the_search_keeps_the_hinges_its_input_had(self):
        self.assertEqual(HINGES, _new_search(self.STATE, self.weighed(), 90)['range_hinges'])
        self.assertEqual(HINGES, self.stopped(self.weighed()).search['range_hinges'])

    def test_a_search_without_hinges_is_stored_as_before(self):
        self.assertNotIn('range_hinges', _new_search(self.STATE, self.plain(), 90))
        self.assertNotIn('range_hinges', _new_search(self.STATE, _input(), 90))
        self.assertNotIn('range_hinges', self.stopped(self.plain()).search)

    def test_a_continued_search_gets_the_hinges_back(self):
        weighed, solve_input = self.weighed(), self.continued(self.weighed())
        self.assertEqual(HINGES, solve_input.range_hinges)
        self.assertEqual(weighed.cache_key(), solve_input.cache_key())
        self.assertEqual(hash(weighed), hash(solve_input))

    def test_a_search_of_the_first_solve_gets_no_hinges(self):
        solve_input = self.continued(self.plain())
        self.assertEqual((), solve_input.range_hinges)
        self.assertEqual(self.plain().cache_key(), solve_input.cache_key())


class ASearchGoesOnOnlyForTheTurnItWasSolvedForTests(SimpleTestCase):

    STATE = AStoppedSearchCarriesTheRangeHingesTests.STATE
    PLAN = AStoppedSearchCarriesTheRangeHingesTests.PLAN

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')

    def plain(self):
        return AStoppedSearchCarriesTheRangeHingesTests.plain(self)

    def stored(self, solved_for):
        minimal = ModelResultMinimal({'weapon': MINOTOT_SCEPTRE}, {}, {})
        minimal.proven = False
        minimal.data_version = '3.7'
        minimal.rules = SOLVER_RULES_REVISION
        minimal.search = _new_search(self.STATE, self.plain(), 90)
        if solved_for is not None:
            _bind_search(minimal, self.plain(), self.PLAN, search_turn(solved_for))
        else:
            _bind_search(minimal, self.plain(), self.PLAN)
        return pickle.loads(pickle.dumps(minimal))

    def goes_on(self, stored, char):
        with mock.patch('chardata.fashion_action.current_data_version', return_value='3.7'), \
                mock.patch('chardata.fashion_action.get_stats_weights', return_value=dict(WEIGHTS)), \
                mock.patch('chardata.fashion_action._model_input', return_value=self.plain()), \
                mock.patch('chardata.fashion_action.guard_plan', return_value=self.PLAN):
            return continuation_input(None, char, stored) is not None

    def test_a_ranged_search_carries_its_reach_and_distance(self):
        stored = self.stored(_char())
        self.assertEqual((RANGED, DISTANCE), stored.search['turn'])
        self.assertTrue(self.goes_on(stored, _char()))

    def test_a_change_of_distance_or_reach_stops_the_search(self):
        stored = self.stored(_char())
        for char in (_char(distance=8), _char(distance=2), _char(MIXED), _char(MELEE)):
            with self.subTest(reach=search_turn(char)):
                self.assertFalse(self.goes_on(stored, char))

    def test_a_mixed_search_is_stored_as_before_and_old_searches_read_mixed(self):
        mixed = self.stored(_char(MIXED))
        self.assertEqual(self.stored(None).search, mixed.search)
        self.assertNotIn('turn', mixed.search)
        self.assertTrue(self.goes_on(mixed, _char(MIXED)))
        self.assertTrue(self.goes_on(mixed, _char(MIXED, distance=2)))
        for char in (_char(), _char(distance=2), _char(MELEE)):
            with self.subTest(reach=search_turn(char)):
                self.assertFalse(self.goes_on(mixed, char))


class _Solution(object):

    def __init__(self, stats):
        self.items = {'Weapon': []}
        self.input = {}
        self._stats = stats

    def get_stats_total(self):
        return dict(self._stats)


def _stats(range_total):
    stats = {key: 0 for key in STAT_NAME_TO_KEY.values()}
    stats.update({'str': 100, 'agi': 900, 'int': 100, 'cha': 100, 'pow': 100, 'dam': 30,
                  'airdam': 40, 'ch': 30, 'cridam': 20, 'hp': 4000, 'ap': 12, 'range': range_total})
    return stats


class TheHingesAreReadOnTheFirstSetTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def read(self, char, range_total=0, model_input=None):
        with mock.patch('chardata.solution.get_solution_from_minimal',
                        return_value=_Solution(_stats(range_total))):
            return range_hinges(char, object(), model_input or _input())

    def test_a_cra_at_ten_cells_gets_hinges_within_the_range_cap(self):
        hinges = self.read(_char())
        self.assertTrue(hinges)
        totals = [total for total, _value in hinges]
        self.assertEqual(sorted(set(totals)), totals)
        self.assertTrue(all(lowest_range('dofus3', 200) < total <= 6 for total in totals))
        self.assertTrue(all(value > 0 for _total, value in hinges))

    def test_a_set_with_the_range_keeps_its_hinges(self):
        self.assertEqual([total for total, _value in self.read(_char())],
                         [total for total, _value in self.read(_char(), range_total=6)])

    def test_a_range_floor_drops_the_hinges_it_already_holds(self):
        floored = self.read(_char(), model_input=_input(minimum_stats={'Range': 3}))
        self.assertTrue(floored)
        self.assertTrue(all(total > 3 for total, _value in floored))

    def test_at_a_spells_own_reach_the_range_the_gear_can_lose_is_priced(self):
        osamodas = _char(distance=OWN_REACH, char_class='Osamodas')
        hinges = dict(self.read(osamodas))
        self.assertIn(0, hinges)
        self.assertGreater(hinges[0], 0)
        self.assertIn(1, hinges)
        self.assertEqual(hinges, dict(self.read(osamodas, range_total=-1)))
        floored = self.read(osamodas, model_input=_input(minimum_stats={'Range': 0}))
        self.assertEqual([total for total in hinges if total > 0],
                         [total for total, _value in floored])

    def terms(self, char, range_total, raised=None):
        with mock.patch('chardata.solution.get_solution_from_minimal',
                        return_value=_Solution(_stats(range_total))):
            return weapon_hit_terms(char, object(), _input(), range_total=raised)

    def test_the_weapon_terms_read_at_a_raised_range_are_those_of_a_set_at_that_range(self):
        osamodas = _char(distance=OWN_REACH + 1, char_class='Osamodas')
        at_two = self.terms(osamodas, 2)
        self.assertEqual(at_two, self.terms(osamodas, 0, raised=2))
        self.assertNotEqual(at_two, self.terms(osamodas, 0))
        self.assertEqual(at_two, self.terms(osamodas, 2, raised=0))

    def test_at_two_cells_no_range_under_one_is_priced(self):
        self.assertEqual((), self.read(_char(distance=2, char_class='Osamodas'), range_total=-3))

    def test_no_hinge_outside_a_ranged_dofus_three_build(self):
        for char in (_char(MIXED), _char(game_version='beta'), _char(game_version='retro')):
            with self.subTest(char=char.game_version):
                self.assertEqual((), self.read(char))
        self.assertEqual((), range_hinges(_char(), None, _input()))

    def test_two_cells_need_no_range(self):
        self.assertEqual((), self.read(_char(distance=2)))
