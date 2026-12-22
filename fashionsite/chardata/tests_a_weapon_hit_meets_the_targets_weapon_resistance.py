# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The % Weapon Resistance of a build target lowers the hits of a weapon and no other, where its version sources it."""
from django.test import SimpleTestCase

from chardata.spell_combo import row_value
from chardata.targets import ELEMENTS, Target
from chardata.turn_reach import HIT_REACH, MELEE
from fashionistapulp.combat.rules import RecordError, check_record, load_rules, read_record, record_path
from fashionistapulp.dofus_constants import BaseDamage
from fashionistapulp.structure import get_structure, set_current_game_version

COUNTING = ('dofus3', 'beta', 'dofus2')
# 97 > 145 final > 116 resisted; Dofus 2: 97 > 77 resisted > 115 final
ON_WEAPON = {'dofus3': 116, 'beta': 116, 'dofus2': 115}


def _hit(version, is_spell, received=(0, 0, 20), **stats):
    set_current_game_version(version)
    own = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    own.update(stats)
    target = Target(version=version, is_player=True, percent=(0,) * len(ELEMENTS), received=received)
    row = BaseDamage(min_dam=97, max_dam=97, element='fire')
    return row_value([row], own, False, is_spell, 1 + own.get('final', 0) / 100.0, target)


class AWeaponHitMeetsTheWeaponResistanceTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_a_weapon_hit_loses_the_percent_at_the_place_the_record_gives(self):
        for version in COUNTING:
            with self.subTest(version=version):
                self.assertEqual(77, _hit(version, False))
                self.assertEqual(ON_WEAPON[version], _hit(version, False, final=50))

    def test_a_spell_hit_keeps_its_value(self):
        for version in COUNTING:
            with self.subTest(version=version):
                self.assertEqual(97, _hit(version, True))

    def test_the_resistance_to_the_reach_follows_the_one_to_the_weapon(self):
        # 97 > 77 weapon > 69 melee
        self.assertEqual(69, _hit('dofus3', False, received=(10, 0, 20), **{HIT_REACH: MELEE}))

    def test_a_negative_resistance_raises_the_hit(self):
        self.assertEqual(106, _hit('dofus3', False, received=(0, 0, -10)))

    def test_touch_and_retro_leave_the_hit_alone(self):
        for version in ('touch', 'retro'):
            with self.subTest(version=version):
                self.assertIsNone(load_rules(version).weapon_received())
                self.assertEqual(97, _hit(version, False))


class WhereTheRuleIsSourcedTests(SimpleTestCase):

    def test_a_version_that_counts_it_sources_its_place(self):
        for version in COUNTING:
            record = read_record(record_path(version))
            with self.subTest(version=version):
                self.assertIsNotNone(load_rules(version).weapon_received())
                del record['sources']['weapon_received']
                self.assertRaises(RecordError, check_record, record)

    def test_an_unknown_place_is_refused(self):
        record = read_record(record_path('dofus3'))
        record['weapon_received'] = 'last'
        self.assertRaises(RecordError, check_record, record)
