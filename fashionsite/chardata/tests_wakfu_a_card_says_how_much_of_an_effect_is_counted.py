# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A card of the encyclopedia carries a mark when the page behind it says something is left out."""
import collections
import html
import os

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_counted
from chardata import wakfu_encyclopedia_data as data
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_invented_sublimations import block, state, use_block
from fashionistapulp import wakfu_sublimations

SCROLL, STATE = 10, 30
LINE = ('dmg_in_percent', 5, 0, ())
CHAOS, LEGWHAT, STASIFICATION, THEORY_OF_MATTER = 7878, 1348, 5450, 6000
REFLECTING_RING, TERRESTRIAL_PLATE = 12195, 27298
CUNNING_FANG, ARTFUL_LOCKER = 6278, 7096

Line = collections.namedtuple('Line', 'text')


class ALineWithoutANumberIsReadTests(SimpleTestCase):
    def test_a_line_of_words_nothing_is_held_for_makes_it_a_part(self):
        lines = ['20% Block', 'When it changes:', 'Converts Block into Critical Hit']
        self.assertEqual('part', wakfu_counted.counted(state([LINE]), lines))
        self.assertEqual('full', wakfu_counted.counted(state([LINE]), lines[:2]))

    def test_the_most_a_conversion_gives_is_not_a_line_left_out(self):
        entry = state(conversions=[('tackle', 'melee_dmg', 0.5, 0, 1, (), 2)])
        self.assertEqual('full', wakfu_counted.counted(
            entry, ['1 Melee Mastery for 2 Lock', 'Max: 200% of level (490)']))

    def test_an_effect_that_changes_from_turn_to_turn_says_so(self):
        held = block(states={STATE: dict(state([LINE]), first_turn=True)},
                     sublimations={SCROLL: (STATE, 1, 'normal', ())})
        held.UNRECORDED_SCROLLS = ()
        use_block(self, held)
        self.assertEqual(['The totals count this effect as on the first turn only.'],
                         wakfu_counted.state_notes(STATE, [Line('5 mastery per turn')]))


class TheCardsOfTheGameTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()) or wakfu_sublimations.load() is None:
            self.skipTest('no Wakfu database or block built; run update_data_wakfu.py')
        self.held = catalogue_data.catalogue('en')

    def page(self, path):
        with wakfu_flag(True):
            response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return html.unescape(response.content.decode('utf-8'))

    def marks(self, path, name):
        """The marks of the cards of a list whose name is the one given."""
        cards = self.page(path).split('<div class="encyclopedia-card brown-box">')[1:]
        found = [one for one in cards if name in one]
        self.assertTrue(found, path)
        return [one.split('</span>')[0].split('>')[1]
                for one in found[0].split('wakfu-chip-counted"')[1:]]

    def test_the_lists_mark_what_the_page_of_the_effect_says(self):
        for route, ident, held, marks in (
                ('sublimations', CHAOS, self.held.sublimations_by_id,
                 ['Counted in part', 'Never proposed by the optimizer']),
                ('sublimations', STASIFICATION, self.held.sublimations_by_id,
                 ['Counted for the first turn']),
                ('sublimations', THEORY_OF_MATTER, self.held.sublimations_by_id, []),
                ('states', LEGWHAT, self.held.states_by_id, ['Not counted in builds'])):
            name = held[ident].name
            self.assertEqual(marks, self.marks(
                '/wakfu/encyclopedia/%s/?q=%s' % (route, name), name), name)

    def test_a_piece_with_an_effect_left_out_is_counted_in_part(self):
        for ident in (REFLECTING_RING, TERRESTRIAL_PLATE):
            name = data.index('en').by_id[ident].name
            self.assertEqual(['Counted in part'], self.marks(
                '/wakfu/encyclopedia/?q=%s' % name, name), name)

    def test_the_page_of_the_ring_that_reflects_names_the_line(self):
        page = self.page('/wakfu/encyclopedia/item/equipment/%d-x/' % REFLECTING_RING)
        page = ' '.join(page.replace('<br/>', '<br>').split()).replace('> <br>', '><br>')
        self.assertIn('<b>Reflects 10% of damage</b><br>The optimizer and the totals of a build'
                      ' do not count this effect.', page)

    def test_every_line_for_a_fight_that_no_stat_holds_is_said(self):
        idx = data.index('en')
        ids = [one.id for one in idx.items]
        for start in range(0, len(ids), 500):
            for ident, lines in data.card_lines(ids[start:start + 500], 'en').items():
                if any(line.text.startswith('Reflects') for line in lines):
                    self.assertTrue(wakfu_counted.item_marks(ident, 'en'), ident)

    def test_two_passives_are_read_as_their_text_is_counted(self):
        from chardata import wakfu_spells_data as spells
        passives, idx = wakfu_sublimations.load().PASSIVES, spells.index('en')
        self.assertEqual({CUNNING_FANG: 'part', ARTFUL_LOCKER: 'full'}, {
            ident: wakfu_counted.counted(passives[ident], idx.spells[ident].lines)
            for ident in (CUNNING_FANG, ARTFUL_LOCKER)})

    def test_an_effect_counted_once_is_not_also_left_out(self):
        self.assertEqual([], wakfu_sublimations.load().STATES[THEORY_OF_MATTER]['uncounted'])
