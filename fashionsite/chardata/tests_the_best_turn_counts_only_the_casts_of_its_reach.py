# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The best turn counts the casts of the build's reach: Ranged, Mixed or Melee."""
import pickle
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

import chardata.spell_combo as spell_combo
from chardata.spell_combo import WeaponCastable, _turn_key, best_turn, castable_spells
from chardata.turn_reach import (MELEE, MELEE_REACH, MIXED, RANGED, deals_damage, turn_reach,
                                 within_reach)
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version

DREGGON_DAGGERS = 8414
ARCHAIC_BOW = 11756
AP = 12


def _stats():
    stats = {stat.key: 0 for stat in get_structure('dofus3').get_stats_list()}
    stats.update({'str': 900, 'agi': 100, 'int': 100, 'cha': 100, 'pow': 100, 'dam': 30,
                  'eardam': 40, 'ch': 30, 'hp': 4000})
    return stats


def _weapon(item_id):
    return WeaponCastable(ModelResultItem(get_structure('dofus3').get_item_by_id(item_id)))


def _melee_damage(castable):
    return castable.reach is not None and castable.reach <= MELEE_REACH and deals_damage(castable)


class _Osamodas(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.stats = _stats()
        self.spells = castable_spells('Osamodas', 200, 'dofus3')
        self.daggers = _weapon(DREGGON_DAGGERS)
        self.bow = _weapon(ARCHAIC_BOW)

    def turn(self, castables, reach=MIXED):
        return best_turn(self.stats, castables, AP, game_version='dofus3', caster_level=200,
                         reach=reach)


class TheReachModesTests(_Osamodas):

    def test_the_weapons_carry_their_range_from_the_game_data(self):
        self.assertEqual(1, self.daggers.reach)
        self.assertEqual(8, self.bow.reach)

    def test_ranged_leaves_melee_spells_and_melee_weapons_out_of_the_turn(self):
        castables = self.spells + [self.daggers]
        by_name = {castable.name: castable for castable in castables}
        _total, mixed = self.turn(castables)
        self.assertTrue(any(_melee_damage(by_name[name]) or name == self.daggers.name
                            for name, _damage in mixed))
        kept = within_reach(castables, RANGED)
        self.assertNotIn(self.daggers, kept)
        self.assertFalse(any(_melee_damage(castable) for castable in kept))
        _total, ranged = self.turn(castables, RANGED)
        self.assertTrue(ranged)
        for name, damage in ranged:
            self.assertNotEqual(self.daggers.name, name)
            if _melee_damage(by_name[name]):
                self.assertEqual(0, damage)

    def test_a_ranged_weapon_still_counts_in_ranged(self):
        self.assertEqual([self.bow], within_reach([self.bow], RANGED))
        _total, order = self.turn([self.bow], RANGED)
        self.assertEqual([self.bow.name], [name for name, _damage in order])

    def test_melee_keeps_only_melee_casts_and_melee_weapons(self):
        self.assertEqual([], within_reach([self.bow], MELEE))
        self.assertEqual([self.daggers], within_reach([self.daggers], MELEE))
        kept = within_reach(self.spells, MELEE)
        self.assertTrue(any(_melee_damage(castable) for castable in kept))
        for castable in kept:
            if castable.reach is not None and castable.reach > MELEE_REACH:
                self.assertFalse(deals_damage(castable))

    def test_a_melee_spell_keeps_its_buff_in_ranged(self):
        bear_cry = next(castable for castable in self.spells if castable.name == 'Bear Cry')
        self.assertTrue(_melee_damage(bear_cry))
        self.assertTrue(bear_cry.buffs)
        kept = next(castable for castable in within_reach(self.spells, RANGED)
                    if castable.name == 'Bear Cry')
        self.assertFalse(deals_damage(kept))
        self.assertEqual(bear_cry.buff_deltas(1), kept.buff_deltas(1))
        self.assertTrue(deals_damage(bear_cry))

    def test_mixed_gives_exactly_todays_turn(self):
        castables = self.spells + [self.daggers]
        self.assertIs(castables, within_reach(castables, MIXED))
        today = spell_combo._search_best_turn(self.stats, castables, AP, game_version='dofus3',
                                              caster_level=200)
        self.assertEqual(repr(today), repr(self.turn(castables)))
        self.assertEqual(repr(today), repr(best_turn(self.stats, castables, AP,
                                                     game_version='dofus3', caster_level=200)))


class TheReachInTheCacheKeyTests(_Osamodas):

    def test_the_cache_key_differs_per_mode(self):
        castables = self.spells + [self.daggers]
        keys = {_turn_key(self.stats, castables, AP, False, None, 'dofus3', False, 200,
                          reach=reach) for reach in (RANGED, MIXED, MELEE)}
        self.assertEqual(3, len(keys))

    def test_a_turn_in_one_mode_is_not_read_for_another(self):
        castables = self.spells + [self.daggers]
        self.turn(castables, RANGED)
        for reach in (MIXED, MELEE):
            with self.subTest(reach=reach), \
                    mock.patch.object(spell_combo, '_search_best_turn',
                                      wraps=spell_combo._search_best_turn) as searched:
                self.turn(castables, reach)
                self.assertEqual(1, searched.call_count)


class ABuildReadsItsReachTests(SimpleTestCase):

    def test_a_build_without_the_choice_reads_as_mixed(self):
        for options in (None, b'', pickle.dumps({}), pickle.dumps({'ap_exo': True}),
                        pickle.dumps({'turn_reach': 'far'}), b'not a pickle'):
            with self.subTest(options=options):
                self.assertEqual(MIXED, turn_reach(SimpleNamespace(id=1, options=options)))
        self.assertEqual(MIXED, turn_reach(SimpleNamespace(id=1)))

    def test_a_build_with_the_choice_reads_it(self):
        for reach in (RANGED, MIXED, MELEE):
            with self.subTest(reach=reach):
                char = SimpleNamespace(id=1, options=pickle.dumps({'turn_reach': reach}))
                self.assertEqual(reach, turn_reach(char))
