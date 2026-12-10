# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus 3 and its beta a target's critical resistance joins its fixed resistance on a critical row only, before the percent; pushback resistance stays listed as not counted."""
import math

from django.test import SimpleTestCase

from chardata.spell_combo import row_values
from chardata.spells_view import _target_fields
from chardata.targets import EARTH, custom_target
from fashionistapulp.dofus_constants import BaseDamage
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
CRITICAL = 15
FIXED = 10
PUSHBACK = 9
PERCENT = 30


def _stats(version):
    return {stat.key: 0 for stat in get_structure(version).get_stats_list()}


def _token(percent, fixed, critical, pushback):
    return 'c%s_%s_%d_%d_0_m' % ('.'.join([str(percent)] * 5), '.'.join([str(fixed)] * 5),
                                 critical, pushback)


class TheCriticalResistanceTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _landed(self, version, token, critical):
        set_current_game_version(version)
        row = BaseDamage(min_dam=100, max_dam=100, element=EARTH)
        return row_values([row], _stats(version), critical, True, 1.0,
                          custom_target(version, token))[1]

    def test_a_plain_row_ignores_the_critical_resistance(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(100, self._landed(version, _token(0, 0, CRITICAL, 0), False))
                self.assertEqual(100 - FIXED,
                                 self._landed(version, _token(0, FIXED, CRITICAL, 0), False))

    def test_a_critical_row_loses_the_critical_resistance_with_the_fixed_one(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(100 - CRITICAL,
                                 self._landed(version, _token(0, 0, CRITICAL, 0), True))
                self.assertEqual(100 - FIXED - CRITICAL,
                                 self._landed(version, _token(0, FIXED, CRITICAL, 0), True))

    def test_the_critical_resistance_comes_off_before_the_percent(self):
        for version in VERSIONS:
            landed = self._landed(version, _token(PERCENT, FIXED, CRITICAL, 0), True)
            with self.subTest(version=version):
                self.assertEqual(math.floor((100 - FIXED - CRITICAL) * (100 - PERCENT) / 100),
                                 landed)
                self.assertNotEqual(math.floor(100 * (100 - PERCENT) / 100) - FIXED - CRITICAL,
                                    landed)

    def test_fixed_and_critical_are_counted_and_pushback_is_listed_as_not_counted(self):
        for version in VERSIONS:
            set_current_game_version(version)
            target = custom_target(version, _token(PERCENT, FIXED, CRITICAL, PUSHBACK))
            notes = ' '.join(_target_fields(target, 1, 1)['not_counted'])
            with self.subTest(version=version):
                self.assertNotIn('Earth Resist %d' % FIXED, notes)
                self.assertNotIn('Critical Resist', notes)
                self.assertIn('Pushback Resist %d' % PUSHBACK, notes)
