# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Unknown stats, too deep order rows and default controls leave the item, set and monster lists and their canonical as they are."""
import json
import re

from django.test import TestCase

from chardata.encyclopedia_filters import MAX_ORDER_ROWS, MAX_STAT_ROWS
from chardata.wakfu_flag_for_tests import wakfu_flag

LISTS = ('/encyclopedia/', '/encyclopedia/sets/', '/encyclopedia/monsters/')
DEFAULTS = {
    '/encyclopedia/': {'q': '', 'type': '', 'min_level': '', 'max_level': '', 'stat_key': '',
                       'stat_min': '', 'order_key': '', 'order_dir': 'desc',
                       'order_rows_json': '[{"key":"","dir":"desc"}]'},
    '/encyclopedia/sets/': {'q': '', 'sort': 'name'},
    '/encyclopedia/monsters/': {'q': '', 'sort': 'name', 'drop_kind': 'all', 'weak': 'all'},
}


class EncyclopediaControlTests(TestCase):

    def read(self, path, **query):
        response = self.client.get(path, query)
        self.assertEqual(200, response.status_code, path)
        return response

    def canonical(self, path, **query):
        return self.read(path, **query).context['canonical_url']

    def test_a_stat_the_version_lacks_filters_and_sorts_nothing(self):
        whole = self.read('/encyclopedia/').context['items_count']
        odd = self.read('/encyclopedia/', stat_key='nosuchstat', stat_min='1',
                        order_rows_json=json.dumps([{'key': 'nosuchstat', 'dir': 'asc'}]))
        self.assertEqual(whole, odd.context['items_count'])
        self.assertEqual('', odd.context['selected_stat_rows'][0]['key'])
        self.assertEqual('', odd.context['selected_order_rows'][0]['key'])

    def test_a_stat_the_version_has_still_filters(self):
        whole = self.read('/encyclopedia/').context['items_count']
        some = self.read('/encyclopedia/', stat_key='ap', stat_min='1').context['items_count']
        self.assertTrue(0 < some < whole)

    def test_order_rows_nested_too_deep_are_ignored(self):
        deep = self.read('/encyclopedia/', order_rows_json='[' * 100000)
        self.assertEqual([{'key': '', 'dir': 'desc'}], deep.context['selected_order_rows'])

    def test_a_page_reached_with_default_controls_keeps_its_canonical(self):
        for path in LISTS:
            with self.subTest(path=path):
                plain = self.canonical(path, page=2)
                self.assertTrue(plain.endswith(path + '?page=2'), plain)
                self.assertEqual(plain, self.canonical(path, page=2, **DEFAULTS[path]))

    def test_a_filtered_or_sorted_page_points_at_the_plain_list(self):
        for path, query in (('/encyclopedia/', {'min_level': '10'}),
                            ('/encyclopedia/', {'order_key': 'ap', 'order_dir': 'asc'}),
                            ('/encyclopedia/sets/', {'sort': 'level'}),
                            ('/encyclopedia/monsters/', {'sort': 'level'}),
                            ('/encyclopedia/monsters/', {'drop_kind': 'items'})):
            with self.subTest(path=path, query=query):
                self.assertTrue(self.canonical(path, page=2, **query).endswith(path))

    def test_the_add_buttons_stop_at_the_number_of_rows_read(self):
        for path in ('/encyclopedia/', '/wakfu/encyclopedia/'):
            with self.subTest(path=path), wakfu_flag(True):
                html = self.read(path).content.decode()
                for name, button, most in (('stat-filter-list', 'addButton', MAX_STAT_ROWS),
                                           ('stat-order-list', 'addOrderButton', MAX_ORDER_ROWS)):
                    element = re.search(r'<div\b[^>]*\bid="%s"[^>]*>' % name, html).group(0)
                    self.assertIn('data-max-rows="%d"' % most, element)
                    self.assertRegex(html, r'%s\.disabled\s*=\s*rows\.length\s*>=' % button)
