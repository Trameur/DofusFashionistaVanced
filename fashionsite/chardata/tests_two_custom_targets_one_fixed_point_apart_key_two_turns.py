# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two typed targets one point apart in any value key two turns, and in a version that counts fixed resistances they land two totals."""
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

import chardata.spell_combo as spell_combo
from chardata.spell_combo import _turn_key, best_turn, castable_spells
from chardata.targets import TARGET_VERSIONS, read_target
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.structure import get_structure, set_current_game_version

STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'hp': 3900}
BASE = ('10.20.30.40.50', '20.25.30.35.40', 5, 6, 7000, 'm')


def _token(**changes):
    parts = list(BASE)
    for index, value in changes.items():
        parts[int(index[1:])] = value
    return 'c%s_%s_%d_%d_%d_%s' % tuple(parts)


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


class TwoCustomTargetsTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _key(self, version, token):
        return _turn_key(_stats(version), castable_spells('Cra', 200, version), 11, False,
                         None, version, False, 200, read_target(version, token)[0])

    def _turn(self, version, token):
        with mock.patch.object(spell_combo, '_search_best_turn',
                               wraps=spell_combo._search_best_turn) as searched:
            turn = best_turn(_stats(version), castable_spells('Cra', 200, version), 11,
                             game_version=version, caster_level=200,
                             target=read_target(version, token)[0])
        return turn, searched.call_count

    def test_one_fixed_point_apart_in_any_element_gives_two_keys_in_every_version(self):
        for version in TARGET_VERSIONS:
            set_current_game_version(version)
            base = self._key(version, _token())
            for element in range(5):
                fixed = [20, 25, 30, 35, 40]
                fixed[element] += 1
                with self.subTest(version=version, element=element):
                    self.assertNotEqual(base, self._key(
                        version, _token(p1='.'.join(str(value) for value in fixed))))

    def test_one_point_apart_in_every_other_value_gives_two_keys_and_the_same_value_one(self):
        changes = [{'p0': '11.20.30.40.50'}, {'p2': 6}, {'p3': 7}, {'p4': 7001}, {'p5': 'p'}]
        for version in TARGET_VERSIONS:
            set_current_game_version(version)
            base = self._key(version, _token())
            self.assertEqual(base, self._key(version, _token()))
            for change in changes:
                with self.subTest(version=version, change=change):
                    self.assertNotEqual(base, self._key(version, _token(**change)))

    def test_a_version_that_counts_fixed_resistances_lands_two_totals_and_caches_both(self):
        counting = [version for version in TARGET_VERSIONS if load_rules(version).enabled('F')]
        self.assertIn('dofus2', counting)
        self.assertIn('touch', counting)
        for version in counting:
            set_current_game_version(version)
            caches['best_turn'].clear()
            one, searches = self._turn(version, _token())
            with self.subTest(version=version):
                self.assertEqual(1, searches)
                other, searches = self._turn(version, _token(p1='21.26.31.36.41'))
                self.assertEqual(1, searches)
                self.assertNotEqual(one[0], other[0])
                again, searches = self._turn(version, _token())
                self.assertEqual(0, searches)
                self.assertEqual(repr(one), repr(again))

    def test_a_version_that_does_not_count_them_still_keys_them_apart(self):
        for version in TARGET_VERSIONS:
            if load_rules(version).enabled('F'):
                continue
            set_current_game_version(version)
            caches['best_turn'].clear()
            one, _searches = self._turn(version, _token())
            other, searches = self._turn(version, _token(p1='21.26.31.36.41'))
            with self.subTest(version=version):
                self.assertEqual(1, searches)
                self.assertEqual(one[0], other[0])
