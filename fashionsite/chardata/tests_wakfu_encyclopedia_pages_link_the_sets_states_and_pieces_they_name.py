# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""An item, its set, its states and its sublimation pages lead to one another."""
import html
import os
import re

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_encyclopedia_data as data
from chardata.wakfu_encyclopedia_links import detail_path
from chardata.wakfu_flag_for_tests import wakfu_flag


class WakfuEncyclopediaPagesLinkTheSetsStatesAndPiecesTheyNameTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.idx = data.index('en')
        self.held = catalogue_data.catalogue('en')
        self.links = catalogue_data.links()

    def html(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def item_path(self, item):
        return '/wakfu/encyclopedia/item/%s/%d-x/' % (item.ankama_type, item.id)

    def test_an_item_links_its_set_and_the_set_links_its_items(self):
        item = next(one for one in self.idx.items if one.set_id in self.idx.sets_by_id)
        with wakfu_flag(True):
            entry = self.idx.sets_by_id[item.set_id]
            path = detail_path('encyclopedia_set', entry.id, entry.name)
            self.assertIn('href="%s"' % path, self.html(self.item_path(item)))
            page = self.html(path)
            for piece in data.set_detail(entry.id, 'en').pieces:
                self.assertRegex(page, r'href="/wakfu/encyclopedia/item/[a-z]+/%d-' % piece.id)

    def test_an_item_links_each_state_it_names_with_its_lines_as_a_tooltip(self):
        checked = 0
        with wakfu_flag(True):
            for ident, states in sorted(self.links.by_item.items()):
                for state in states:
                    one = self.held.states_by_id.get(state)
                    if one is None or not one.lines:
                        continue
                    detail = data.item_detail(ident, 'en')
                    if not any(one.name in line.text for line in detail.lines):
                        continue
                    text = self.html(self.item_path(self.idx.by_id[ident]))
                    found = re.search(r'<a href="%s" title="([^"]*)">' % re.escape(
                        detail_path('encyclopedia_state', one.id, one.name)), text)
                    self.assertIsNotNone(found, (ident, state))
                    self.assertTrue(html.unescape(found.group(1)).startswith(
                        one.lines[0].text[:40]), found.group(1))
                    checked += 1
                    break
                if checked == 12:
                    break
        self.assertEqual(12, checked)

    def test_a_state_page_links_the_items_that_name_it(self):
        with wakfu_flag(True):
            for state in sorted(set(self.links.items_of) & self.links.listed)[:8]:
                one = self.held.states_by_id[state]
                text = self.html(detail_path('encyclopedia_state', one.id, one.name))
                for item in self.links.items_of[state]:
                    self.assertRegex(text, r'href="/wakfu/encyclopedia/item/[a-z]+/%d-' % item)

    def test_no_shown_name_or_line_of_any_family_keeps_a_token(self):
        for language in ('fr', 'en', 'es', 'pt', 'de'):
            held = catalogue_data.catalogue(language)
            for one in held.sublimations + held.states:
                self.assertTrue(one.name, one.id)
                for text in [one.name] + [line.text for line in one.lines]:
                    self.assertNotRegex(text, r'[\[\]{}]|</|&\w+;', (language, one.id))
            for rune in held.runes:
                for step in rune.steps:
                    for line in step.lines + step.doubled_lines:
                        self.assertNotRegex(line.text, r'[\[\]{}<>]', (language, rune.id))

    def test_each_filter_of_the_sublimations_keeps_the_ones_that_match(self):
        found = self.held.sublimations
        for kind in catalogue_data.KINDS:
            kept = catalogue_data.filter_sublimations(found, kind=kind)
            self.assertEqual([one for one in found if one.kind == kind], kept)
            self.assertTrue(kept)
        kept = catalogue_data.filter_sublimations(found, colours=(None, 2, 3))
        self.assertTrue(kept)
        self.assertEqual([one for one in found if one.colours[1:] == (2, 3)], kept)
        name = found[0].name
        self.assertIn(found[0], catalogue_data.filter_sublimations(found, q=name.upper()))

    def test_the_level_filter_of_the_sets_keeps_those_with_a_piece_in_range(self):
        kept = catalogue_data.filter_sets(self.idx.sets, min_level=100, max_level=110)
        self.assertTrue(0 < len(kept) < len(self.idx.sets))
        for one in kept:
            self.assertTrue(one.max_level >= 100 and one.min_level <= 110)

    def test_a_set_total_never_counts_two_pieces_of_one_slot(self):
        conn = data.connect()
        self.addCleanup(conn.close)
        places = {}
        for item_type, position in conn.execute(
                'SELECT item_type, position FROM item_type_position'):
            places.setdefault(item_type, set()).add(position)
        for entry in self.idx.sets:
            worn = catalogue_data._worn_together(conn, data.set_detail(entry.id, 'en').pieces)
            for item_type in {one.type for one in worn}:
                self.assertLessEqual(sum(one.type == item_type for one in worn),
                                     len(places[item_type]), entry.id)
            for rarity in (catalogue_data.EPIC_RARITY, catalogue_data.RELIC_RARITY):
                self.assertLessEqual(sum(one.rarity == rarity for one in worn), 1, entry.id)
