# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Client rows of 1.93: spells 8453 and 9755, that Perfidie and Piège Mortel set off, hit harder a target in state 891."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version

VERSIONS = ('touch', 'touchbeta')
PERFIDY, LETHAL_TRAP, SNEAKY_TRAP, REPELLING_TRAP = 8745, 80, 65, 73


def _spell(version, spell_id):
    return next(spell for spell in get_damage_spells_for_version(version)['Sram'] if spell.spell_id == spell_id)


def _last_rank(ranges):
    return [(row[-1].min_dam, row[-1].max_dam) for row in ranges]


class ATouchTrapShowsItsStrongerHitOnATargetUnderContractTests(SimpleTestCase):

    def test_perfidy_shows_the_plain_hit_then_the_one_under_contract(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                spell = _spell(version, PERFIDY)
                self.assertEqual([(41, 45), (44, 48)], _last_rank(spell.effects.non_crit_ranges))
                self.assertEqual({1: 'target_in_a_state'}, spell.conditional)

    def test_each_trap_shows_its_stronger_hit_in_a_group_of_its_own(self):
        for spell_id, plain, stronger in ((LETHAL_TRAP, (31, 35), (34, 38)), (SNEAKY_TRAP, (21, 23), (23, 25)),
                                          (REPELLING_TRAP, (19, 21), (21, 23))):
            for version in VERSIONS:
                with self.subTest(version=version, spell=spell_id):
                    spell = _spell(version, spell_id)
                    self.assertEqual([plain, stronger], _last_rank(spell.effects.non_crit_ranges))
                    self.assertEqual([('Trap damage', [0]), ('Trap damage', [1])], spell.aggregates)
                    self.assertEqual({0: 'trap', 1: 'target_in_a_state'}, spell.conditional)

    def test_the_share_the_turn_sees_prices_the_stronger_hit_over_the_plain_one(self):
        """One explosion lands, so a trap waits for its stronger hit alone, not for the sum of the two."""
        from unittest import mock
        from chardata import weight_tuning
        for version in VERSIONS:
            with self.subTest(version=version):
                once = weight_tuning.visible_damage_share('Sram', 200, version)
                with mock.patch.object(weight_tuning, 'SET_OFF_LATER', frozenset()):
                    twice = weight_tuning.visible_damage_share('Sram', 200, version)
                self.assertGreater(once, twice + 0.02)
