# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Without a boost, or with only boosts that read as none, the payload, the turn key and the call to the turn are exactly what they were before boosts."""
import json
from unittest import mock

from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase

from chardata import spells_view
from chardata.spell_combo import _turn_key, castable_spells, get_damage_spells_for_version
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
TOKEN = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'mp': 5, 'hp': 3900, 'final': 5}
NO_BOOSTS = ('{}', '[]', '', 'null', 'not json', '{"wis": 50}', '{"pow": 0}', '{"pow": 1.5}',
             '{"pow": "9"}', '{"pow": 10000}', '{"unknown": 3}', '{"pow": true}')


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    for key, value in STATS.items():
        if key in stats:
            stats[key] = value
    return stats


def _class(version):
    return sorted(name for name in get_damage_spells_for_version(version) if name != 'default')[0]


class ANoBoostTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _response(self, version, **posted):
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
            return spells_view._best_combo_response(request, char).content

    def test_a_boost_that_reads_as_none_leaves_the_response_bytes_unchanged(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for extra in ({}, {'target': TOKEN}):
                plain = self._response(version, **extra)
                self.assertNotIn(b'boost', plain)
                for posted in NO_BOOSTS:
                    with self.subTest(version=version, boosts=posted, extra=sorted(extra)):
                        self.assertEqual(plain, self._response(version, boosts=posted, **extra))

    def test_the_turn_with_no_boosts_equals_the_turn_with_none_given(self):
        for version in VERSIONS:
            set_current_game_version(version)
            char_class = _class(version)
            spells = castable_spells(char_class, 200, version)
            char = mock.Mock(char_class=char_class, level=200)
            solution = mock.Mock(item_list=[])
            solution.get_stats_total.return_value = _stats(version)
            payloads = []
            for kwargs in ({}, {'boosts': None}, {'boosts': {}}):
                with mock.patch('chardata.spell_combo.castable_spells', return_value=spells), \
                        mock.patch('chardata.spell_combo.buffs_in_force', return_value={}), \
                        mock.patch('chardata.spell_combo.stacks_in_force', return_value={}), \
                        mock.patch('chardata.temporix_mode.solution_uses_temporix',
                                   return_value=False), \
                        mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                        mock.patch.object(spells_view, '_weapon_castable', return_value=None):
                    payloads.append(json.dumps(spells_view._best_combo(
                        char, solution, version, **kwargs), sort_keys=True))
            with self.subTest(version=version):
                self.assertEqual(1, len(set(payloads)))

    def test_the_turn_is_called_without_a_boosts_argument_when_none_reads(self):
        request = RequestFactory().post('/best_combo/', {'boosts': '{"wis": 5}'})
        request.game_version = 'dofus3'
        seen = []

        def combo(char, solution, game_version, *args, **kwargs):
            seen.append((args, kwargs))
            return {'total': 1}

        with mock.patch.object(spells_view, 'get_solution', return_value=object()), \
                mock.patch.object(spells_view, '_best_combo', combo):
            spells_view._best_combo_response(request, mock.Mock())
        self.assertNotIn('boosts', seen[0][1])
        self.assertNotIn('per_spell', seen[0][1])

    def test_a_boost_enters_the_turn_key_and_none_leaves_it_as_it_was(self):
        for version in VERSIONS:
            set_current_game_version(version)
            spells = castable_spells(_class(version), 200, version)
            stats = _stats(version)
            boosted = dict(stats, pow=stats['pow'] + 1)
            key = _turn_key(stats, spells, 11, False, None, version, False, 200)
            with self.subTest(version=version):
                self.assertEqual(key, _turn_key(dict(stats), spells, 11, False, None, version,
                                                False, 200))
                self.assertNotEqual(key, _turn_key(boosted, spells, 11, False, None, version,
                                                   False, 200))
