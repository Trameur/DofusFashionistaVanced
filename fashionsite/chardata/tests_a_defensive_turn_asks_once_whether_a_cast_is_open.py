# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search of a defensive turn asks once, for each cast and each thing standing, whether the cast is open."""
import collections
from unittest import mock

from django.test import SimpleTestCase

from chardata import defense_turn
from fashionistapulp.structure import set_current_game_version

STATS = {'str': 300, 'int': 600, 'cha': 300, 'agi': 300, 'pow': 100, 'heals': 40, 'hp': 4000, 'ch': 20}


class ASearchAsksOnceTests(SimpleTestCase):

    def test_no_cast_is_asked_twice_for_the_same_standing(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        true_allows, true_search = defense_turn.Tally.allows, defense_turn._search
        asked, searches, inside = collections.Counter(), [], []

        def allows(tally, spell, held):
            if inside:
                asked[len(searches), spell.name, held] += 1
            return true_allows(tally, spell, held)

        def search(*args):
            searches.append(True)
            inside.append(True)
            try:
                return true_search(*args)
            finally:
                inside.pop()

        for char_class in ('Ouginak', 'Eniripsa'):
            with self.subTest(char_class=char_class), \
                    mock.patch.object(defense_turn.Tally, 'allows', allows), \
                    mock.patch.object(defense_turn, '_search', search):
                asked.clear()
                turn = defense_turn.best_defensive_turn(STATS, char_class, 200, 'dofus3', 9)
                self.assertTrue(turn['casts'])
                self.assertTrue(asked)
                self.assertEqual(1, max(asked.values()))
