# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A card whose damage lands on one kind of hit only says "No damage" under the other heading."""
from unittest import mock

from django.test import TestCase

from chardata import tests_a_card_that_cannot_crit_keeps_saying_so_after_a_refresh as page

REKOP = 'Rekop'
NOTE = "<span class='no-crit-note'>No damage</span>"

_STATE = 'title: html(cell.critTitle),'
_PRINT = 'console.log(JSON.stringify(drawn));'
_DRIVER = page._DRIVER.replace(_STATE, _STATE + '\n      normal: html(cell.nonCrit),').replace(
    _PRINT, """spellDigests.forEach(function (spell) {
  var plain = spell.non_crit_dams;
  spell.non_crit_dams = spell.crit_dams;
  spell.crit_dams = plain;
});
recalculateDamages();
drawn.swapped = state();
""" + _PRINT)


class TheEmptyHitSaysSoTests(TestCase):

    _build = page.TheNoCritBlockStaysTests._build
    _page = page.TheNoCritBlockStaysTests._drawn

    def _drawn(self, version, char_class):
        with mock.patch.object(page, '_DRIVER', _DRIVER):
            return self._page(version, char_class)

    def _noted(self, cards, side):
        return {name for name, card in cards.items() if NOTE in card[side]}

    def test_rekop_says_its_normal_hit_deals_nothing_and_no_other_card_does(self):
        drawn = self._drawn('retro', 'Ecaflip')
        for moment in ('refreshed', 'again'):
            self.assertEqual({REKOP}, self._noted(drawn[moment], 'normal'))
            self.assertEqual(set(), self._noted(drawn[moment], 'crit'))
        self.assertIn(REKOP, self._noted(drawn['swapped'], 'crit'))
        self.assertNotIn(REKOP, self._noted(drawn['swapped'], 'normal'))

    def test_spells_that_land_on_both_hits_or_never_crit_keep_their_cards(self):
        drawn = self._drawn('dofus3', 'Sram')
        for side in ('normal', 'crit'):
            self.assertEqual(set(), self._noted(drawn['again'], side))
