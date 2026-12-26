# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page puts gear first and highlights one main action."""

import dataclasses
import html
import re
from unittest import mock

from django.contrib.staticfiles import finders
from django.test import Client
from django.utils import translation

from chardata import wakfu_build_options, wakfu_solution_page
from chardata.solution import set_minimal_solution
from chardata.util import shared_build_path
from chardata.wakfu_solution import CLOSEST, EDITED, IMPORTED
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces
from fashionistapulp.wakfu_model import TIME_LIMIT
from fashionistapulp.wakfu_slots import SOLVED_SLOTS

FINISHED, OPEN = {}, {'status': TIME_LIMIT, 'settled': False}
STATES = ((FINISHED, 'Change my choices'), (OPEN, 'Continue the search'),
          ({'origin': CLOSEST}, 'Change my choices'), ({'origin': EDITED}, 'Search again'),
          ({'origin': IMPORTED}, 'Search again'), ({'data_version': '0.0.0.0'}, 'Search again'))
ORDER = ('<h1', 'wakfu-search-state', 'wakfu-main-action', 'id="slot-HEAD"', 'wakfu-enchantment',
         'wakfu-totals', 'id="not-counted"', 'wakfu-tools', 'wakfu-credits')
DASHES = re.compile('[\u2010-\u2015]')


