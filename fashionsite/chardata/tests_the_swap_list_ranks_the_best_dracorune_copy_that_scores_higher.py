# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Asked for, the swap list adds each item's best Dracorune copy when it scores strictly higher, ranked by that score."""

import json
import pickle
from types import SimpleNamespace

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import item_exchange
from chardata.dracorune_fixtures import OPTIONS, element_move, runes, structure
from chardata.models import Char
from chardata.util import get_picker_cache_key
from fashionistapulp import dracorune_terms, dracorunes
from fashionistapulp.dofus_constants import STATS_NAMES, slots_for
from fashionistapulp.model import dracorune_signature
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

RESISTANCES = {element + suffix: weight for element in dracorunes.RESISTANCE_ELEMENTS
               for suffix, weight in (('res', 1), ('resper', 3))}


def weights_moving_to_the_target():
    source, target = element_move()
    return {source: 1, target: 3, 'vit': 1}


def a_char(owner, weights, version='beta'):
    minimal = ModelResultMinimal(
        {slot: None for slot in slots_for(version)},
        {'options': dict(OPTIONS), 'char_level': 200,
         'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
    return Char.objects.create(
        name='Swaps', char_name='swaps', char_class='Iop', char_build='build', level=200,
        minimum_stats=pickle.dumps({}), minimum_crits=b'',
        stats_weight=pickle.dumps(dict(weights)), options=pickle.dumps({}),
        inclusions=pickle.dumps({}), exclusions=pickle.dumps([]),
        minimal_solution=pickle.dumps(minimal),
        owner=owner, link_shared=False, game_version=version)


class TheOrderedListTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('beta')
        self.addCleanup(set_current_game_version, 'dofus3')

    def ordered(self, weights, type_name='Ring', stat_filters=()):
        char = SimpleNamespace(level=200, stats_weight=pickle.dumps(weights),
                               game_version='beta', id=None)
        return item_exchange._order_items(type_name, char, None, list(stat_filters), runes())

    def score(self, entry, weights):
        found = structure()
        score = item_exchange._rate(found, entry, weights)
        if isinstance(entry, item_exchange.DracoruneCopy):
            item = entry.item
            if item.name in found.or_items:
                item = found.get_or_item_by_name(item.name)[0]
            delta = next(variant.delta for variant
                         in dracorune_terms.item_variants(item, runes(), found)
                         if variant.key == entry.dracorune_key)
            score += sum(change * weights.get(found.get_stat_by_id(stat_id).key, 0)
                         for stat_id, change in delta)
        return score

    def test_each_copy_scores_strictly_above_its_item_and_the_list_is_by_score(self):
        weights = weights_moving_to_the_target()
        rows = self.ordered(weights)
        copies = [row for row in rows if isinstance(row, item_exchange.DracoruneCopy)]
        self.assertTrue(copies, 'no copy was listed, this proves nothing')
        scores = [self.score(row, weights) for row in rows]
        self.assertEqual(sorted(scores, reverse=True), scores)
        for copy in copies:
            self.assertGreater(self.score(copy, weights), self.score(copy.item, weights))

    def test_an_item_gets_at_most_one_copy_and_it_is_its_best(self):
        weights = weights_moving_to_the_target()
        found = structure()
        copies = [row for row in self.ordered(weights)
                  if isinstance(row, item_exchange.DracoruneCopy)]
        self.assertEqual(len(copies), len({copy.item.id for copy in copies}))
        for copy in copies:
            best = max(self.score(item_exchange.DracoruneCopy(copy.item, variant.key), weights)
                       for variant in dracorune_terms.item_variants(copy.item, runes(), found))
            self.assertEqual(best, self.score(copy, weights))

    def test_the_plain_rows_keep_their_order(self):
        weights = weights_moving_to_the_target()
        plain = [row for row in self.ordered(weights)
                 if not isinstance(row, item_exchange.DracoruneCopy)]
        char = SimpleNamespace(level=200, stats_weight=pickle.dumps(weights), id=None)
        self.assertEqual([item.id for item in item_exchange._order_items('Ring', char, None, [])],
                         [item.id for item in plain])

    def test_equal_resistance_weights_list_no_resistance_copy(self):
        for type_name in ('Ring', 'Cloak', 'Shield'):
            with self.subTest(type_name=type_name):
                keys = [row.dracorune_key for row in self.ordered(RESISTANCES, type_name)
                        if isinstance(row, item_exchange.DracoruneCopy)]
                self.assertEqual([], [key for key in keys if key.startswith('resistance:')])

    def test_a_weighted_element_lists_a_resistance_copy(self):
        weights = dict(RESISTANCES, airres=4)
        keys = [row.dracorune_key for row in self.ordered(weights, 'Cloak')
                if isinstance(row, item_exchange.DracoruneCopy)]
        self.assertTrue(keys)
        self.assertEqual(set(keys), {key for key in keys if key.endswith('>air')})

    def test_a_copy_that_moves_a_filtered_line_away_is_dropped(self):
        source, target = element_move()
        weights = weights_moving_to_the_target()
        filters = [{'key': source, 'min': 1}]
        rows = self.ordered(weights, stat_filters=filters)
        moved = [row for row in self.ordered(weights)
                 if isinstance(row, item_exchange.DracoruneCopy)
                 and row.dracorune_key.startswith('element:%s>' % source)]
        self.assertTrue(moved, 'no copy moves the line, this proves nothing')
        self.assertTrue([row for row in rows if not isinstance(row, item_exchange.DracoruneCopy)])
        self.assertEqual([], [row.dracorune_key for row in rows
                              if isinstance(row, item_exchange.DracoruneCopy)
                              and row.dracorune_key.startswith('element:%s>' % source)])

    def test_a_copy_survives_the_cache(self):
        copy = next(row for row in self.ordered(weights_moving_to_the_target())
                    if isinstance(row, item_exchange.DracoruneCopy))
        again = pickle.loads(pickle.dumps(copy))
        self.assertEqual((copy.item.id, copy.dracorune_key), (again.id, again.dracorune_key))


class WhereTheListOffersCopiesTests(SimpleTestCase):

    def test_only_versions_with_a_runes_file_and_slots_a_rune_goes_on(self):
        for version in ('dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertIsNone(dracorune_signature(version))
                self.assertIsNone(item_exchange._swap_runes(
                    SimpleNamespace(game_version=version), 'hat', 'true'))
        beta = SimpleNamespace(game_version='beta')
        self.assertIsNotNone(item_exchange._swap_runes(beta, 'hat', 'true'))
        self.assertIsNotNone(item_exchange._swap_runes(beta, 'weapon', 'true'))
        self.assertIsNone(item_exchange._swap_runes(beta, 'dofus1', 'true'))
        self.assertIsNone(item_exchange._swap_runes(beta, 'pet', 'true'))

    def test_the_hits_order_lists_no_copy(self):
        self.assertIsNone(item_exchange._swap_runes(
            SimpleNamespace(game_version='beta'), 'weapon', 'false'))

    def test_the_cache_key_of_the_copies_is_its_own(self):
        plain = get_picker_cache_key(7, 1, '', 'true', '[]')
        self.assertEqual(plain, get_picker_cache_key(7, 1, '', 'true', '[]', False))
        self.assertNotEqual(plain, get_picker_cache_key(7, 1, '', 'true', '[]', True))


class TheSwapListAnswerTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(cache.clear)
        cache.clear()
        owner = User.objects.create_user('swap-copies', 'sc@x.test', 'pw-42-solid')
        self.client.force_login(owner)
        self.char = a_char(owner, weights_moving_to_the_target())

    def answer(self, slot='ring1', **posted):
        data = {'slot': slot, 'page': '1', 'stat_filters_json': '[]', 'order_by_stat': 'true'}
        data.update(posted)
        response = self.client.post('/beta/itemexchange/%d/' % self.char.id, data)
        self.assertEqual(200, response.status_code)
        return json.loads(response.content.decode('utf-8'))

    def copies(self, answer):
        return [item for item in answer['items'] if '|' in str(item.get('row_key', ''))]

    def test_unchecked_is_the_answer_without_the_box(self):
        without = self.answer()
        cache.clear()
        unchecked = self.answer(dracorune_variants='false')
        self.assertEqual(without, unchecked)
        self.assertEqual([], [item for item in without['items'] if 'row_key' in item])

    def test_checked_lists_copies_keyed_by_their_row(self):
        plain_pages = self.answer()['max_page']
        found = self.answer(dracorune_variants='true')
        copies = self.copies(found)
        self.assertTrue(copies, 'no copy on the first page, this proves nothing')
        self.assertGreaterEqual(found['max_page'], plain_pages)
        for item in copies:
            row_key = item['row_key']
            self.assertEqual('%d|%s' % (item['id'], item['dracorune']['key']), row_key)
            self.assertIn(row_key, found['violations'])
            self.assertIn(row_key, found['differences'])
            self.assertTrue(item['dracorune_label'])
        self.assertEqual(len(copies), len({item['id'] for item in copies}))

    def test_the_two_lists_do_not_share_a_cache_entry(self):
        self.answer()
        self.assertTrue(self.copies(self.answer(dracorune_variants='true')))
        self.assertEqual([], self.copies(self.answer()))

    def test_the_hits_order_lists_no_copy(self):
        found = self.answer('weapon', order_by_stat='false', dracorune_variants='true')
        self.assertEqual([], self.copies(found))

    def test_a_slot_no_rune_goes_on_lists_no_copy(self):
        self.assertEqual([], self.copies(self.answer('dofus1', dracorune_variants='true')))
