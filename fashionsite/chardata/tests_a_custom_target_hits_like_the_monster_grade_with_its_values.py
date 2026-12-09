# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A typed target holding the values of a real monster grade takes the same turn, total and payload resistances as that grade."""
from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spells_view
from chardata.spell_combo import best_turn, castable_spells
from chardata.targets import _monster_index, monster_target, read_target
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'hp': 3900}


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


def _fits(value, bound):
    return value is not None and -bound <= value <= bound


def _grade(version):
    """The first real grade with all its percents, an HP, and some resistance of each kind its version gives."""
    found = []
    for monster_id, _names, grades in _monster_index(version)[0]:
        if found and max(entry[0] for entry in found) == 3 or len(found) > 40:
            break
        for grade, _level, _hp in grades:
            target = monster_target(version, monster_id, grade)
            flat = target.flat or (0,) * len(target.percent)
            values = (target.crit_flat or 0, target.push_flat or 0)
            if (all(_fits(value, 999) for value in target.percent)
                    and all(_fits(value, 9999) for value in flat + values)
                    and target.hp and 0 < target.hp <= 99999999
                    and any(target.percent) and any(value != target.percent[0]
                                                     for value in target.percent)):
                found.append((any(flat) + bool(values[0]) + bool(values[1]), target))
    return max(found, key=lambda entry: entry[0])[1]


def _uncounted(fields):
    lead = str(spells_view._NOT_COUNTED_NOTE).split('%')[0]
    return [line for line in fields['not_counted'] if line.startswith(lead)]


def _token(target):
    flat = target.flat or (0,) * len(target.percent)
    return 'c%s_%s_%d_%d_%d_m' % (
        '.'.join(str(value) for value in target.percent), '.'.join(str(value) for value in flat),
        target.crit_flat or 0, target.push_flat or 0, target.hp)


class ACustomTargetHitsLikeAGradeTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_the_same_values_give_the_same_best_turn_total_and_order(self):
        for version in VERSIONS:
            set_current_game_version(version)
            grade = _grade(version)
            custom, refused = read_target(version, _token(grade))
            spells = castable_spells('Cra', 200, version)
            on_grade = best_turn(_stats(version), spells, 11, game_version=version,
                                 caster_level=200, target=grade)
            caches['best_turn'].clear()
            on_custom = best_turn(_stats(version), spells, 11, game_version=version,
                                  caster_level=200, target=custom)
            raw = best_turn(_stats(version), spells, 11, game_version=version,
                            caster_level=200)
            with self.subTest(version=version, grade=grade.ref):
                self.assertEqual('', refused)
                self.assertGreater(on_grade[0], 0)
                self.assertNotEqual(raw[0], on_grade[0])
                self.assertEqual(on_grade, on_custom)

    def test_the_payload_resistances_and_the_uncounted_values_are_the_grades(self):
        for version in VERSIONS:
            set_current_game_version(version)
            grade = _grade(version)
            custom = read_target(version, _token(grade))[0]
            from_grade = spells_view._target_fields(grade, 500, 800)
            from_custom = spells_view._target_fields(custom, 500, 800)
            with self.subTest(version=version):
                self.assertEqual(
                    [(line['element'], line['percent'], line['immune'])
                     for line in from_grade['target']['resistances']],
                    [(line['element'], line['percent'], line['immune'])
                     for line in from_custom['target']['resistances']])
                if grade.flat is not None:
                    self.assertEqual([line['flat'] for line in from_grade['target']['resistances']],
                                     [line['flat'] for line in from_custom['target']['resistances']])
                self.assertEqual(
                    [from_grade['target'][key] or 0 for key in (
                        'hp', 'critical_resistance', 'pushback_resistance', 'hp_share')],
                    [from_custom['target'][key] or 0 for key in (
                        'hp', 'critical_resistance', 'pushback_resistance', 'hp_share')])
                self.assertEqual(from_grade['stages'], from_custom['stages'])
                self.assertEqual(_uncounted(from_grade), _uncounted(from_custom))
                self.assertEqual('custom', from_custom['target']['kind'])
                self.assertEqual(_token(grade), from_custom['target']['token'])
                self.assertNotIn('monster_id', from_custom['target'])

    def test_a_value_its_version_does_not_count_goes_to_the_not_counted_list(self):
        for version in VERSIONS:
            set_current_game_version(version)
            target = read_target(version, 'c0.0.0.0.0_11.0.0.0.0_17_23_0_m')[0]
            sentence = ' '.join(spells_view._target_fields(target, 1, 2)['not_counted'])
            counts_fixed = load_rules(version).enabled('F')
            with self.subTest(version=version):
                self.assertIn('23', sentence)
                self.assertEqual(not counts_fixed, '11' in sentence)
                self.assertEqual(not counts_fixed, '17' in sentence)
