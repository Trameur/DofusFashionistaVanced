# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A state of the set that asks for 10 AP at most counts on the spells page as the passives of
the saved deck leave those AP, whatever passives the search took."""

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


class AWakfuDeckWithOtherPassivesReadsTheStatesAgainTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.char = make_char(self.owner, level=LEVEL)

    def turn(self, searched, deck, worn=True):
        """The damage the page shows for a set searched with some passives, given a deck."""
        counts = worn and MOTIVATION not in searched
        state = ((('state', STATE), 1, 1, 1, True, GAIN if counts else {}),) if worn else ()
        set_minimal_solution(self.char, make_solution(
            self.char, item_per_slot={}, sheet_totals=dict(SHEET), passives=searched,
            specials={'epic': (INFLEXIBLE, STATE, 1, 1)} if worn else {}, states=state))
        wakfu_deck.store(self.char, wakfu_deck.Deck((), deck))
        self.char.save()
        found = re.search(r'wakfu-turn-value"?><b>([\d,]+)</b>', self.text(self.path('spells')))
        self.assertIsNotNone(found)
        return int(found.group(1).replace(',', ''))

    def test_a_deck_that_adds_an_ap_loses_the_state(self):
        self.assertEqual(self.turn((), (MOTIVATION,), worn=False), self.turn((), (MOTIVATION,)))

    def test_a_deck_that_leaves_an_ap_out_gains_the_state(self):
        bare = self.turn((MOTIVATION,), (CARNAGE,), worn=False)
        self.assertLess(bare, self.turn((MOTIVATION,), (CARNAGE,)))
        self.assertEqual(self.turn((), (CARNAGE,)), self.turn((MOTIVATION,), (CARNAGE,)))

    def test_a_deck_that_keeps_the_ap_keeps_the_state(self):
        self.assertLess(self.turn((), (CARNAGE,), worn=False), self.turn((), (CARNAGE,)))
