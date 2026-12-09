# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell's raw and on-target values are one cast as the turn counts it: normal and critical weighted by the crit odds, the burst apart from what lands later, and no search is cached."""
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spell_combo, spells_view
from chardata.spell_combo import (HpShare, best_turn, castable_spells, crit_chance,
                                  final_multiplier, get_damage_spells_for_version, least_cost,
                                  row_value)
from chardata.targets import read_target
from chardata.turn_reach import MIN_DISTANCE, MIXED
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'hp': 3900, 'final': 5}
TOKEN = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


def _classes(version):
    return sorted(name for name in get_damage_spells_for_version(version) if name != 'default')


def _plain(castable):
    """True for a spell whose one cast is one face of plain rows, nothing waiting, stacking or drawn."""
    faces = (castable.plain_alternatives or []) + (castable.crit_alternatives or [])
    return (len(castable.plain_alternatives or []) == 1 and len(castable.crit_alternatives or []) == 1
            and not any(isinstance(row, HpShare) for rows in faces for row in rows)
            and not castable.late_by_effect and not getattr(castable, 'recasts', None)
            and not castable.counter and not castable.buffs and not castable.needs_states
            and not castable.gives_states and not castable.takes_states
            and not castable.forbids_states and not castable.taken and not castable.random_draw
            and not getattr(castable, 'cost_growth', 0) and castable.cost > 0)


class AnOneCastValueTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _values(self, version, spells, target):
        return spells_view._per_spell_damage(_stats(version), spells, {}, version, False, 200,
                                             target, frozenset(), MIXED, MIN_DISTANCE)

    def test_it_is_what_best_turn_counts_for_a_turn_of_that_one_cast(self):
        for version in VERSIONS:
            set_current_game_version(version)
            target = read_target(version, TOKEN)[0]
            spells = castable_spells('Cra', 200, version)
            found = self._values(version, spells, target)
            self.assertTrue(found)
            for castable in spells:
                if castable.name not in found:
                    continue
                kept = [castable]
                raw = best_turn(_stats(version), kept, least_cost(castable),
                                game_version=version, caster_level=200)[1]
                landed = best_turn(_stats(version), kept, least_cost(castable),
                                   game_version=version, caster_level=200, target=target)[1]
                value = found[castable.name]
                with self.subTest(version=version, spell=castable.name):
                    self.assertAlmostEqual(raw[0][1] if raw else 0.0,
                                           value['raw'] + value['raw_delayed'], delta=0.012)
                    self.assertAlmostEqual(landed[0][1] if landed else 0.0,
                                           value['on_target'] + value['on_target_delayed'],
                                           delta=0.012)

    def test_it_is_the_normal_and_the_critical_row_weighted_by_the_odds_for_a_plain_spell(self):
        seen = 0
        for version in VERSIONS:
            set_current_game_version(version)
            stats = _stats(version)
            multiplier = final_multiplier(stats)
            target = read_target(version, TOKEN)[0]
            for char_class in _classes(version):
                spells = [castable for castable in castable_spells(char_class, 200, version)
                          if _plain(castable) and castable.crit_rate]
                found = self._values(version, spells, target)
                for castable in spells:
                    odds = crit_chance(castable.crit_rate, stats, version)
                    rows = [castable.plain_alternatives[0], castable.crit_alternatives[0]]
                    expected = [(1 - odds) * row_value(rows[0], stats, False, castable.is_spell,
                                                       multiplier, on)
                                + odds * row_value(rows[1], stats, True, castable.is_spell,
                                                   multiplier, on)
                                for on in (None, target)]
                    if castable.name not in found:
                        self.assertEqual([0, 0], [round(value, 2) for value in expected])
                        continue
                    seen += 1
                    with self.subTest(version=version, spell=castable.name):
                        self.assertAlmostEqual(expected[0], found[castable.name]['raw'],
                                               delta=0.006)
                        self.assertEqual(0, found[castable.name]['raw_delayed'])
                        self.assertAlmostEqual(expected[1], found[castable.name]['on_target'],
                                               delta=0.006)
        self.assertGreater(seen, 20)

    def test_a_resisted_spell_is_worth_less_on_the_target_and_a_weak_one_more(self):
        set_current_game_version('dofus3')
        spells = castable_spells('Cra', 200, 'dofus3')
        tough = self._values('dofus3', spells, read_target('dofus3', 'c60.60.60.60.60_0.0.0.0.0_0_0_0_m')[0])
        weak = self._values('dofus3', spells, read_target('dofus3', 'c-60.-60.-60.-60.-60_0.0.0.0.0_0_0_0_m')[0])
        self.assertEqual(set(tough), set(weak))
        def whole(value, key):
            return value[key] + value[key + '_delayed']

        for name in tough:
            with self.subTest(spell=name):
                self.assertLess(whole(tough[name], 'on_target'), whole(tough[name], 'raw'))
                self.assertGreater(whole(weak[name], 'on_target'), whole(weak[name], 'raw'))
                self.assertEqual(tough[name]['raw'], weak[name]['raw'])

    def test_only_a_spell_that_damages_is_listed_by_its_canonical_name(self):
        set_current_game_version('dofus3')
        spells = castable_spells('Cra', 200, 'dofus3')
        target = read_target('dofus3', TOKEN)[0]
        found = self._values('dofus3', spells, target)
        names = {castable.name for castable in spells}
        self.assertTrue(set(found) <= names)
        for name, value in found.items():
            self.assertEqual({'raw', 'on_target', 'raw_delayed', 'on_target_delayed'}, set(value))
            self.assertTrue(any(value.values()))

    def test_a_delayed_hit_is_reported_apart_from_the_burst(self):
        seen = 0
        for version in VERSIONS:
            set_current_game_version(version)
            target = read_target(version, TOKEN)[0]
            for char_class in _classes(version):
                spells = [castable for castable in castable_spells(char_class, 200, version)
                          if castable.delayed_plain and not getattr(castable, 'recasts', None)]
                found = self._values(version, spells, target)
                for castable in spells:
                    value = found.get(castable.name)
                    if value is None or not value['on_target_delayed']:
                        continue
                    seen += 1
                    turn = best_turn(_stats(version), [castable], least_cost(castable),
                                     game_version=version, caster_level=200, target=target)[1]
                    with self.subTest(version=version, spell=castable.name):
                        self.assertGreater(value['on_target_delayed'], 0)
                        self.assertAlmostEqual(turn[0][1], value['on_target']
                                               + value['on_target_delayed'], delta=0.012)
        self.assertGreater(seen, 0)

    def test_no_search_goes_through_the_turn_cache(self):
        set_current_game_version('dofus3')
        spells = castable_spells('Cra', 200, 'dofus3')
        target = read_target('dofus3', TOKEN)[0]
        with mock.patch('chardata.spell_combo.best_turn',
                        side_effect=AssertionError('cached path')):
            found = self._values('dofus3', spells, target)
        self.assertTrue(found)
        self.assertIsNone(caches['best_turn'].get(spell_combo._turn_key(
            _stats('dofus3'), spells[:1], 99, False, None, 'dofus3', False, 200, target)))

    def test_a_spell_cast_first_in_the_full_turn_is_worth_its_value_there(self):
        seen = 0
        for version in VERSIONS:
            set_current_game_version(version)
            target = read_target(version, TOKEN)[0]
            for char_class in _classes(version):
                spells = castable_spells(char_class, 200, version)
                found = self._values(version, spells, target)
                by_name = {castable.name: castable for castable in spells}
                _total, order = best_turn(_stats(version), spells, 11, game_version=version,
                                          caster_level=200, target=target)
                before = []
                for name, gained in order:
                    castable = by_name[name]
                    if name not in before and _plain(castable) and name in found and all(
                            _plain(by_name[earlier]) for earlier in before):
                        seen += 1
                        value = found[name]
                        with self.subTest(version=version, spell=name):
                            self.assertAlmostEqual(
                                gained, value['on_target'] + value['on_target_delayed'],
                                delta=0.012)
                    before.append(name)
        self.assertGreater(seen, 20)
