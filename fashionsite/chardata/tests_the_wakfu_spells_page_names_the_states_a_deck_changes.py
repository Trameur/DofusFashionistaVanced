# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The spells page names each state of the set that the deck or the stats typed turn on or off,
with what it adds to the turn or takes from it."""

import html
import os
import re

from chardata import wakfu_deck
from chardata import wakfu_encyclopedia_data as data
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution

LEVEL = 245
#: The epic sublimation Inflexible and its state: 15 % more damage with 10 AP at most
INFLEXIBLE, STATE = 24130, 5073
GAIN = {'final_dmg_in_percent': 15, 'willpower': 10}
#: Motivation gives 1 AP to every class, Carnage none
MOTIVATION, CARNAGE = 5237, 5144
SHEET = {'ap': 10, 'mp': 5, 'wp': 6, 'dmg_fire_percent': 900, 'dmg_in_percent': 500}
MISSED = 'Not counted: its condition does not hold with these stats'


class TheWakfuSpellsPageNamesTheStatesADeckChangesTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.char = make_char(self.owner, level=LEVEL)

    def changes(self, searched, deck, query=''):
        """The text of the states the page lists for a set searched with some passives."""
        state = (('state', STATE), 1, 1, 1, True, {} if MOTIVATION in searched else GAIN)
        set_minimal_solution(self.char, make_solution(
            self.char, item_per_slot={}, sheet_totals=dict(SHEET), passives=searched,
            specials={'epic': (INFLEXIBLE, STATE, 1, 1)}, states=(state,)))
        wakfu_deck.store(self.char, wakfu_deck.Deck((), deck))
        self.char.save()
        listed = re.search(r'<ul class="[^"]*wakfu-state-changes.*?</ul>',
                           self.text(self.path('spells') + query), re.S)
        if listed is None:
            return None
        self.assertIn('/static/chardata/states/wakfu/', listed.group())
        return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', listed.group())).split())

    def test_a_state_the_deck_turns_on_is_named_with_its_gain(self):
        shown = self.changes((MOTIVATION,), (CARNAGE,))
        self.assertIn('Inflexible +15%', shown)
        self.assertIn('+10', shown)
        self.assertNotIn(MISSED, shown)

    def test_a_state_the_deck_or_a_typed_stat_turns_off_is_named_with_its_loss(self):
        for deck, query in (((MOTIVATION,), ''), ((CARNAGE,), '?s_ap=11')):
            with self.subTest(deck=deck, query=query):
                shown = self.changes((), deck, query)
                self.assertIn('Inflexible -15%', shown)
                self.assertIn(MISSED, shown)

    def test_a_state_that_gives_the_same_is_not_listed(self):
        for searched, deck, query in (((), (), ''), ((), (CARNAGE,), ''), ((), (), '?s_mp=6'),
                                      ((MOTIVATION,), (MOTIVATION,), '')):
            with self.subTest(searched=searched, deck=deck, query=query):
                self.assertIsNone(self.changes(searched, deck, query))
