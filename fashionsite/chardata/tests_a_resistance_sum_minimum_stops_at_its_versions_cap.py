# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A minimum on the sum of the % resistances counts each one up to the cap of the version, as the solver does."""

from django.test import SimpleTestCase

from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY, percent_resist_cap
from fashionistapulp.modelresult import ModelResult
from fashionistapulp.structure import get_structure, set_current_game_version

SUM = 'Sum of all % Resists'


class AResistanceSumMinimumStopsAtItsVersionsCapTests(SimpleTestCase):

    def missed(self, version, given, asked):
        """Whether the set page says a set with given % in every element misses a minimum of asked."""
        set_current_game_version(version)
        self.addCleanup(set_current_game_version, 'dofus3')
        stat = next(one for one in get_structure(version).get_adv_mins() if one['name'] == SUM)
        result = ModelResult.__new__(ModelResult)
        result.stats_total = {STAT_NAME_TO_KEY[name]: given for name in stat['stats']}
        return bool(result._get_min_violations({'adv_mins': {stat['key']: asked}}))

    def test_what_goes_over_the_cap_does_not_reach_the_minimum(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                cap = percent_resist_cap(version)
                self.assertFalse(self.missed(version, cap + 3, 5 * cap))
                self.assertTrue(self.missed(version, cap + 3, 5 * cap + 1))
