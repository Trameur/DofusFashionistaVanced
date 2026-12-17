# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus 3 and the beta % Weapon Damage raises the hits of a weapon and not its heal."""
import collections
from unittest import mock

from django.test import SimpleTestCase

from chardata.item_exchange import _get_weapon_info, _get_weapon_rate
from fashionistapulp.dofus_constants import NEUTRAL, DamageDigest
from fashionistapulp.weapon import Weapon


class _Named(object):
    name = 'Any Weapon'
    is_mageable = False


class _Solution(object):

    def __init__(self, percent):
        self.stats_total = collections.defaultdict(int, {'perweadam': percent, 'heals': 10})

    def switch_item(self, item, slot, overrides=None):
        return _Named()


def _weapon():
    weapon = Weapon()
    weapon.ap = 4
    weapon.crit_chance = 10
    weapon.crit_bonus = 0
    weapon.has_crits = True
    rows = [DamageDigest(40, 60, NEUTRAL, False, False), DamageDigest(10, 20, NEUTRAL, False, True)]
    weapon.non_crit_hits = collections.defaultdict(list, {NEUTRAL: rows})
    weapon.crit_hits = collections.defaultdict(list, {NEUTRAL: rows})
    return weapon


class TheHealOfAWeaponTests(SimpleTestCase):

    def _shown(self, version, percent):
        """The damage less the heal, plain then critical, and the damage and heal per AP."""
        solution = _Solution(percent)
        with mock.patch('chardata.item_exchange.get_structure') as structure, \
                mock.patch('chardata.item_exchange.get_solution', return_value=solution):
            structure.return_value.game_version = version
            structure.return_value.get_weapon_for_item.return_value = _weapon()
            info = _get_weapon_info(_Named(), None)
            rate = _get_weapon_rate(_Named(), None, solution)
        return ([info[key] for key in ('min_noncrit_dam', 'max_noncrit_dam', 'min_crit_dam', 'max_crit_dam')], rate)

    def test_only_the_hits_grow_on_dofus_3_and_the_beta(self):
        for version in ('dofus3', 'beta'):
            with self.subTest(version=version):
                self.assertEqual(([60 - 20, 90 - 30] * 2, (75 + 25) / 4.0), self._shown(version, 50))

    def test_the_other_versions_still_raise_both(self):
        for version in ('dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertEqual(([60 - 30, 90 - 45] * 2, (75 + 37.5) / 4.0), self._shown(version, 50))

    def test_without_the_stat_every_version_shows_the_same(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertEqual(([40 - 20, 60 - 30] * 2, (50 + 25) / 4.0), self._shown(version, 0))
