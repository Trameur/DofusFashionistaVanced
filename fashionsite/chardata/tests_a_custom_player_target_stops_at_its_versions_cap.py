# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A typed player target meets min(cap, its % resistance) in every version, a typed monster target does not, and no PvP line is added."""
from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells
from chardata.spells_view import _target_fields
from chardata.targets import ELEMENTS, TARGET_VERSIONS, read_target
from fashionistapulp.combat.mitigation import mitigated
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import percent_resist_cap
from fashionistapulp.structure import get_structure, set_current_game_version

VALUES = (95, 60, -15, 0, 34)
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'hp': 3900}


def _token(values, who):
    return 'c%s_0.0.0.0.0_0_0_0_%s' % ('.'.join(str(value) for value in values), who)


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


class ACustomPlayerTargetCapTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_a_player_reads_the_lower_of_the_cap_and_its_value_and_a_monster_its_value(self):
        for version in TARGET_VERSIONS:
            cap = percent_resist_cap(version)
            player = read_target(version, _token(VALUES, 'p'))[0]
            monster = read_target(version, _token(VALUES, 'm'))[0]
            with self.subTest(version=version):
                self.assertLess(cap, VALUES[0])
                self.assertEqual([min(cap, value) for value in VALUES],
                                 [player.percent_of(element) for element in ELEMENTS])
                self.assertEqual(list(VALUES), [monster.percent_of(element)
                                                for element in ELEMENTS])
                self.assertEqual([], player.immune_elements())
                self.assertEqual([], monster.immune_elements())

    def test_no_pvp_line_is_added_to_a_typed_player(self):
        for version in TARGET_VERSIONS:
            player = read_target(version, _token(VALUES, 'p'))[0]
            with self.subTest(version=version):
                self.assertIsNone(player.pvp_percent)
                self.assertIsNone(player.pvp_flat)
                self.assertEqual(
                    [min(percent_resist_cap(version), value) for value in VALUES],
                    [player.percent_of(element) for element in ELEMENTS])
                self.assertEqual([0] * len(ELEMENTS), [player.flat_of(element)
                                                       for element in ELEMENTS])

    def test_a_hit_above_the_cap_lands_as_on_the_cap_and_a_monster_takes_the_difference(self):
        for version in TARGET_VERSIONS:
            rules = load_rules(version)
            cap = percent_resist_cap(version)
            over = read_target(version, _token((cap + 30,) + VALUES[1:], 'p'))[0]
            at = read_target(version, _token((cap,) + VALUES[1:], 'p'))[0]
            monster = read_target(version, _token((cap + 30,) + VALUES[1:], 'm'))[0]
            with self.subTest(version=version):
                self.assertEqual(mitigated(300.0, at.percent_of(ELEMENTS[0]), rules),
                                 mitigated(300.0, over.percent_of(ELEMENTS[0]), rules))
                self.assertLess(mitigated(300.0, monster.percent_of(ELEMENTS[0]), rules),
                                mitigated(300.0, over.percent_of(ELEMENTS[0]), rules))

    def test_the_best_turn_on_a_player_equals_the_turn_on_the_cap(self):
        for version in TARGET_VERSIONS:
            set_current_game_version(version)
            cap = percent_resist_cap(version)
            spells = castable_spells('Cra', 200, version)
            totals = []
            for percent in ((cap + 40,) * 5, (cap,) * 5):
                target = read_target(version, _token(percent, 'p'))[0]
                totals.append(best_turn(_stats(version), spells, 11, game_version=version,
                                        caster_level=200, target=target))
            with self.subTest(version=version):
                self.assertGreater(totals[0][0], 0)
                self.assertEqual(totals[0], totals[1])

    def test_the_payload_shows_the_typed_value_and_the_counted_one_for_a_player_only(self):
        for version in TARGET_VERSIONS:
            cap = percent_resist_cap(version)
            player = _target_fields(read_target(version, _token(VALUES, 'p'))[0], 500, 800)
            monster = _target_fields(read_target(version, _token(VALUES, 'm'))[0], 500, 800)
            with self.subTest(version=version):
                self.assertEqual(list(VALUES), [line['percent']
                                                for line in player['target']['resistances']])
                self.assertEqual([min(cap, value) for value in VALUES],
                                 [line['counted'] for line in player['target']['resistances']])
                self.assertTrue(player['target']['player'])
                self.assertFalse(monster['target']['player'])
                self.assertFalse(any('counted' in line
                                     for line in monster['target']['resistances']))
