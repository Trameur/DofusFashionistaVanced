import hashlib
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from chardata import fashion_action, solution_scores
from chardata.tests_a_caster_state_lends_the_casts_made_after_it_is_put import _cast
from chardata.tests_dofus3_weapon_hits_enter_the_objective import _Solution, _input, _stats
from chardata.tests_the_second_solve_carries_the_range_hinges import _char
from chardata.turn_reach import MIN_DISTANCE, MIXED
from chardata.weapon_terms import weapon_hit_terms, worn_weapon_hits
from fashionistapulp import weapon_forge
from fashionistapulp.dofus_constants import NEUTRAL, WATER, DamageDigest
from fashionistapulp.model import SOLVER_RULES_REVISION
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version

CHOICE = {'damage': (WATER, 'strong'), 'steal': None}
WEIGHTS = {'cha': 1}


def _blade(item):
    piece = ModelResultItem(None)
    piece.id, piece.name, piece.item_added = item.id, item.name, True
    piece.ap, piece.uses_per_turn, piece.crit_chance = 4, 1, 0
    piece.non_crit_hits = {NEUTRAL: item.hits}
    piece.crit_hits = None
    return piece


class EachWeaponIsPricedWithTheSavedConversionTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.char = _char(MIXED, char_class='Bladesmith')
        self.char.weapon_forge = weapon_forge.write_choice(CHOICE)

    def test_the_score_and_the_search_price_each_line_of_each_weapon(self):
        first = SimpleNamespace(id=1, name='Blue blade', stats=[], hits=[DamageDigest(40, 40, NEUTRAL)])
        other = SimpleNamespace(id=2, name='Twin blade', stats=[],
                                hits=[DamageDigest(60, 60, NEUTRAL),
                                      DamageDigest(10, 10, NEUTRAL, steals=True)])
        stats = _stats(ap=4, str=100, int=500)
        solution = _Solution(stats)
        with mock.patch('chardata.solution.get_solution_from_minimal', return_value=solution), \
                mock.patch('chardata.weapon_terms.candidate_weapons', return_value=[first, other]), \
                mock.patch.object(get_structure('dofus3'), 'get_item_by_id',
                                  side_effect={1: first, 2: other}.__getitem__), \
                mock.patch('fashionistapulp.modelresult.ModelResultItem', side_effect=_blade) as made, \
                mock.patch('chardata.spell_combo.castable_spells', return_value=[_cast('Tap', 4, 1)]):
            for choice, expected in ((CHOICE, {1: 38, 2: 78}), ({}, {1: 238, 2: 418})):
                with self.subTest(choice=choice):
                    made.reset_mock()
                    self.char.weapon_forge = weapon_forge.write_choice(choice)
                    blade = _blade(first)
                    blade.mage_weapon_smartly(stats, choice)
                    solution.items['Weapon'] = [blade]
                    self.assertEqual(expected, weapon_hit_terms(
                        self.char, object(), _input(WEIGHTS), per_point=1))
                    if choice:
                        self.assertAlmostEqual(95, worn_weapon_hits(self.char, solution, WEIGHTS))
                    made.assert_called_once_with(other)

    def test_only_automatic_weapons_keep_the_score_stored_before_forging_counted(self):
        solution = _Solution({'ap': 4})
        solution.item_list = [SimpleNamespace(slot='weapon', id=1, item_added=True)]
        for forge, expected in ((self.char.weapon_forge, None), ('', 595)):
            with self.subTest(forge=forge):
                self.char.weapon_forge = forge
                parts = (1, 'dofus3', self.char.char_class, 200, MIXED, MIN_DISTANCE, forge,
                         False, [('cha', 1)], [('weapon', 1)], [('ap', 4)])
                key = 'weapon_hits:' + hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()
                solution.weapon_hits = (key, 'test', 595)
                self.assertEqual(expected, solution_scores._weapon_hits(
                    self.char, solution, WEIGHTS, 'dofus3', stored_only=True))

    def test_a_stored_search_stops_when_the_conversion_changes_or_is_cleared(self):
        plain = _input(WEIGHTS, minimum_stats={}, cache_key=lambda *_rules: 1, aim=None)
        state = {'objective': 38, 'bound': 40, 'values': {'x_1': 1}}
        stored = SimpleNamespace(proven=False, data_version='test', rules=SOLVER_RULES_REVISION,
                                 search=fashion_action._new_search(state, plain, 90))
        fashion_action._bind_search(stored, plain, None, fashion_action.search_turn(self.char))
        with mock.patch.object(fashion_action, '_model_input', return_value=plain), \
                mock.patch.object(fashion_action, 'get_stats_weights', return_value=WEIGHTS), \
                mock.patch.object(fashion_action, 'guard_plan', return_value=None), \
                mock.patch.object(fashion_action, 'current_data_version', return_value='test'):
            self.assertIsNotNone(fashion_action.continuation_input(None, self.char, stored))
            for choice in ({'damage': (WATER, 'weak'), 'steal': None}, {}):
                with self.subTest(choice=choice):
                    self.char.weapon_forge = weapon_forge.write_choice(choice)
                    self.assertIsNone(fashion_action.continuation_input(None, self.char, stored))
