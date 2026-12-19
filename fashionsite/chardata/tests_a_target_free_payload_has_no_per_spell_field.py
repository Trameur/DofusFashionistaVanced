# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only a turn cast on a posted target whose client asked with per_spell=1 carries per_spell; every other payload keeps its fields, and a failing per_spell never costs the turn."""
import json
from unittest import mock

from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase

from chardata import spells_view
from chardata.spell_combo import castable_spells, get_damage_spells_for_version
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
TOKEN = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'mp': 5, 'hp': 3900, 'final': 5}


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


def _class(version):
    return sorted(name for name in get_damage_spells_for_version(version) if name != 'default')[0]


class AnAbsentPerSpellTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _post(self, version, **posted):
        char_class = _class(version)
        spells = castable_spells(char_class, 200, version)
        char = mock.Mock(char_class=char_class, level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = _stats(version)
        request = RequestFactory().post('/best_combo/', posted)
        request.game_version = version
        with mock.patch.object(spells_view, 'get_solution', return_value=solution), \
                mock.patch('chardata.spell_combo.castable_spells', return_value=spells), \
                mock.patch('chardata.spell_combo.buffs_in_force', return_value={}), \
                mock.patch('chardata.spell_combo.stacks_in_force', return_value={}), \
                mock.patch('chardata.temporix_mode.solution_uses_temporix', return_value=False), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None):
            response = spells_view._best_combo_response(request, char)
        self.assertEqual(200, response.status_code)
        return json.loads(response.content)['best_combo'], spells

    def test_a_posted_target_adds_the_field_and_no_target_does_not(self):
        for version in VERSIONS:
            set_current_game_version(version)
            raw, spells = self._post(version)
            on_target, _spells = self._post(version, target=TOKEN, per_spell='1')
            polled, _spells = self._post(version, target=TOKEN)
            with self.subTest(version=version):
                self.assertNotIn('per_spell', raw)
                self.assertNotIn('per_spell', polled)
                self.assertEqual(set(polled), set(on_target) - {'per_spell'})
                self.assertEqual(polled['total'], on_target['total'])
                self.assertNotIn('target', raw)
                self.assertIn('per_spell', on_target)
                self.assertTrue(on_target['per_spell'])
                self.assertTrue(set(on_target['per_spell']) <= {spell.name for spell in spells})
                self.assertEqual(set(raw), set(on_target) - {'per_spell', 'target', 'raw_total',
                                                              'stages', 'not_counted', 'turns'})

    def test_a_target_that_does_not_read_leaves_the_raw_payload_without_the_field(self):
        for version in VERSIONS:
            set_current_game_version(version)
            raw, _spells = self._post(version)
            for bad in ('c1000.0.0.0.0_0.0.0.0.0_0_0_0_m', 'm0.0', 'x'):
                refused, _spells = self._post(version, target=bad, per_spell='1')
                with self.subTest(version=version, target=bad):
                    self.assertNotIn('per_spell', refused)
                    self.assertEqual(json.dumps(raw, sort_keys=True),
                                     json.dumps(refused, sort_keys=True))

    def test_the_turn_function_adds_it_only_when_asked_and_with_a_target(self):
        version = 'dofus3'
        set_current_game_version(version)
        from chardata.targets import read_target
        char_class = _class(version)
        spells = castable_spells(char_class, 200, version)
        char = mock.Mock(char_class=char_class, level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = _stats(version)
        target = read_target(version, TOKEN)[0]
        with mock.patch('chardata.spell_combo.castable_spells', return_value=spells), \
                mock.patch('chardata.spell_combo.buffs_in_force', return_value={}), \
                mock.patch('chardata.spell_combo.stacks_in_force', return_value={}), \
                mock.patch('chardata.temporix_mode.solution_uses_temporix', return_value=False), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None):
            def turn(**kwargs):
                return spells_view._best_combo(char, solution, version, note_without_buffs=False,
                                               **kwargs)
            self.assertNotIn('per_spell', turn(target=target))
            self.assertNotIn('per_spell', turn(per_spell=True))
            self.assertNotIn('per_spell', turn(target=None, per_spell=True))
            self.assertIn('per_spell', turn(target=target, per_spell=True))

    def test_a_flag_without_a_target_adds_nothing_and_other_flag_values_add_nothing(self):
        version = 'dofus3'
        set_current_game_version(version)
        raw, _spells = self._post(version)
        self.assertEqual(raw, self._post(version, per_spell='1')[0])
        for flag in ('0', 'true', '', '2', 'yes'):
            with self.subTest(flag=flag):
                self.assertNotIn('per_spell', self._post(version, target=TOKEN,
                                                         per_spell=flag)[0])

    def test_a_failing_per_spell_leaves_the_field_out_and_keeps_the_target_total(self):
        version = 'dofus3'
        set_current_game_version(version)
        asked, _spells = self._post(version, target=TOKEN, per_spell='1')
        with mock.patch.object(spells_view, '_per_spell_damage', side_effect=ValueError('x')),                 self.assertLogs('chardata.spells_view', level='ERROR'):
            broken, _spells = self._post(version, target=TOKEN, per_spell='1')
        self.assertNotIn('per_spell', broken)
        self.assertEqual(set(asked) - {'per_spell'}, set(broken))
        self.assertEqual(asked['total'], broken['total'])
        self.assertEqual(asked['target'], broken['target'])
