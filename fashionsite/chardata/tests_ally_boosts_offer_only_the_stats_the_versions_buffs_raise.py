# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An ally boost is kept only on a stat some buff spell of the version raises and the damage reads, as a whole number within the bound."""
import json
from unittest import mock

from django.test import RequestFactory, SimpleTestCase

from chardata import spell_combo, spells_view
from chardata.spell_combo import (BOOST_LIMIT, DAMAGE_READ_STATS, Castable, boostable_stats,
                                  get_damage_spells_for_version, read_boosts)

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')


def _raised(version):
    """Every stat a buff of the version's spells raises at some rank, read through the buff deltas."""
    found = set()
    for spells in get_damage_spells_for_version(version).values():
        for spell in spells:
            for level_index in range(len(spell.level_req)):
                for crit in (False, True):
                    found.update(Castable(spell, level_index, crit).buff_deltas(
                        spell.stacks or 1, in_force=True))
    return found


class TheOfferedStatsTests(SimpleTestCase):

    def test_each_version_offers_the_stats_its_buffs_raise_that_the_damage_reads(self):
        for version in VERSIONS:
            offered = set(boostable_stats(version))
            with self.subTest(version=version):
                self.assertTrue(offered)
                self.assertEqual(_raised(version) & DAMAGE_READ_STATS, offered)
                self.assertIn('pow', offered)
                self.assertEqual(sorted(offered), list(boostable_stats(version)))

    def test_a_stat_no_buff_raises_or_no_damage_reads_is_never_offered(self):
        for version in VERSIONS:
            offered = set(boostable_stats(version))
            with self.subTest(version=version):
                for stat in ('wis', 'vit', 'finalheals', 'hp', 'lock', 'earthres', 'xp', 'ap', 'range',
                             'mp'):
                    self.assertNotIn(stat, offered)
                self.assertTrue(offered <= DAMAGE_READ_STATS)

    def test_the_offer_follows_the_version_and_is_not_one_list_for_all(self):
        offers = {version: boostable_stats(version) for version in VERSIONS}
        self.assertIn('cridam', offers['touch'])
        self.assertNotIn('cridam', offers['dofus3'])
        self.assertIn('final', offers['dofus3'])
        self.assertNotIn('final', offers['touch'])
        self.assertNotIn('cridam', offers['retro'])
        self.assertGreater(len({offers[version] for version in VERSIONS}), 2)


class AReadBoostTests(SimpleTestCase):

    def test_only_offered_whole_numbers_within_the_bound_are_kept(self):
        posted = {'pow': 40, 'dam': -15, 'wis': 30, 'vit': 5, 'nonsense': 1, 'str': 0,
                  'cha': 9999, 'int': -9999, 'agi': 10000, 'ch': -10000}
        self.assertEqual({'pow': 40, 'dam': -15, 'cha': 9999, 'int': -9999},
                         read_boosts('dofus3', posted))
        self.assertEqual({'dam': -15, 'cha': 9999},
                         read_boosts('retro', {'dam': -15, 'cridam': 12, 'cha': 9999}))
        self.assertEqual(9999, BOOST_LIMIT)

    def test_final_damage_stays_above_minus_100_and_every_other_stat_has_the_plain_bound(self):
        self.assertEqual({'final': -99}, read_boosts('dofus3', {'final': -99}))
        self.assertEqual({'final': 9999}, read_boosts('dofus3', {'final': 9999}))
        for value in (-100, -101, -9999, 10000):
            with self.subTest(value=value):
                self.assertEqual({}, read_boosts('dofus3', {'final': value}))
        self.assertEqual({'pow': -9999}, read_boosts('dofus3', {'pow': -9999}))
        self.assertEqual({}, read_boosts('dofus3', {'pow': -10000}))

    def test_the_offer_is_remembered_per_version_and_per_site_build(self):
        from django.test import override_settings
        with mock.patch.dict(spell_combo._BOOSTABLE, {('dofus3', 'one'): ('pow',)}):
            with override_settings(SITE_VERSIONS={'dofus3': 'one'}):
                self.assertEqual(('pow',), boostable_stats('dofus3'))
            with override_settings(SITE_VERSIONS={'dofus3': 'two'}):
                self.assertGreater(len(boostable_stats('dofus3')), 1)
                self.assertIn(('dofus3', 'two'), spell_combo._BOOSTABLE)

    def test_a_value_that_is_not_a_whole_number_is_dropped(self):
        for value in (True, False, 1.5, 4.0, '40', None, [4], {'a': 1}, float('nan')):
            with self.subTest(value=value):
                self.assertEqual({}, read_boosts('dofus3', {'pow': value}))

    def test_anything_that_is_not_an_object_reads_as_no_boost(self):
        for posted in (None, [], ['pow'], 'pow', 40, {}):
            with self.subTest(posted=posted):
                self.assertEqual({}, read_boosts('dofus3', posted))


class APostedBoostTests(SimpleTestCase):

    def _post(self, version, boosts):
        data = {'boosts': boosts} if boosts is not None else {}
        request = RequestFactory().post('/best_combo/', data)
        request.game_version = version
        seen = []

        def combo(char, solution, game_version, *args, **kwargs):
            seen.append(kwargs)
            return {'total': 1}

        with mock.patch.object(spells_view, 'get_solution', return_value=object()), \
                mock.patch.object(spells_view, '_best_combo', combo):
            response = spells_view._best_combo_response(request, mock.Mock())
        self.assertEqual(200, response.status_code)
        return seen[0]

    def test_the_turn_gets_the_kept_boosts_only(self):
        kwargs = self._post('dofus3', json.dumps({'pow': 40, 'wis': 30, 'dam': 99999}))
        self.assertEqual({'pow': 40}, kwargs['boosts'])

    def test_a_boost_that_does_not_read_is_never_an_error(self):
        deep = '[' * 100000 + ']' * 100000
        for posted in ('not json', '[1, 2]', '"pow"', '{"pow": "a"}', '{"wis": 5}', '{}', '',
                       deep):
            with self.subTest(posted=posted):
                self.assertNotIn('boosts', self._post('dofus3', posted))
