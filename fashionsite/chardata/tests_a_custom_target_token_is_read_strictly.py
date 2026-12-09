# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A typed target is read only from the exact token and the bounds; anything else is no target, like a bad monster token."""
import json
from unittest import mock

from django.test import RequestFactory, SimpleTestCase

from chardata import spells_view, targets
from chardata.targets import ELEMENTS, TARGET_VERSIONS, read_target

GOOD = 'c10.20.0.0.0_20.20.0.0.0_0_0_0_m'


class ATypedTargetTests(SimpleTestCase):

    def test_a_well_formed_token_reads_in_every_version_with_targets(self):
        for version in TARGET_VERSIONS:
            target, refused = read_target(version, 'c10.-20.0.5.999_20.-30.0.0.9999_-7_13_4500_p')
            with self.subTest(version=version):
                self.assertEqual('', refused)
                self.assertEqual(('custom', version), (target.kind, target.version))
                self.assertEqual((10, -20, 0, 5, 999), target.percent)
                self.assertEqual((20, -30, 0, 0, 9999), target.flat)
                self.assertEqual((-7, 13, 4500), (target.crit_flat, target.push_flat, target.hp))
                self.assertTrue(target.is_player)
                self.assertIsNone(target.pvp_percent)
                self.assertIsNone(target.pvp_flat)
                self.assertEqual(len(ELEMENTS), len(target.percent))

    def test_the_last_letter_picks_a_monster_or_a_player_and_no_hp_is_zero(self):
        monster = read_target('dofus3', GOOD)[0]
        player = read_target('dofus3', GOOD[:-1] + 'p')[0]
        self.assertFalse(monster.is_player)
        self.assertTrue(player.is_player)
        self.assertIsNone(monster.hp)
        self.assertEqual(GOOD, monster.token())

    def test_the_bounds_are_included_and_one_past_them_is_refused(self):
        edge = 'c999.-999.999.-999.0_9999.-9999.0.0.0_-9999_9999_99999999_m'
        target = read_target('dofus3', edge)[0]
        self.assertEqual((999, -999, 999, -999, 0), target.percent)
        self.assertEqual((9999, -9999, 0, 0, 0), target.flat)
        self.assertEqual((-9999, 9999, 99999999), (target.crit_flat, target.push_flat, target.hp))
        for value in ('c1000.0.0.0.0_0.0.0.0.0_0_0_0_m', 'c-1000.0.0.0.0_0.0.0.0.0_0_0_0_m',
                      'c0.0.0.0.0_10000.0.0.0.0_0_0_0_m', 'c0.0.0.0.0_-10000.0.0.0.0_0_0_0_m',
                      'c0.0.0.0.0_0.0.0.0.0_10000_0_0_m', 'c0.0.0.0.0_0.0.0.0.0_-10000_0_0_m',
                      'c0.0.0.0.0_0.0.0.0.0_0_10000_0_m', 'c0.0.0.0.0_0.0.0.0.0_0_-10000_0_m',
                      'c0.0.0.0.0_0.0.0.0.0_0_0_100000000_m', 'c0.0.0.0.0_0.0.0.0.0_0_0_-1_m'):
            with self.subTest(value=value):
                self.assertEqual((None, 'malformed'), read_target('dofus3', value))

    def test_every_other_shape_is_refused_as_malformed(self):
        cases = [
            'c', 'c_', 'C10.20.0.0.0_20.20.0.0.0_0_0_0_m', ' ' + GOOD, GOOD + ' ', GOOD + '\n',
            GOOD + '_', GOOD + '0', GOOD[:-1] + 'M', GOOD[:-1] + 'x', GOOD[:-2], 'c' + GOOD,
            'c10.20.0.0_20.20.0.0.0_0_0_0_m', 'c10.20.0.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0_0_0_0_m', 'c10.20.0.0.0_20.20.0.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0_m', 'c10.20.0.0.0_20.20.0.0.0_0_0_0_0_m',
            'c10..0.0.0_20.20.0.0.0_0_0_0_m', 'c.10.20.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0._20.20.0.0.0_0_0_0_m', 'c10,20,0,0,0_20,20,0,0,0_0_0_0_m',
            'c010.20.0.0.0_20.20.0.0.0_0_0_0_m', 'c10.20.0.0.0_20.20.0.0.0_00_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0_01_m', 'c-0.20.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_-0_0_0_m', 'c+10.20.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0_+1_m', 'c1.5.20.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.1e1_20.20.0.0.0_0_0_0_m', 'c10.20.0.0.0x_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0__m', 'c10.20.0.0.0_20.20.0.0.0__0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0_0_', 'c--5.0.0.0.0_0.0.0.0.0_0_0_0_m',
            'c10.20.0.0.0_20.20.0.0.0_0_0_0_m٠', 'c٠10.20.0.0.0_20.20.0.0.0_0_0_0_m',
            'c10.20.0.0.0-20.20.0.0.0_0_0_0_m', 'c10.20.0.0.0_20.20.0.0.0_0_0_0_mp',
        ]
        for value in cases:
            with self.subTest(value=value):
                self.assertEqual((None, 'malformed'), read_target('dofus3', value))
        self.assertEqual((None, 'malformed'), read_target('dofus3', [GOOD]))
        self.assertEqual((None, ''), read_target('dofus3', ''))

    def test_a_version_without_targets_refuses_a_well_formed_token_for_its_version(self):
        for version in ('touchbeta', 'retrobeta', 'wakfu'):
            with self.subTest(version=version):
                self.assertEqual((None, 'version'), read_target(version, GOOD))
                self.assertEqual((None, 'malformed'), read_target(version, GOOD + 'x'))

    def test_reading_a_token_keeps_nothing_in_the_monster_memory(self):
        before = (dict(targets._GRADES), dict(targets._INDEX))
        for value in (GOOD, 'c1.1_1_1_1_1_x'):
            read_target('dofus3', value)
        self.assertEqual(before, (targets._GRADES, targets._INDEX))


class APostedTypedTargetTests(SimpleTestCase):

    def _post(self, version, value):
        request = RequestFactory().post('/best_combo/', {'target': value})
        request.game_version = version
        seen = []

        def combo(char, solution, game_version, *args, **kwargs):
            seen.append(kwargs.get('target'))
            return {'total': 1}

        with mock.patch.object(spells_view, 'get_solution', return_value=object()), \
                mock.patch.object(spells_view, '_best_combo', combo):
            response = spells_view._best_combo_response(request, mock.Mock())
        return json.loads(response.content), seen[0]

    def test_the_turn_gets_the_typed_target_and_a_bad_one_is_refused_like_a_bad_grade(self):
        payload, target = self._post('dofus3', GOOD)
        self.assertEqual('custom', target.kind)
        self.assertNotIn('target_refused', payload)
        for value in ('c10.20.0.0_20.20.0.0.0_0_0_0_m', 'c1000.0.0.0.0_0.0.0.0.0_0_0_0_m'):
            payload, target = self._post('dofus3', value)
            with self.subTest(value=value):
                self.assertIsNone(target)
                self.assertEqual('malformed', payload['target_refused'])
                self.assertTrue(payload['target_refused_note'])
                self.assertEqual({'total': 1}, payload['best_combo'])
        payload, target = self._post('wakfu', GOOD)
        self.assertIsNone(target)
        self.assertEqual('version', payload['target_refused'])
