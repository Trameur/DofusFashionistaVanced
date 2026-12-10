# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus 3 and its beta a hit loses the grade's fixed resistance first, then its percent, floored: Veg Antilleze grade 1 (20 % fire, 20 fixed) takes floor((X - 20) x 0.8)."""
import math

from django.test import SimpleTestCase

from chardata.spell_combo import row_values
from chardata.spells_view import _target_fields
from chardata.targets import FIRE, monster_target
from fashionistapulp.combat.mitigation import mitigated
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import BaseDamage
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
VEG_ANTILLEZE = 3525
GRADE = 1
PERCENT = 20
FIXED = 20


def _stats(version):
    return {stat.key: 0 for stat in get_structure(version).get_stats_list()}


def _fixed_then_percent(value):
    return max(math.floor((value - FIXED) * (100 - PERCENT) / 100), 0)


class TheFixedBeforeThePercentTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _grade(self, version):
        target = monster_target(version, VEG_ANTILLEZE, GRADE, 'en')
        self.assertIsNotNone(target, version)
        return target

    def test_the_grade_holds_twenty_percent_and_twenty_fixed_in_fire(self):
        for version in VERSIONS:
            target = self._grade(version)
            with self.subTest(version=version):
                self.assertEqual(PERCENT, target.percent_of(FIRE))
                self.assertEqual(FIXED, target.flat_of(FIRE))

    def test_a_hit_of_a_hundred_lands_sixty_four_not_sixty(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(64, mitigated(100, PERCENT, load_rules(version), flat=FIXED))
                self.assertNotEqual(math.floor(100 * 0.8) - FIXED,
                                    mitigated(100, PERCENT, load_rules(version), flat=FIXED))

    def test_every_roll_of_a_fire_row_lands_fixed_then_percent(self):
        for version in VERSIONS:
            set_current_game_version(version)
            target = self._grade(version)
            stats = _stats(version)
            for low, high in ((100, 100), (15, 25), (31, 47)):
                row = BaseDamage(min_dam=low, max_dam=high, element=FIRE)
                expected = (sum(_fixed_then_percent(value) for value in range(low, high + 1))
                            / (high - low + 1))
                with self.subTest(version=version, roll=(low, high)):
                    self.assertEqual(expected,
                                     row_values([row], stats, False, True, 1.0, target)[1])

    def test_a_hit_below_the_fixed_resistance_lands_nothing(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(0, mitigated(FIXED - 1, PERCENT, load_rules(version), flat=FIXED))
                self.assertEqual(0, mitigated(FIXED, -50, load_rules(version), flat=FIXED))

    def test_the_payload_counts_the_fixed_stage_before_the_percent_one(self):
        for version in VERSIONS:
            fields = _target_fields(self._grade(version), 1, 1)
            with self.subTest(version=version):
                self.assertEqual(['F', 'P', 'R'],
                                 [stage['stage'] for stage in fields['stages']['counted']])
                self.assertNotIn('Fire Resist %d' % FIXED, ' '.join(fields['not_counted']))
