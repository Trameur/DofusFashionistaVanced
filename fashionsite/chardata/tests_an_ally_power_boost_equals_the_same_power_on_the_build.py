# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An ally boost is stat points added after the ticked buffs: the payload equals the one of a build holding those points, with or without a target."""
import json
from unittest import mock

from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase

from chardata import spells_view
from chardata.spell_combo import (boostable_stats, castable_spells,
                                  get_damage_spells_for_version)
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
TOKEN = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'mp': 5, 'hp': 3900, 'final': 5}


def _stats(version, **changes):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in dict(STATS, **changes).items():
        if key in stats:
            stats[key] = value
    return stats


def _class(version):
    return sorted(name for name in get_damage_spells_for_version(version) if name != 'default')[0]


class AnAllyBoostTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _payload(self, version, stats, ticked=None, **posted):
        char_class = _class(version)
        spells = castable_spells(char_class, 200, version)
        char = mock.Mock(char_class=char_class, level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = stats
        request = RequestFactory().post('/best_combo/', posted)
        request.game_version = version
        with mock.patch.object(spells_view, 'get_solution', return_value=solution), \
                mock.patch('chardata.spell_combo.castable_spells', return_value=spells), \
                mock.patch('chardata.spell_combo.buffs_in_force', return_value=ticked or {}), \
                mock.patch('chardata.spell_combo.stacks_in_force', return_value={}), \
                mock.patch('chardata.temporix_mode.solution_uses_temporix', return_value=False), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None):
            response = spells_view._best_combo_response(request, char)
        return json.dumps(json.loads(response.content)['best_combo'], sort_keys=True)

    def test_a_power_boost_equals_the_same_power_on_the_build(self):
        for version in VERSIONS:
            set_current_game_version(version)
            boosted = self._payload(version, _stats(version), boosts=json.dumps({'pow': 40}))
            built = self._payload(version, _stats(version, pow=130))
            plain = self._payload(version, _stats(version))
            with self.subTest(version=version):
                self.assertEqual(built, boosted)
                self.assertNotEqual(plain, boosted)

    def test_it_also_holds_on_a_target(self):
        for version in VERSIONS:
            set_current_game_version(version)
            boosted = self._payload(version, _stats(version), target=TOKEN, per_spell='1',
                                    boosts=json.dumps({'pow': 40}))
            built = self._payload(version, _stats(version, pow=130), target=TOKEN,
                                  per_spell='1')
            with self.subTest(version=version):
                self.assertEqual(built, boosted)
                self.assertIn('per_spell', json.loads(boosted))

    def test_it_adds_to_the_ticked_buffs(self):
        for version in VERSIONS:
            set_current_game_version(version)
            boosted = self._payload(version, _stats(version), ticked={'pow': 10},
                                    boosts=json.dumps({'pow': 40}))
            built = self._payload(version, _stats(version, pow=140))
            with self.subTest(version=version):
                self.assertEqual(built, boosted)

    def test_each_offered_stat_equals_the_same_points_on_the_build(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for stat in boostable_stats(version):
                if stat == 'powweap':
                    continue
                base = _stats(version)
                if stat not in base:
                    continue
                boosted = self._payload(version, base, boosts=json.dumps({stat: 25}))
                built = self._payload(version, _stats(version, **{stat: base[stat] + 25}))
                with self.subTest(version=version, stat=stat):
                    self.assertEqual(built, boosted)

    def test_a_negative_boost_lowers_it_and_a_stat_the_damage_does_not_read_changes_nothing(self):
        version = 'dofus3'
        set_current_game_version(version)
        plain = self._payload(version, _stats(version))
        lowered = self._payload(version, _stats(version), boosts=json.dumps({'pow': -40}))
        self.assertEqual(self._payload(version, _stats(version, pow=50)), lowered)
        self.assertNotEqual(plain, lowered)
        self.assertEqual(plain, self._payload(version, _stats(version),
                                              boosts=json.dumps({'wis': 400, 'vit': 400})))
