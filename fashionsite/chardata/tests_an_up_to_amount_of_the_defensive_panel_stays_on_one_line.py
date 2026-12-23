# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An "up to" amount beside the defensive turn is written on one line, whatever the length of its words."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import node, stylesheet, winning

LISTS = ('best-combo-later-rows', 'best-combo-conditional-rows')


class TheAmountTests(SimpleTestCase):

    def test_an_amount_takes_the_width_of_its_words(self):
        sheets = [('spells.css', stylesheet('spells.css'))]
        for rows in LISTS:
            chain = [node('html'), node('div', element_id='best-defense'), node('ul', (rows,)), node('li'),
                     node('span', ('best-combo-damage',))]
            for prop, value in (('width', 'auto'), ('white-space', 'nowrap')):
                with self.subTest(rows=rows, prop=prop):
                    found = winning(sheets, chain, prop, 1400)
                    self.assertIsNotNone(found)
                    self.assertIn(value, found)
