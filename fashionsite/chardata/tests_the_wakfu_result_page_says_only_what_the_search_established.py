# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page: what it shows of a set, and the words it uses for the search."""

import dataclasses
import html
import re
from unittest import mock

from django.urls import reverse
from django.utils import translation

from chardata import (wakfu_build_options, wakfu_deck, wakfu_search, wakfu_solution, wakfu_solution_page,
                      wakfu_solution_view, wakfu_urls)
from chardata.context_processors import DEFAULT_AD_CLIENT
from chardata.solution import set_minimal_solution
from chardata.util import shared_build_path
from chardata.wakfu_solution import CLOSEST, EDITED, IMPORTED, SEARCH
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_model import PROVEN, STEPWISE, TIME_LIMIT

BETTER_MAY_EXIST = {'open', EDITED, IMPORTED}
OPTIMAL = re.compile(r'\b(?:optimal|optimum|optimale?s?|optimaux|\u00f3ptim[oa]s?)\b', re.I)
LANGUAGES = ('', '/fr', '/es', '/pt', '/de')


class TheWakfuResultPageTests(ResultPageCase):
    def store(self, **facts):
        solution = make_solution(self.char, **facts)
        set_minimal_solution(self.char, solution)
        return solution

    def sentences(self):
        text = html.unescape(self.text())
        return [state for state, sentence in wakfu_solution_page.SEARCH_SENTENCES.items()
                if str(sentence) in text]

    def test_one_sentence_says_how_far_the_search_went(self):
        for facts, shown in (
                ({}, 'finished'),
                ({'settled': False}, 'open'),
                ({'status': TIME_LIMIT, 'settled': False}, 'open'),
                ({'status': TIME_LIMIT}, 'open'),
                ({'status': STEPWISE, 'settled': False}, 'open'),
                ({'crashed': True, 'settled': False}, 'open'),
                ({'crashed': True}, 'open'),
                ({'origin': CLOSEST, 'status': PROVEN}, CLOSEST),
                ({'origin': IMPORTED, 'status': PROVEN}, IMPORTED),
                ({'origin': EDITED, 'status': PROVEN}, EDITED)):
            with self.subTest(facts=facts):
                self.store(**facts)
                self.assertEqual([shown], self.sentences())

    def test_a_condition_another_effect_may_break_is_not_called_a_small_difference(self):
        for unsure in (True, False):
            with self.subTest(unsure=unsure):
                solution = make_solution(self.char)
                solution.order_unsure = unsure
                set_minimal_solution(self.char, solution)
                text = self.text()
                self.assertEqual(unsure, 'under a condition that another one changes' in text)
                self.assertNotIn('differ a little', text)

    def test_a_saved_deck_with_other_passives_is_said_to_count_on_the_spells_page_only(self):
        first, second = list(wakfu_sublimations.load().PASSIVES)[:2]
        for worn, deck, said in (
                ((first,), wakfu_deck.Deck(), False),
                ((first,), wakfu_deck.Deck((), (first,)), False),
                ((first,), wakfu_deck.Deck((), (second,)), True),
                ((), wakfu_deck.Deck((), (second,)), True)):
            with self.subTest(worn=worn, deck=deck):
                self.store(passives=worn)
                wakfu_deck.store(self.char, deck)
                self.assertEqual(said, 'The deck you saved on the spells page' in self.text())
        self.assertIn('The deck counts on this page only', self.text(self.path('spells')))

    def test_the_german_sheet_is_not_a_bow(self):
        self.assertNotIn('Bogen', self.text('/de' + self.path('solution')))

    def test_points_and_passive_slots_left_free_say_why(self):
        ability, (category, *_rest) = next(iter(get_structure('wakfu').aptitude_abilities.items()))
        spell = next(iter(wakfu_sublimations.load().PASSIVES))
        said = ('from the points left', 'from the free slots')
        for facts, shown in (
                ({'unspent': {category: 28}, 'passives': (spell,)}, [True, True]),
                ({'unspent': {category: 28}, 'passives': (spell,), 'origin': IMPORTED},
                 [False, False]),
                ({'unspent': {category: 28}, 'passives': (spell,), 'origin': EDITED},
                 [False, False]),
                ({'unspent': {category: 0}, 'passives': (spell,) * 3}, [False, False])):
            with self.subTest(facts=facts):
                self.store(aptitudes={ability: 2}, **facts)
                text = self.text()
                self.assertEqual(shown, [one in text for one in said])

    def test_points_left_by_hand_are_not_called_useless(self):
        ability, (category, *_rest) = next(iter(get_structure('wakfu').aptitude_abilities.items()))
        manual = 'You left these points unspent in your manual allocation.'
        for points in ({}, {ability: 1}):
            for origin in (SEARCH, CLOSEST):
                with self.subTest(points=points, origin=origin):
                    wakfu_build_options.change(self.char, aptitudes=points)
                    self.store(aptitudes=points, unspent={category: 10}, origin=origin)
                    page = self.text()
                    self.assertIn(manual, page)
                    self.assertNotIn('from the points left', page)
        wakfu_build_options.change(self.char, aptitudes=wakfu_build_options.SOLVE)
        page = self.text()
        self.assertNotIn(manual, page)
        self.assertNotIn('from the points left', page)

    def test_only_a_finished_or_closest_set_does_not_promise_a_better_one(self):
        sentences = wakfu_solution_page.SEARCH_SENTENCES
        self.assertEqual(BETTER_MAY_EXIST, {state for state, sentence in sentences.items()
                                            if 'may' in str(sentence).split()})

    def test_a_minimum_of_life_is_read_on_the_life_the_page_shows(self):
        structure = get_structure('wakfu')
        for percent, missed in ((0, ()), (-30, (('hp', 3000, 2215),)), (30, ())):
            with self.subTest(percent=percent):
                totals = {'hp': 2015, 'hp_percent': percent}
                choices = wakfu_build_options.WakfuChoices(class_id=8, minimums={'hp': 3000})
                self.assertEqual(missed, wakfu_solution.missed_minimums(
                    structure, 110, choices, totals))

    def test_the_owner_alone_gets_the_links_of_the_pages_the_site_has(self):
        def served(name, args=(), **more):
            return ('/wakfu/here/%s/' % name if name in ('wakfu:enchant', 'wakfu:spells')
                    else reverse(name, args=args, **more))

        self.char.link_shared = True
        self.char.save()
        with mock.patch.object(wakfu_solution_view, 'reverse', side_effect=served):
            mine = self.text()
            shared = self.text(shared_build_path(self.char))
        for label, name in (('Enchantment workshop', 'enchant'), ('Spells Damage', 'spells')):
            with self.subTest(name=name):
                self.assertInHTML('<a class="button-generic" href="/wakfu/here/wakfu:%s/">%s</a>'
                                  % (name, label), mine)
                self.assertNotIn('/wakfu/here/wakfu:%s/' % name, shared)
                self.assertEqual(name in {one.name for one in wakfu_urls.urlpatterns},
                                 '>%s</a>' % label in self.text())

    def test_a_missed_minimum_is_worded_whatever_the_search(self):
        for origin in (SEARCH, CLOSEST, EDITED):
            with self.subTest(origin=origin):
                self.store(origin=origin, shortfalls=(('hp', 3000, 2215),))
                text = self.text()
                self.assertEqual(1, text.count('It misses these minimums:'))
                self.assertInHTML('<b>2,215</b>', text)

    def test_a_change_without_a_set_says_which_reason_it_was(self):
        for cause, words in (
                (wakfu_search.INFEASIBLE, 'no build keeps every rule'),
                (wakfu_search.TIME, 'time ran out before a build was found'),
                (wakfu_search.CRASH, 'Something went wrong on our side')):
            with self.subTest(cause=cause), self.solving(wakfu_search.NoSet(cause)):
                response = self.client.post(self.path('remove'), {'slot': 'HEAD'})
                self.assertIn(words, self.text(response['Location']))
        wakfu_build_options.store(self.char, wakfu_build_options.WakfuChoices())
        response = self.client.post(self.path('remove'), {'slot': 'HEAD'})
        self.assertIn('One of your choices is missing', self.text(response['Location']))

    def test_a_longer_search_that_failed_does_not_say_it_found_nothing_better(self):
        self.store(settled=False)
        with self.solving(wakfu_search.NoSet(wakfu_search.CRASH)):
            response = self.client.post(self.path('continuesearch'))
        self.assertIn('Something went wrong on our side', self.text(response['Location']))

    def test_a_closest_search_without_a_set_says_which_reason_it_was(self):
        choices = wakfu_build_options.read(self.char)
        wakfu_build_options.store(self.char, dataclasses.replace(choices, minimums={'ap': 16}))
        with self.solving(wakfu_search.NoSet(wakfu_search.INFEASIBLE)):
            self.client.post(self.path('searchagain'))
        for cause, words in (
                (wakfu_search.TIME, 'was not found in the time allotted'),
                (wakfu_search.INFEASIBLE, 'Even without your minimums'),
                (wakfu_search.CRASH, 'Something went wrong on our side')):
            with self.subTest(cause=cause), mock.patch.object(
                    wakfu_search, 'closest', side_effect=wakfu_search.NoSet(cause)):
                response = self.client.post(self.path('closestset'))
                self.assertIn(words, self.text(response['Location']))

    def test_the_page_links_no_dofus_page_of_the_build(self):
        self.store()
        page = self.text()
        self.assertNotIn('proj_info', page)
        links = re.findall(r'(?:href|action)="?([^\s">]*/%d/)' % self.char.id, page)
        self.assertTrue(links)
        self.assertEqual([], [link for link in links if '/wakfu/' not in link])

    def test_no_page_of_a_search_says_optimal(self):
        for language in LANGUAGES:
            for facts in ({}, {'status': TIME_LIMIT, 'settled': False}, {'origin': EDITED},
                          {'origin': CLOSEST, 'shortfalls': (('ap', 12, 9),)}):
                with self.subTest(language=language, facts=facts):
                    self.store(**facts)
                    page = self.text(language + self.path('solution'))
                    main = page[page.index('wakfu-solution'):]
                    self.assertIsNone(OPTIMAL.search(main[:main.index('wakfu-credits')]))

    def test_no_text_of_the_views_says_optimal(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with translation.override(language):
                for note in (*wakfu_solution_view.NOTES.values(),
                             *wakfu_solution_page.SEARCH_SENTENCES.values()):
                    self.assertIsNone(OPTIMAL.search(str(note)))

    def test_the_continue_button_leaves_once_nothing_is_left_to_search(self):
        for facts, offered in (({}, False), ({'settled': False}, True),
                               ({'status': TIME_LIMIT}, True), ({'origin': CLOSEST}, False),
                               ({'origin': EDITED}, False)):
            with self.subTest(facts=facts):
                self.store(**facts)
                self.assertEqual(offered, 'continuesearch' in self.text())

    def test_every_piece_is_shown_in_its_slot_with_its_level(self):
        text = html.unescape(self.text())
        structure = get_structure('wakfu')
        for position, ident in self.stored.item_per_slot.items():
            card = text[text.index('id="slot-%s"' % position):].split('</article>')[0]
            self.assertIn(structure.get_item_by_id(ident).name, card)
            self.assertIn('Level %d' % structure.get_item_by_id(ident).level, card)

    def test_an_empty_slot_offers_to_add_a_piece(self):
        text = self.text()
        card = text[text.index('id="slot-LEGS"'):].split('</article>')[0]
        self.assertIn('/wakfu/itemadd/%d/?slot=LEGS' % self.char.id, card)

    def test_a_piece_the_game_removed_is_named_as_gone_and_breaks_nothing(self):
        self.store(item_per_slot={'HEAD': 999999999})
        text = self.text()
        card = text[text.index('id="slot-HEAD"'):].split('</article>')[0]
        self.assertIn('no longer in the game data', card)

    def test_a_mastery_of_one_element_holds_the_part_every_element_gets(self):
        built = wakfu_solution_page.build(get_structure('wakfu'), self.stored, 'en')
        rows = {row['key']: row for group in built['stat_groups'] for row in group['rows']}
        self.assertEqual((200, 250), (rows['dmg_fire_percent']['sheet'],
                                      rows['dmg_fire_percent']['fight']))
        self.assertEqual(100, rows['res_fire_percent']['fight'])
        self.assertNotIn('dmg_in_percent', rows)

    def test_a_game_line_shows_no_markup_of_the_client(self):
        block = wakfu_solution_page.wakfu_sublimations.load()
        states = tuple((('state', ident), 1, 1, 0, False, {}) for ident in sorted(block.STATES))
        built = wakfu_solution_page.build(
            get_structure('wakfu'), make_solution(self.char, states=states), 'en')
        lines = [line for one in built['states'] for line in one['lines']]
        self.assertGreater(len(lines), 100)
        self.assertEqual([], [line for line in lines if re.search(r'</?\w+[^<>]*>|&\w+;', line)])

    def test_a_sublimation_with_a_line_the_solver_ignores_is_listed_as_not_counted(self):
        chaos = 7878
        built = wakfu_solution_page.build(get_structure('wakfu'), make_solution(
            self.char, states=((('state', chaos), 1, 1, 0, False, {}),)), 'en')
        [state] = built['states']
        self.assertTrue(any('masteries are set to 0' in line for line in state['lines']))
        self.assertTrue(state['uncounted'])
        self.assertEqual([state['name']], built['left_out']['sources'])

    def test_the_page_credits_ankama_and_its_sources(self):
        text = self.text()
        for words in ('MethodWakfu', 'WakForge', 'wakautosolver', "Ankama"):
            self.assertIn(words, text)

    def test_the_page_carries_no_ad_code(self):
        for path in (self.path('solution'), self.path('itemexchange') + '?slot=HEAD'):
            text = self.text(path)
            for marker in ('adsbygoogle', 'googlesyndication', DEFAULT_AD_CLIENT):
                with self.subTest(path=path, marker=marker):
                    self.assertNotIn(marker, text)

    def test_the_lines_of_a_page_read_the_effects_table_once(self):
        lines = wakfu_solution_page.Lines(
            type('Source', (), {'conn': _Counted(), 'language': 'en'})(),
            [('ITEM_EQUIP', 1), ('STATE', 2), ('SPELL', 3)])
        self.assertEqual({}, dict(lines.effects))
        self.assertEqual({}, dict(lines.effects))
        self.assertEqual(1, lines.source.conn.reads)


class _Counted:
    reads = 0

    def execute(self, _sql, _values):
        self.reads += 1
        return self

    def fetchall(self):
        return []
