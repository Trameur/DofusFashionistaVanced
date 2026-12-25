# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster's normal hit stands in for a critical one its spell does not list, never for one that misses the player."""

from django.test import SimpleTestCase

from chardata import attackers
from chardata.monster_damage import CRITICAL_ONLY, NORMAL_ONLY
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import (STATS, WITH_CHARACTERISTICS,
                                                                            fire_hit, row, spell, target)
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.combat.target_masks import CONDITION, NEVER

CARTER_THE_PILLAGER, MISTY_BREATH = 5084, 9033


class ACriticalThatMissesThePlayerTests(SimpleTestCase):

    def _worth(self, rows, crit):
        return attackers.one_cast(spell(rows, crit=crit), STATS, target(), load_rules('dofus3')).now

    def test_it_is_worth_nothing_at_its_odds(self):
        for misses in (NEVER, CONDITION):
            with self.subTest(misses=misses):
                self.assertAlmostEqual(0.5 * fire_hit(100), self._worth(
                    [row(100), row(150, critical=CRITICAL_ONLY, misses=misses)], 0.5))

    def test_a_spell_that_lists_none_lands_its_normal_hit(self):
        self.assertAlmostEqual(0.5 * fire_hit(100) + 0.5 * fire_hit(100, True), self._worth([row(100)], 0.5))

    def test_misty_breath_waits_for_a_state_on_a_critical(self):
        for version in WITH_CHARACTERISTICS:
            spells, _held, stats = attackers.read_attacker(version, CARTER_THE_PILLAGER, 1)
            breath = next(each for each in spells if each.id == MISTY_BREATH)
            normal = [each for each in breath.rows if each.critical == NORMAL_ONLY]
            build, rules = target().replace(version=version), load_rules(version)
            with self.subTest(version=version):
                self.assertGreater(breath.crit, 0)
                self.assertTrue(normal)
                self.assertAlmostEqual(
                    (1 - breath.crit) * sum(attackers.mean_hit(stats, each, False, build, rules)
                                            for each in normal),
                    attackers.one_cast(breath, stats, build, rules).now)
