# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the enhanced comparison narrows its cells, so the difference column stays inside the tables."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('solution.css', 'responsive.css', 'enhanced.css', 'compare.css')]
ANCESTORS = (('html', {}), ('body', {}), ('div', {'class': 'compare-page'}),
             ('table', {'class': 'solution-stat-table'}), ('tbody', {}), ('tr', {}))


class ComparisonCellTests(SimpleTestCase):

    def cell(self, prop, width, tag='td'):
        return winning(SHEETS, chain_of(ANCESTORS, tag, {}, ['fm-enhanced']), prop, width)

    def test_the_cells_are_narrower_on_a_phone_only(self):
        for tag in ('td', 'th'):
            with self.subTest(tag=tag):
                self.assertEqual('3px 1px 3px 3px', self.cell('padding', 390, tag)[0])
                self.assertEqual('13px', self.cell('font-size', 390, tag)[0])
                self.assertNotEqual('3px 1px 3px 3px', (self.cell('padding', 1280, tag) or [None])[0])
