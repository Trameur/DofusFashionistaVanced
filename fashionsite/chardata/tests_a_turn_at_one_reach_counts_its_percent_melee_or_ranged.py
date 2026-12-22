# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A melee or ranged turn counts % Melee or % Ranged Damage and a build target's resistance to it, on hits landing with their cast, where the version's record sources the rule; a mixed turn counts neither."""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import gettext, override

from chardata import compare_sets_view, duels, fight_value, presets, spell_modifier_values, spells_view
from chardata.options import set_setup_choices
from chardata.spell_combo import (castable_spells, conditional_extras, delayed_by_cast,
                                  final_multiplier, one_cast_damage, row_value)
from chardata.stat_availability import stats_with_no_source
from chardata.targets import Target, build_target
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build, turn_patches
from chardata.tests_the_panel_names_the_stats_it_leaves_out import LANGUES, NOTE, _AvecDesBuilds, _texte
from chardata.turn_reach import DEALT_AT, HIT_REACH, MELEE, MIN_DISTANCE, MIXED, OPTION, RANGED, at_reach
from fashionistapulp.combat.rules import RecordError, check_record, load_rules, read_record, record_path
from fashionistapulp.dofus_constants import BaseDamage
from fashionistapulp.structure import get_structure, set_current_game_version

COUNTING = ('dofus3', 'beta', 'dofus2')
NOT_COUNTING = ('touch', 'touchbeta', 'retro', 'retrobeta')
REACH_STATS = ('permedam', 'perrandam', 'respermee', 'resperran')
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')
ATTACK = {'str': 700, 'agi': 600, 'int': 500, 'cha': 400, 'pow': 100, 'dam': 30, 'ch': 30, 'ap': 12,
          'hp': 4000, 'perspedam': 10, 'final': 5, 'permedam': 20, 'perrandam': 30}
DEFENSE = {'str': 800, 'pow': 100, 'ap': 11, 'hp': 4200, 'fireresper': 20, 'airresper': 10,
           'respermee': 15, 'resperran': 25, 'resperwea': 5}

# Fire 100 with 100 Intelligence: 200 raw, less 20 fixed and 25 %: 135
HIT_STATS = {'int': 100, 'perspedam': 10, 'final': 10, 'permedam': 20, 'perrandam': 30}
TARGET = dict(percent=(0, 25, 0, 0, 0), flat=(0, 20, 0, 0, 0), received=(15, 25, 0), is_player=True)
ON_TARGET = {
    # 135 > 148 spell > 177 melee > 194 final > 164 resisted; ranged: 148 > 192 > 211 > 158
    'dofus3': {MIXED: 162, MELEE: 164, RANGED: 158},
    'beta': {MIXED: 162, MELEE: 164, RANGED: 158},
    # 135 > 148 spell > 177 melee > 150 resisted > 165 final; ranged: 148 > 192 > 144 > 158
    'dofus2': {MIXED: 162, MELEE: 165, RANGED: 158},
}


def _stats(version, wanted):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(wanted)
    return stats


def _fire_hit(roll=100):
    return BaseDamage(min_dam=roll, max_dam=roll, element='fire', steals=False, heals=False)


