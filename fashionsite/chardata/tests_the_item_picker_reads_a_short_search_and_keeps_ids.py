# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The item picker searches on the start of a long text, takes one filter a stat and keeps its lists as ids."""

import json
import pickle

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase

from chardata import item_exchange
from chardata.tests_a_piece_its_build_cannot_wear_is_refused_at_every_door import _Build
from fashionistapulp.structure import get_structure, set_current_game_version

SEARCH_TERM_LIMIT = 100
VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')


class TheItemPickerSearchTests(_Build):

    def _seen_terms(self, path, data):
        seen = []
        real = item_exchange.get_picker_cache_key

        def key(char, item_type, search_term, *rest):
            seen.append((search_term,) + rest[:1])
            return real(char, item_type, search_term, *rest)
        item_exchange.get_picker_cache_key = key
        self.addCleanup(setattr, item_exchange, 'get_picker_cache_key', real)
        self.assertEqual(200, self.client.post(path, data).status_code)
        return seen

    def test_both_lists_search_on_the_first_characters_of_a_long_text(self):
        char = self._char('dofus3')
        for path in ('/itemadd/%d/', '/itemexchange/%d/'):
            with self.subTest(path=path):
                seen = self._seen_terms(path % char.id, {
                    'slot': 'hat', 'page': '1', 'search_term': 'ab' * SEARCH_TERM_LIMIT})
                self.assertEqual({SEARCH_TERM_LIMIT}, {len(term) for term, _order in seen})

    def test_an_unknown_order_reads_as_the_usual_one(self):
        char = self._char('dofus3')
        seen = {order for value in ('true', 'other', 'false')
                for _term, order in self._seen_terms('/itemexchange/%d/' % char.id, {
                    'slot': 'hat', 'page': '1', 'order_by_stat': value})}
        self.assertEqual({'true', 'false'}, seen)

    def test_the_second_answer_is_the_first_one(self):
        for version in ('dofus3', 'beta', 'retro'):
            char = self._char(version)
            prefix = '' if version == 'dofus3' else '/' + version
            for path in ('%s/itemadd/%d/', '%s/itemexchange/%d/'):
                for slot in ('hat', 'ring1', 'weapon'):
                    with self.subTest(version=version, path=path, slot=slot):
                        first, second = [self.client.post(path % (prefix, char.id), {
                            'slot': slot, 'page': '1'}).content for _ in range(2)]
                        self.assertEqual(first, second)


class TheItemPickerListTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(cache.clear)

    def test_a_kept_list_comes_back_with_the_same_entries(self):
        for version in VERSIONS:
            set_current_game_version(version)
            structure = get_structure()
            top = max(structure.types)
            for type_name in structure.types[top]:
                with self.subTest(version=version, type_name=type_name):
                    items = structure.get_unique_items_by_type_and_level(type_name, top)
                    item_exchange._keep_list('kept', items)
                    back = item_exchange._kept_list('kept', structure)
                    self.assertEqual(len(items), len(back))
                    self.assertTrue(all(a is b for a, b in zip(items, back)))

    def test_a_kept_list_weighs_under_forty_bytes_an_item(self):
        set_current_game_version('dofus3')
        structure = get_structure()
        items = structure.get_unique_items_by_type_and_level('Weapon', max(structure.types))
        item_exchange._keep_list('kept', items)
        self.assertLess(len(pickle.dumps(cache.get('kept'))), 40 * len(items))

    def test_repeated_filters_on_a_stat_become_its_highest(self):
        request = RequestFactory().post('/', {'stat_filters_json': json.dumps(
            [{'key': 'vit', 'min': n % 50} for n in range(500)] + [{'key': 'ap', 'min': 1}])})
        self.assertEqual([{'key': 'ap', 'min': 1}, {'key': 'vit', 'min': 49}],
                         item_exchange._parse_stat_filters(request))
