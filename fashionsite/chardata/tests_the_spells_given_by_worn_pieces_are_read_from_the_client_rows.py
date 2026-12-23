# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The generator reads the spells an item or a set bonus gives from effect 722 of the client, and each spell's rows from the transformed spells."""
import json
import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module

FIRE_DAMAGE = {'category': 2, 'element_id': 2}
MP_REMOVAL = {'category': 0, 'element_id': -1}


def _row(action, value=0, side=0):
    return {'actionId': action, 'value': value, 'diceNum': 0, 'diceSide': side}


def _effect(effect_id, low=0, high=0, metadata=None, order=0, **fields):
    row = {'effect_id': effect_id, 'order': order, 'target_mask': 'A', 'triggers': 'I', 'duration': 0,
           'delay': 0, 'random': 0, 'group': 0, 'dice': {'min': low, 'max': high},
           'effect_metadata': metadata or {}}
    row.update(fields)
    return row


def _spell(spell_id, effects, critical=(), grade=1, **level):
    fields = {'grade': grade, 'ap_cost': 4, 'critical_hit_probability': 25, 'max_cast_per_turn': 2,
              'max_cast_per_target': 1, 'min_cast_interval': 0, 'range': {'min': 2, 'max': 3},
              'effects': list(effects), 'critical_effects': list(critical)}
    fields.update(level)
    names = {'name_%s' % language: '%s %d' % (language, spell_id) for language in ('en', 'fr', 'es', 'pt', 'de')}
    return dict(names, ankama_id=spell_id, levels=[fields])


class TheRowsThatGiveASpellTests(SimpleTestCase):

    def setUp(self):
        self.reader = itemscraper_module('store_given_spells')

    def test_an_item_row_gives_the_spell_at_its_grade_and_a_set_row_at_the_first(self):
        rows = [_row(99, 0, 8), _row(722, 12404, 1), _row(722, 2056, 3), _row(722, 8166, 0), _row(722, 0, 1)]
        self.assertEqual([(12404, 1), (2056, 3), (8166, 1)], self.reader.given_rows(rows))

    def test_only_the_items_and_sets_of_the_site_are_read_each_set_bonus_under_its_number_of_pieces(self):
        refs = {1: _row(722, 500, 1), 2: _row(125, 20), 3: _row(722, 600), 4: _row(722, 601)}
        items = ({10: {'possibleEffects': {'Array': [{'rid': 1}]}},
                  11: {'possibleEffects': {'Array': [{'rid': 2}]}},
                  12: {'possibleEffects': {'Array': [{'rid': 1}]}}}, refs)
        sets = ({20: {'effects': {'Array': [{'values': {'Array': [{'rid': 3}]}},
                                            {'values': {'Array': [{'rid': 2}]}},
                                            {'values': {'Array': [{'rid': 2}, {'rid': 4}]}}]}},
                 21: {'effects': {'Array': [{'values': {'Array': [{'rid': 3}]}}]}}}, refs)
        by_item, by_set = self.reader.read_sources(items, sets, {10, 11}, {20})
        self.assertEqual({10: [(500, 1)]}, by_item)
        self.assertEqual({20: {1: [(600, 1)], 3: [(601, 1)]}}, by_set)