class TheWakfuResultPageOrderTests(ResultPageCase):
    def store(self, **facts):
        set_minimal_solution(self.char, make_solution(self.char, **facts))

    def page(self, path=None):
        """Return the HTML from the build section onward with selected attributes quoted."""
        text = re.sub(r'(\s(?:id|class|href|action))=([^\s">]+)', r'\1="\2"', self.text(path))
        return text[text.index('wakfu-solution wakfu-build'):]

    def main_actions(self, page):
        return [html.unescape(re.sub(r'<[^>]+>', '', one)).strip() for one in re.findall(
            r'<(?:a|button)\b[^>]*wakfu-main-action[^>]*>(.*?)</(?:a|button)>', page, re.S)]

    def test_the_pieces_come_after_the_name_the_sentence_and_the_main_action(self):
        for facts, _label in STATES:
            with self.subTest(facts=facts):
                self.store(**facts)
                page = self.page()
                found = [page.index(mark) for mark in ORDER]
                self.assertEqual(sorted(found), found)

    def test_one_main_action_follows_the_state_of_the_search(self):
        for facts, label in STATES:
            with self.subTest(facts=facts):
                self.store(**facts)
                self.assertEqual([label], self.main_actions(self.page()))

    def test_the_next_search_group_is_there_only_with_something_in_it(self):
        choices = wakfu_build_options.read(self.char)
        head = pieces()['HEAD']
        self.client.logout()
        for facts, forbidden, shown in ((OPEN, (), True), (FINISHED, (), False),
                                        ({'origin': IMPORTED}, (), False),
                                        ({'origin': IMPORTED}, (head,), True)):
            with self.subTest(facts=facts, forbidden=forbidden):
                wakfu_build_options.store(
                    self.char, dataclasses.replace(choices, forbidden=forbidden))
                self.store(**facts)
                with mock.patch('chardata.anon_projects.owns_anon_char', return_value=True):
                    self.assertEqual(shown, '<h3>Next search</h3>' in self.page())

    def test_choices_that_changed_make_a_new_search_the_main_action(self):
        choices = wakfu_build_options.read(self.char)
        for facts in (FINISHED, OPEN):
            with self.subTest(facts=facts):
                wakfu_build_options.store(self.char, choices)
                self.store(**facts)
                wakfu_build_options.store(
                    self.char, dataclasses.replace(choices, minimums={'ap': 10}))
                page = self.page()
                self.assertEqual(['Search again'], self.main_actions(page))
                self.assertNotIn('continuesearch', page)

    def test_three_actions_at_most_are_seen_before_the_first_piece(self):
        for facts, _label in STATES:
            with self.subTest(facts=facts):
                self.store(**facts)
                page = self.page()
                before = re.sub(r'<section\b[^>]*\shidden\b.*?</section>', '',
                                page[:page.index('wakfu-pieces')], flags=re.S)
                buttons = re.findall(r'<(?:a|button)\b[^>]*button-generic[^>]*>', before)
                self.assertEqual(3, sum(' hidden' not in one for one in buttons))

    def test_the_owner_keeps_every_action_in_each_state(self):
        ident = self.char.id
        for facts, _label in STATES:
            with self.subTest(facts=facts):
                self.store(**facts)
                page = self.page()
                for mark in ('/wakfu/searchagain/%d/' % ident, '/wakfu/project/%d/' % ident,
                             '/wakfu/enchant/%d/' % ident, '/wakfu/spells/%d/' % ident,
                             'id="wakfu-share"', 'id="wakfu-unshare"', 'data-compare-add',
                             'data-wt-ingredients', 'Export as JSON', 'Add all items to my Workshop',
                             'Pieces the search may use', 'name="tag"'):
                    self.assertIn(mark, page)
                self.assertEqual(facts is OPEN, 'continuesearch' in page)

    def test_a_set_of_older_game_data_can_still_be_continued(self):
        self.store(**OPEN, data_version='0.0.0.0')
        page = self.page()
        self.assertEqual(['Search again'], self.main_actions(page))
        self.assertGreater(page.index('continuesearch'), page.index('wakfu-tools'))

    def test_each_action_of_a_piece_names_its_slot(self):
        page = self.page()
        card = page[page.index('id="slot-HEAD"'):].split('</article>')[0]
        for label in ('Lock this piece', 'Forbid', 'Swap', 'Take off'):
            with self.subTest(label=label):
                self.assertIn('aria-label="%s (Helmet)"' % label, card)
        self.assertIn('<summary', card)

    def test_every_slot_of_a_build_is_in_one_column(self):
        columns = [key for pair in wakfu_solution_page.SLOT_COLUMNS for column in pair
                   for key in column]
        self.assertEqual(sorted(SOLVED_SLOTS), sorted(columns))
        self.assertEqual(columns, re.findall(r'id="slot-(\w+)"', self.page()))

    def test_a_visitor_copies_the_build_and_gets_no_action_of_the_owner(self):
        self.char.link_shared = True
        self.char.save()
        self.client = Client()
        page = self.page(shared_build_path(self.char))
        self.assertEqual(['Copy this build'], self.main_actions(page))
        for mark in ('searchagain', 'continuesearch', 'wakfu-share', 'setitemlocked'):
            self.assertNotIn(mark, page)

    def test_the_sentences_exist_in_five_languages_without_a_dash(self):
        for state, sentence in wakfu_solution_page.SEARCH_SENTENCES.items():
            said = set()
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                with translation.override(language):
                    said.add(str(sentence))
            with self.subTest(state=state):
                self.assertEqual(5, len(said))
                self.assertEqual([], [one for one in said if DASHES.search(one)])

    def test_each_page_of_a_build_links_the_others(self):
        ident = self.char.id
        pages = ['/wakfu/%s/%d/' % (name, ident)
                 for name in ('project', 'solution', 'enchant', 'spells')]
        for path in pages:
            linked = re.findall(r'href="?([^\s">]+)', self.text(path))
            with self.subTest(path=path):
                self.assertEqual([], [one for one in pages if one not in linked])

    def test_the_share_of_a_resistance_can_go_under_its_figure_which_stays_whole(self):
        self.store(totals={'res_in_percent': 1024}, sheet_totals={'res_in_percent': 1024})
        self.assertRegex(self.page(), r'<td class="wakfu-with-share">\s*<span>1,024</span>\s*'
                                      r'<span class="wakfu-percent-of">\(\d+%\)</span>')
        with open(finders.find('chardata/wakfu-solution.css'), encoding='utf-8') as sheet:
            rules = sheet.read()
        self.assertRegex(rules, r'\.wakfu-with-share \{\s*white-space: normal;')
        self.assertRegex(rules, r'\.wakfu-with-share span \{[^}]*white-space: nowrap;')

    def test_the_stats_of_a_turn_are_folded_until_the_player_types_one(self):
        path = self.path('spells')
        for query, unfolded in (('', False), ('?s_ap=16', True)):
            with self.subTest(query=query):
                [tag] = re.findall(r'<details[^>]*wakfu-turn-stats[^>]*>', self.text(path + query))
                self.assertEqual(unfolded, ' open' in tag)
