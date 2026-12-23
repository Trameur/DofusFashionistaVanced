# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning


class TheLaterDamageOfABestTurnTest(SimpleTestCase):

    def test_it_moves_under_the_total_as_a_whole_when_the_card_is_narrow(self):
        sheets = [(name, stylesheet(name)) for name in (
            'modern-core.css', 'modern-solution.css', 'modern-solution-parts.css', 'responsive.css')]
        total = chain_of([('html', {})], 'div', {'class': 'fm-sol-turn-total'}, ('fm-modern', 'fm-dark'))
        for width in (390, 1400):
            with self.subTest(width=width):
                self.assertEqual(['flex', 'wrap'], [(winning(sheets, total, prop, width) or [None])[0]
                                                    for prop in ('display', 'flex-wrap')])