class TheRowsOfAGivenSpellTests(SimpleTestCase):

    def setUp(self):
        self.reader = itemscraper_module('store_given_spells')

    def test_a_hit_is_read_with_its_critical_and_its_cast_line(self):
        spell = _spell(8166, [_effect(99, 35, 40, FIRE_DAMAGE), _effect(1080, 4, 0, MP_REMOVAL, order=1)],
                       [_effect(99, 52, 60, FIRE_DAMAGE), _effect(1080, 4, 0, MP_REMOVAL, order=1)])
        entry = self.reader.read_grade(spell, 1)
        self.assertEqual([{'element': 'FIRE', 'normal': '35-40', 'critical': '52-60'}], entry['rows'])
        self.assertEqual([], entry['unread'])
        self.assertEqual((4, 25, 2, 1, 0, [2, 3]), tuple(entry[key] for key in (
            'ap', 'crit', 'per_turn', 'per_target', 'cooldown', 'range')))
        self.assertEqual('fr 8166', entry['name']['fr'])

    def test_the_range_follows_the_characteristic_only_when_the_grade_is_flagged_so(self):
        boosted = itemscraper_module('store_spell_reference').RANGE_CAN_BE_BOOSTED
        hit = [_effect(99, 5, 6, FIRE_DAMAGE)]
        self.assertTrue(self.reader.read_grade(_spell(1, hit, flags=boosted | 1), 1)['modifiable_range'])
        self.assertFalse(self.reader.read_grade(_spell(1, hit, flags=(boosted << 1) | 1), 1)['modifiable_range'])
        self.assertFalse(self.reader.read_grade(_spell(1, hit), 1)['modifiable_range'])

    def test_a_grade_the_spell_does_not_have_is_none(self):
        self.assertIsNone(self.reader.read_grade(_spell(1, [_effect(99, 1, 2, FIRE_DAMAGE)]), 2))

    def test_a_hit_that_does_not_land_on_an_enemy_with_the_cast_is_left_unread(self):
        late = dict(duration=2)
        for changed in (late, dict(triggers='TB'), dict(delay=1), dict(target_mask='a,C'), dict(random=50),
                        dict(group=1)):
            with self.subTest(**changed):
                entry = self.reader.read_grade(_spell(1, [_effect(99, 5, 6, FIRE_DAMAGE, **changed)]), 1)
                self.assertEqual(([], ['99']), (entry['rows'], entry['unread']))

    def test_a_row_that_runs_another_spell_is_left_unread(self):
        entry = self.reader.read_grade(_spell(10913, [_effect(950), _effect(792, 10911, 1)]), 1)
        self.assertEqual(([], ['792']), (entry['rows'], entry['unread']))

    def test_a_row_that_is_no_damage_is_neither_a_hit_nor_unread(self):
        entry = self.reader.read_grade(_spell(8168, [_effect(128, 4, 0, MP_REMOVAL, target_mask='a')]), 1)
        self.assertEqual(([], []), (entry['rows'], entry['unread']))


class TheTransformedSpellsAreReadOneAtATimeTests(SimpleTestCase):

    def setUp(self):
        self.reader = itemscraper_module('store_given_spells')

    def test_the_wanted_spells_are_found_whatever_the_size_of_a_read(self):
        spells = [_spell(number, [_effect(99, number, number + 1, FIRE_DAMAGE)]) for number in range(1, 40)]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'spells.json')
            with open(path, 'w', encoding='utf-8') as handle:
                json.dump(spells, handle, indent=2, ensure_ascii=False)
            for size in (64, 1000, 1 << 20):
                with self.subTest(size=size), mock.patch.object(self.reader, 'CHUNK', size):
                    found = self.reader.spells_by_id(path, {3, 17, 39})
                    self.assertEqual({3, 17, 39}, set(found))
                    self.assertEqual(spells[16], found[17])
            with mock.patch.object(self.reader, 'CHUNK', 64):
                self.assertEqual({2}, set(self.reader.spells_by_id(path, {2, 4000})))


class TheStoredTableTests(SimpleTestCase):

    def setUp(self):
        self.reader = itemscraper_module('store_given_spells')

    def test_each_source_names_the_grades_it_gives(self):
        spells = {500: _spell(500, [_effect(99, 5, 6, FIRE_DAMAGE)]), 600: _spell(600, [_effect(128, 4)])}
        table = self.reader.build({10: [(500, 1)]}, {20: {1: [(600, 1)], 2: [(500, 1)]}}, spells,
                                  {'en': 'Add a temporary spell'}, '3.8.4.9')
        self.assertEqual({'10': ['500/1']}, table['items'])
        self.assertEqual({'20': {'1': ['600/1'], '2': ['500/1']}}, table['sets'])
        self.assertEqual({'500/1', '600/1'}, set(table['spells']))
        self.assertEqual(('3.8.4.9', {'en': 'Add a temporary spell'}), (table['client_version'], table['label']))

    def test_a_given_spell_missing_from_the_transformed_spells_stops_the_run(self):
        with self.assertRaises(SystemExit):
            self.reader.build({10: [(500, 1)]}, {}, {}, {}, '3.8.4.9')

    def test_a_source_naming_a_grade_its_spell_does_not_have_is_left_out_whole(self):
        spells = {500: _spell(500, [_effect(99, 5, 6, FIRE_DAMAGE)]), 600: _spell(600, [_effect(128, 4)])}
        with mock.patch('sys.stderr'):
            table = self.reader.build({10: [(600, 1), (500, 2)], 11: [(600, 1)]}, {20: {1: [(500, 2)], 2: [(500, 1)]}},
                                      spells, {}, '3.8.4.9')
        self.assertEqual({'11': ['600/1']}, table['items'])
        self.assertEqual({'20': {'2': ['500/1']}}, table['sets'])
        self.assertEqual({'500/1', '600/1'}, set(table['spells']))
