# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The sidekick pages: their numbers, their five languages and their absence without the flag."""
import contextlib
import html
import os
import re

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_catalogue_view as catalogue_view
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_sidekicks_data as sidekicks_data
from chardata import wakfu_sidekicks_view as view
from chardata.wakfu_flag_for_tests import wakfu_flag

PREFIXES = {'en': '', 'fr': '/fr', 'es': '/es', 'pt': '/pt', 'de': '/de'}
SKALE = '/wakfu/encyclopedia/sidekick/2829-skale/'
PRIVATE = re.compile('[\ue000-\uf8ff]')
# Read on www.wakfu.com on 2026-12-22: health, AP, MP, WP, critical hit at level 245
OFFICIAL = {2828: (2490, 6, 3, 6, 3), 2829: (2490, 6, 3, 6, 3), 2830: (3222, 6, 3, 6, 3),
            2831: (2490, 6, 3, 6, 3), 3065: (3222, 6, 3, 6, 3), 4453: (2490, 6, 3, 6, 3)}


class WakfuSidekickPagesShowTheValuesOfTheOfficialOnesTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        with contextlib.closing(data.connect()) as conn:
            self.spells = dict(conn.execute(
                'SELECT sidekick, COUNT(*) FROM sidekick_spells GROUP BY sidekick'))

    def page(self, path, **query):
        response = self.client.get(path, query)
        self.assertEqual(200, response.status_code, path)
        return response

    def test_the_characteristics_equal_the_official_ones_at_the_highest_level(self):
        for ident, expected in OFFICIAL.items():
            found = dict(sidekicks_data.detail(
                sidekicks_data.sidekick(ident, 'en'), 'en', 245).characteristics)
            self.assertEqual(expected, tuple(found[key] for key in (
                'hp', 'ap', 'mp', 'wp', 'ferocity')), ident)

    def test_the_spells_are_read_at_the_level_of_the_sidekick_itself(self):
        one = sidekicks_data.sidekick(2829, 'en')
        for level, mastery in ((245, '514'), (100, '209')):
            lines = [line for spell in sidekicks_data.detail(one, 'en', level).spells
                     for line in spell.lines]
            self.assertTrue([line for line in lines if line.startswith(mastery + ' ')], level)

    def test_every_page_holds_every_spell_in_five_languages_with_no_raw_token(self):
        with wakfu_flag(True):
            for language, prefix in PREFIXES.items():
                self.assertEqual(16, len(sidekicks_data.index(language).sidekicks))
                for one in sidekicks_data.index(language).sidekicks:
                    response = self.client.get(
                        '%s/wakfu/encyclopedia/sidekick/%d/' % (prefix, one.id), follow=True)
                    context = response.context
                    self.assertEqual(self.spells[one.id], sum(
                        len(section['spells']) for section in context['sections']), one)
                    text = html.unescape(response.content.decode('utf-8'))
                    self.assertIsNone(PRIVATE.search(text), (language, one.id))
                    for section in context['sections']:
                        for spell in section['spells']:
                            for part in sum(spell['line_parts'] + spell['critical_parts'], []):
                                self.assertNotRegex(
                                    str(part.get('text', '')), r'[\[\]{}|]', (language, one.id))

    def test_every_element_a_line_shows_has_a_name(self):
        for one in sidekicks_data.index('en').sidekicks:
            detail = sidekicks_data.detail(one, 'en', 245)
            used = {ord(mark) - 0xE000 for spell in detail.spells
                    for line in spell.lines + spell.critical_lines
                    for mark in PRIVATE.findall(line)}
            for ident in used:
                self.assertIn(detail.elements[ident], view.ELEMENT_NAMES, one.id)

    def test_a_level_outside_the_range_is_brought_back_and_never_canonical(self):
        with wakfu_flag(True):
            for asked, shown in (('999', 245), ('0', 1), ('x', 245), ('100', 100)):
                response = self.page(SKALE, level=asked)
                self.assertEqual(shown, response.context['level'], asked)
            self.assertEqual('https://dofusfashionista.gg' + SKALE,
                             response.context['canonical_url'])

    def test_a_link_to_a_state_of_the_page_reaches_its_anchor(self):
        with wakfu_flag(True):
            for one in sidekicks_data.index('en').sidekicks:
                text = self.client.get('/wakfu/encyclopedia/sidekick/%d/' % one.id,
                                       follow=True).content.decode('utf-8')
                for anchor in set(re.findall(r'href="#(state-\d+)"', text)):
                    self.assertIn('id="%s"' % anchor, text, one.id)

    def test_the_list_finds_a_sidekick_by_its_name_and_by_its_spell(self):
        with wakfu_flag(True):
            for query in ('skale', 'Raz-de-Mar\u00e9e'):
                cards = self.page('/fr/wakfu/encyclopedia/sidekicks/', q=query).context['items_page']
                self.assertEqual(['Skale'], [card['name'] for card in cards], query)

    def test_the_hub_and_the_sitemap_hold_the_list_and_every_page(self):
        with wakfu_flag(True):
            self.assertIn('/wakfu/encyclopedia/sidekicks/', self.page(
                '/wakfu/encyclopedia/').content.decode('utf-8'))
            paths = [path for path in catalogue_view.sitemap_paths('en')
                     if '/encyclopedia/sidekick/' in path]
        self.assertEqual(16, len(set(paths)))

    def test_with_the_flag_off_no_sidekick_route_answers(self):
        with wakfu_flag(False):
            for prefix in PREFIXES.values():
                for path in ('/wakfu/encyclopedia/sidekicks/', SKALE):
                    self.assertEqual(404, self.client.get(prefix + path).status_code)
                self.assertEqual(404, self.client.get(
                    prefix + '/encyclopedia/sidekicks/').status_code)