class _InVersions(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')


class OneHitTests(_InVersions):

    def _hit(self, version, reach, target=None, **stats):
        own = at_reach(_stats(version, dict(HIT_STATS, **stats)), reach, version)
        return row_value([_fire_hit()], own, False, True, final_multiplier(own), target)

    def test_a_hit_on_a_build_target_is_the_one_worked_out_by_hand(self):
        for version, expected in ON_TARGET.items():
            target = Target(version=version, **TARGET)
            for reach, value in expected.items():
                with self.subTest(version=version, reach=reach):
                    self.assertEqual(value, self._hit(version, reach, target))

    def test_a_raw_hit_is_multiplied_after_the_spell_percent(self):
        for version in COUNTING:
            with self.subTest(version=version):
                self.assertAlmostEqual(242.0, self._hit(version, MIXED))
                self.assertAlmostEqual(290.4, self._hit(version, MELEE))
                self.assertAlmostEqual(314.6, self._hit(version, RANGED))

    def test_a_weapon_hit_takes_the_same_percent_on_top_of_its_own(self):
        stats = _stats('dofus3', dict(HIT_STATS, perweadam=50))
        mixed = row_value([_fire_hit()], stats, False, False, 1.0)
        melee = row_value([_fire_hit()], at_reach(stats, MELEE, 'dofus3'), False, False, 1.0)
        self.assertAlmostEqual(300.0, mixed)
        self.assertAlmostEqual(360.0, melee)

    def test_a_negative_resistance_raises_the_hit(self):
        target = Target(version='dofus3', **dict(TARGET, received=(-10, 0, 0)))
        self.assertEqual(213, self._hit('dofus3', MELEE, target))

    def test_a_monster_has_no_resistance_to_a_reach(self):
        target = Target(version='dofus3', **dict(TARGET, received=None, is_player=False))
        self.assertEqual(194, self._hit('dofus3', MELEE, target))


class WhereTheRuleIsSourcedTests(_InVersions):

    def test_a_version_that_counts_a_reach_sources_its_rule_and_its_place(self):
        for version in COUNTING:
            record = read_record(record_path(version))
            with self.subTest(version=version):
                self.assertIsNotNone(load_rules(version).melee_ranged_received())
                self.assertTrue(record['sources']['melee_rule'])
                del record['sources']['melee_ranged_received']
                self.assertRaises(RecordError, check_record, record)

    def test_a_place_without_a_melee_rule_is_refused(self):
        record = read_record(record_path('dofus3'))
        record['melee_rule'] = 'unknown'
        self.assertRaises(RecordError, check_record, record)

    def test_touch_and_retro_leave_the_stats_unmarked_and_grant_none_of_the_four(self):
        for version in NOT_COUNTING:
            stats = _stats(version, HIT_STATS)
            with self.subTest(version=version):
                for reach in (MELEE, MIXED, RANGED):
                    self.assertIs(stats, at_reach(stats, reach, version))
                self.assertTrue(set(REACH_STATS) <= stats_with_no_source(version))

    def test_a_hit_of_touch_and_retro_is_the_same_at_every_reach(self):
        for version in ('touch', 'retro'):
            target = Target(version=version, **TARGET)
            stats = _stats(version, HIT_STATS)
            values = {row_value([_fire_hit()], at_reach(stats, reach, version), False, True,
                                final_multiplier(stats), target) for reach in (MELEE, MIXED, RANGED)}
            with self.subTest(version=version):
                # 200 raw, 220 with the spell %, 242 with the final damage
                # Touch: 220 less 20 fixed and 25 %: 150, then 165; Retro: 242 less 25 %
                self.assertEqual({165.0 if version == 'touch' else 181.5},
                                 {round(value, 6) for value in values})


class LaterHitsTests(_InVersions):

    def test_what_lands_after_the_cast_is_the_same_at_every_reach(self):
        seen = 0
        target = Target(version='dofus3', **TARGET)
        plain = _stats('dofus3', ATTACK)
        marked = dict(plain, **{HIT_REACH: MELEE})
        for char_class in ('Cra', 'Sadida', 'Sram', 'Feca', 'Roublard', 'Rogue', 'Huppermage'):
            for castable in castable_spells(char_class, 200, 'dofus3'):
                if not castable.late_by_effect:
                    continue
                order = [(castable.name, 0.0)]
                for on in (None, target):
                    later = [delayed_by_cast(stats, [castable], order, game_version='dofus3', target=on)
                             for stats in (plain, marked)]
                    with self.subTest(spell=castable.name, on=on is not None):
                        self.assertEqual(*later)
                        now = [one_cast_damage(stats, castable, game_version='dofus3', caster_level=200,
                                               target=on) for stats in (plain, marked)]
                        self.assertAlmostEqual(now[0][1], now[1][1])
                        if on is None:
                            self.assertAlmostEqual(now[0][0] * 1.2, now[1][0])
                        seen += bool(later[0][0])
        self.assertGreater(seen, 10)

    def test_what_waits_for_a_push_is_the_same_at_every_reach(self):
        seen = 0
        plain = _stats('dofus3', dict(ATTACK, pshdam=80))
        marked = dict(plain, **{HIT_REACH: RANGED})
        for char_class in ('Cra', 'Iop', 'Sram', 'Enutrof', 'Eniripsa'):
            for castable in castable_spells(char_class, 200, 'dofus3'):
                found = [conditional_extras(stats, [castable], [(castable.name, 0.0)], game_version='dofus3',
                                            caster_level=200) for stats in (plain, marked)]
                self.assertEqual(*found)
                seen += bool(found[0])
        self.assertGreater(seen, 3)


class ThePanelTests(_InVersions):

    def setUp(self):
        super().setUp()
        stack = ExitStack()
        for patch in turn_patches():
            stack.enter_context(patch)
        self.addCleanup(stack.close)

    def _builds(self, version, attack=ATTACK, defense=DEFENSE):
        set_current_game_version(version)
        return (fake_build(version, 1, 'A', 'Iop', attack), fake_build(version, 2, 'B', 'Cra', defense))

    def _combo(self, version, reach, builds, on_build=False, **extras):
        (char, solution), other = builds
        if on_build:
            extras['target'] = build_target(*other, version)
        with mock.patch.object(spells_view, 'turn_reach', return_value=reach):
            return spells_view._best_combo(char, solution, version, note_without_buffs=False, **extras)

    def test_a_melee_turn_gains_its_percent_and_a_mixed_one_nothing(self):
        bare = {key: value for key, value in ATTACK.items() if key not in REACH_STATS}
        for version in COUNTING:
            builds, without = self._builds(version), self._builds(version, bare)
            for reach, factor in ((MIXED, 1.0), (MELEE, 1.2), (RANGED, 1.3)):
                with self.subTest(version=version, reach=reach):
                    raised = self._combo(version, reach, builds)['total']
                    plain = self._combo(version, reach, without)['total']
                    self.assertGreater(plain, 0)
                    self.assertAlmostEqual(plain * factor, raised, delta=1)

    def test_a_mixed_turn_is_the_one_the_search_prices_field_for_field(self):
        for version in COUNTING + ('touch', 'retro'):
            builds = self._builds(version)
            for on_build in (False, True):
                with self.subTest(version=version, on_build=on_build):
                    self.assertEqual(self._combo(version, MIXED, builds, on_build, count_reach=False),
                                     self._combo(version, MIXED, builds, on_build))

    def test_the_targets_resistance_to_the_reach_lowers_the_turn_and_leaves_the_uncounted_list(self):
        soft = dict(DEFENSE, respermee=0, resperran=0)
        for version in COUNTING:
            tough, weak = self._builds(version), self._builds(version, defense=soft)
            for reach, factor in ((MELEE, 0.85), (RANGED, 0.75)):
                with self.subTest(version=version, reach=reach):
                    combo = self._combo(version, reach, tough, True, per_spell=True, count_turns=True)
                    open_to_it = self._combo(version, reach, weak, True, per_spell=True, count_turns=True)
                    self.assertAlmostEqual(open_to_it['total'] * factor, combo['total'], delta=15)
                    self.assertGreaterEqual(combo['turns_to_take'], open_to_it['turns_to_take'])
                    self.assertEqual(open_to_it['raw_total'], combo['raw_total'])
                    self.assertTrue(any(combo['per_spell'][name]['on_target'] < value['on_target']
                                        for name, value in open_to_it['per_spell'].items()))
                    uncounted = ' '.join(combo['not_counted'])
                    self.assertNotIn('% Melee Resist', uncounted)
                    self.assertNotIn('% Ranged Resist', uncounted)
                    self.assertNotIn('% Weapon Resist', uncounted)
            mixed = self._combo(version, MIXED, tough, True)
            self.assertIn('% Melee Resist 15, % Ranged Resist 25', ' '.join(mixed['not_counted']))

    def test_a_better_percent_takes_the_targets_hp_in_fewer_turns(self):
        builds = self._builds('dofus3', dict(ATTACK, permedam=400))
        self.assertLess(self._combo('dofus3', MELEE, builds, True, count_turns=True)['turns_to_take'],
                        self._combo('dofus3', MELEE, builds, True, count_turns=True,
                                    count_reach=False)['turns_to_take'])

    def test_the_turn_a_build_target_plays_back_counts_the_reach_of_that_build(self):
        for version in COUNTING:
            (char, solution), other = self._builds(version)
            target = build_target(char, solution, version)
            totals = {}
            for theirs in (MIXED, MELEE):
                # The attacker of this turn is A; B is the page's own build and stays Mixed
                with mock.patch.object(spells_view, 'turn_reach',
                                       side_effect=lambda who: theirs if who is char else MIXED):
                    totals[theirs] = duels.their_turn(*other, target, version)['total']
                    self.assertEqual(
                        totals[theirs],
                        self._combo(version, theirs, ((char, solution), other), True)['total'])
            with self.subTest(version=version):
                self.assertGreater(min(totals.values()), 0)

    def test_the_note_names_what_the_turn_counts_and_stays_the_old_one_when_mixed(self):
        builds = self._builds('dofus3')
        self.assertIn('are not counted here', self._combo('dofus3', MIXED, builds)['melee_note'])
        self.assertEqual('Counted only on hits that land with their cast: % Melee Damage.',
                         self._combo('dofus3', MELEE, builds)['melee_note'])
        self.assertEqual('Counted only on hits that land with their cast: % Ranged Damage, % Ranged Resist.',
                         self._combo('dofus3', RANGED, builds, True)['melee_note'])
        only_ranged = self._builds('dofus3', dict(ATTACK, permedam=0))
        self.assertEqual('', self._combo('dofus3', MELEE, only_ranged)['melee_note'])

    def test_every_reading_the_search_makes_leaves_the_percent_out(self):
        (char, solution), _other = self._builds('dofus3')
        solution.items = {}
        seen = []

        def read(*_args, **kwargs):
            seen.append(kwargs.get('count_reach', True))
            return None
        with mock.patch.object(spells_view, '_best_combo', read), \
                mock.patch.object(fight_value, '_taken', return_value=0):
            presets._panel_turn(char, solution)
            spell_modifier_values.true_gain(char, solution, 'dofus3', set())
            fight_value.read_fight(char, solution, mock.Mock(target=None))
        self.assertEqual([False] * 4, seen)

    def test_the_spell_table_raises_only_what_the_reach_keeps(self):
        (char, solution), _other = self._builds('dofus3')

        def percents(reach):
            with mock.patch.object(spells_view, 'turn_reach', return_value=reach), \
                    mock.patch.object(spells_view, 'turn_distance', return_value=MIN_DISTANCE):
                return spells_view._reach_percents(char, solution, 'dofus3', {})
        self.assertEqual({}, percents(MIXED))
        melee = percents(MELEE)
        for rank in range(3):
            reaches = {castable.name: castable.reach for castable in castable_spells(
                'Iop', 200, 'dofus3', levels=dict.fromkeys(melee, rank))}
            for name, per_rank in melee.items():
                if reaches.get(name) is not None and reaches[name] > 1 and rank < len(per_rank):
                    self.assertEqual(0, per_rank[rank], name)
        self.assertEqual({0, 20}, {value for per_rank in melee.values() for value in per_rank})
        self.assertEqual({0, 30}, {value for per_rank in percents(RANGED).values() for value in per_rank})


_DRIVER = r"""
global.$ = {
  each: function (items, callback) {
    Object.keys(items).forEach(function (key) {
      callback.call(items[key], Array.isArray(items) ? Number(key) : key, items[key]);
    });
  },
  extend: Object.assign
};
var NON_DAMAGE_ELEMENTS = {};
var HEAL_ROUNDING = 'none';
function getTotalStats() { return stats; }
console.log(JSON.stringify(calculateFinalDamage(spell, hits, false, 1).map(function (hit) {
  return hit.max_dam;
})));
"""


class TheSpellTableTests(_InVersions):

    def test_the_page_raises_a_hit_as_the_server_does_and_never_a_later_one_or_a_heal(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        with open(TEMPLATE, encoding='utf-8') as handle:
            text = handle.read()
        found = [re.search(r'\n    function %s\(.*?\n    }\r?\n' % name, text, re.S).group(0)
                 for name in ('getBestElementKey', 'resolveBestElement', 'healAfterFinalHeals',
                              'calculateFinalDamageValue', 'calculateFinalDamage', 'whatRowWaitsFor')]
        stats = _stats('dofus3', HIT_STATS)
        hits = [{'min_dam': 100, 'max_dam': 100, 'element': 'fire', 'heals': heals, 'steals': False}
                for heals in (False, False, True)]
        spell = {'type': 'spell', 'reach_percent': [0, 20], 'delayed': {'1': 'later'}}
        source = 'var stats = %s, hits = %s, spell = %s;\n' % tuple(map(json.dumps, (stats, hits, spell)))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'card.js')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(source + ''.join(found) + _DRIVER)
            shown = json.loads(subprocess.run([node, path], capture_output=True, text=True, check=True,
                                              timeout=60).stdout)
        own = at_reach(stats, MELEE, 'dofus3')
        self.assertEqual([round(row_value([_fire_hit()], own, False, True, final_multiplier(own))),
                          round(row_value([_fire_hit()], stats, False, True, final_multiplier(stats))),
                          200], shown)


class ThePagesTests(_AvecDesBuilds):

    def _reach(self, char, reach):
        set_setup_choices(char, {OPTION: reach})
        char.save()

    def test_the_spells_page_says_in_each_language_which_percent_it_counts(self):
        char, _names = self._build_concerne()
        stats = self._stats(char)
        reach = next(reach for reach in (RANGED, MELEE) if stats.get(DEALT_AT[reach]))
        self.assertNotIn('"reach_percent"', self._page(char, 'en'))
        self._reach(char, reach)
        said = set()
        for language in LANGUES:
            page = self._page(char, language)
            with self.subTest(language=language), override(language):
                label = gettext('% Melee Damage' if reach == MELEE else '% Ranged Damage')
                expected = gettext('Counted only on hits that land with their cast: %(stats)s.') % {
                    'stats': label}
                self.assertEqual(expected, html.unescape(_texte(NOTE.search(page).group(1))))
                said.add(expected)
                self.assertIn('"reach_percent"', page)
        self.assertEqual(len(LANGUES), len(said))

    def _page(self, char, language):
        return self.client.get('/spells/%d/' % char.id, HTTP_ACCEPT_LANGUAGE=language,
                               follow=True).content.decode('utf-8')

    def test_the_comparison_names_the_set_each_different_note_is_about(self):
        builds = [mock.Mock(id=index, solution=mock.Mock(item_list=[])) for index in (1, 2)]
        notes = {}
        for build, name in zip(builds, ('First', 'Second')):
            build.name = name

        def combo(char, *_args, **_kwargs):
            return {'total': 1, 'melee_note': notes[char]}

        def note(*said):
            notes.update(zip((build.char for build in builds), said))
            with mock.patch.object(compare_sets_view, '_best_combo', combo):
                return compare_sets_view._best_turn_rows(builds, 'dofus3')[2]
        self.assertEqual('same', note('same', 'same'))
        self.assertEqual('one', note('', 'one'))
        self.assertEqual('First: one Second: two', note('one', 'two'))
