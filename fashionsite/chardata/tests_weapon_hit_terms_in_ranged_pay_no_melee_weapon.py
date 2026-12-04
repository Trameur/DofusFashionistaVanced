# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In Ranged the search pays no melee weapon for its hits, and the best-turn panel says so."""
import pickle
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.spell_combo import castable_spells
from chardata.spells_view import _best_combo, _localized_spell_name
from chardata.turn_reach import MELEE_REACH, MIXED, RANGED
from chardata.weapon_terms import candidate_weapons, weapon_hit_terms
from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionistapulp.translation import get_supported_language

DREGGON_DAGGERS = 8414
FLINTY_DAGGERS = 14132
BLADE_O_VEN = 8098
ARCHAIC_BOW = 11756
BRUTATAX_WAND = 15216
KOUARTZ_WAND = 6519
SLEEPING_VENERABLE_ONES_BOW = 31800
SEARCHED = (DREGGON_DAGGERS, FLINTY_DAGGERS, BLADE_O_VEN, ARCHAIC_BOW, BRUTATAX_WAND, KOUARTZ_WAND,
            SLEEPING_VENERABLE_ONES_BOW)


def _stats():
    stats = {key: 0 for key in STAT_NAME_TO_KEY.values()}
    stats.update({'str': 900, 'agi': 100, 'int': 100, 'cha': 100, 'pow': 150, 'dam': 30,
                  'eardam': 40, 'ch': 30, 'cridam': 20, 'hp': 4000, 'ap': 12})
    return stats


class _Solution(object):

    def __init__(self, stats, weapon=None):
        self.items = {'Weapon': [weapon] if weapon is not None else []}
        self.input = {}
        self._stats = stats

    def get_stats_total(self):
        return dict(self._stats)


def _osamodas(reach):
    return SimpleNamespace(id=1, game_version='dofus3', char_class='Osamodas', level=200,
                           options=pickle.dumps({'turn_reach': reach}))


class _DofusThree(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)


class TheWeaponTermsFollowTheReachTests(_DofusThree):

    def terms(self, reach):
        structure = get_structure('dofus3')
        forbidden = {item.id for item in candidate_weapons(structure, 200, set())} - set(SEARCHED)
        model_input = SimpleNamespace(objective_values={'str': 120, 'agi': 0, 'int': 0, 'cha': 0,
                                                        'hp': 25},
                                      empty_slot_types=[], locked_equips={},
                                      forbidden_equips=forbidden)
        with mock.patch('chardata.solution.get_solution_from_minimal',
                        return_value=_Solution(_stats())):
            return weapon_hit_terms(_osamodas(reach), object(), model_input)

    def test_weapon_hit_terms_in_ranged_give_no_term_to_a_melee_weapon(self):
        structure = get_structure('dofus3')

        def melee(item_id):
            span = structure.get_weapon_for_item(structure.get_item_by_id(item_id)).range
            return span[-1] <= MELEE_REACH
        mixed = self.terms(MIXED)
        self.assertTrue(any(melee(item_id) for item_id in mixed))
        ranged = self.terms(RANGED)
        self.assertIn(KOUARTZ_WAND, ranged)
        self.assertIn(SLEEPING_VENERABLE_ONES_BOW, ranged)
        self.assertFalse([item_id for item_id in ranged if melee(item_id)])


class TheBestTurnPanelFollowsTheReachTests(_DofusThree):

    def test_the_panel_in_ranged_counts_no_melee_damage_and_names_its_reach(self):
        structure = get_structure('dofus3')
        daggers = ModelResultItem(structure.get_item_by_id(FLINTY_DAGGERS))
        self.assertLessEqual(daggers.weapon_range[-1], MELEE_REACH)
        reach = {_localized_spell_name(castable.name, get_supported_language(), 'dofus3',
                                       castable.spell_id): castable.reach
                 for castable in castable_spells('Osamodas', 200, 'dofus3')}
        mixed = _best_combo(_osamodas(MIXED), _Solution(_stats(), daggers), 'dofus3')
        self.assertEqual('', mixed['reach_note'])
        self.assertIn(daggers.localized_name, [cast['name'] for cast in mixed['casts']])
        self.assertTrue(any((reach.get(cast['name']) or 0) <= MELEE_REACH and cast['damage'] > 0
                            for cast in mixed['casts'] if cast['name'] in reach))
        ranged = _best_combo(_osamodas(RANGED), _Solution(_stats(), daggers), 'dofus3')
        self.assertTrue(ranged['reach_note'])
        self.assertEqual(RANGED, ranged['reach'])
        self.assertNotIn(daggers.localized_name, [cast['name'] for cast in ranged['casts']])
        names = {cast['name']: cast['damage'] for cast in ranged['casts']}
        for name, cells in reach.items():
            if cells is not None and cells <= MELEE_REACH and name in names:
                self.assertEqual(0, names[name])
