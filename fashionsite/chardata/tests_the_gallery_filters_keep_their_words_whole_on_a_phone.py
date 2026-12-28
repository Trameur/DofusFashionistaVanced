# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the build type filters of the gallery stand in two columns and break no word that fits."""

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('responsive.css', 'sharedbuilds.css')]
TABLE = [('html', {}), ('div', {'class': 'filters-section'})]
BOXES = {'class': 'build-boxes-section'}
CELL = TABLE + [('table', BOXES), ('tbody', {}), ('tr', {})]
CLASSIC_AND_ENHANCED = (['fm-light'], ['fm-dark'], ['fm-enhanced', 'fm-light'], ['fm-enhanced', 'fm-dark'])


class TheGalleryFiltersTests(SimpleTestCase):

    def value(self, chain, name, width):
        found = winning(SHEETS, chain, name, width)
        return found and found[0]

    def test_a_cell_breaks_a_word_only_when_it_cannot_fit(self):
        for classes in CLASSIC_AND_ENHANCED:
            cell = chain_of(CELL, 'td', {'class': 'build-boxes-column'}, classes)
            for width in (320, 390, 600):
                with self.subTest(classes=classes, width=width):
                    self.assertEqual('normal', self.value(cell, 'word-break', width))
                    self.assertEqual('break-word', self.value(cell, 'overflow-wrap', width))

    def test_the_groups_stand_in_two_columns_under_their_titles(self):
        for classes in CLASSIC_AND_ENHANCED:
            with self.subTest(classes=classes):
                table = chain_of(TABLE, 'table', BOXES, classes)
                self.assertEqual('grid', self.value(table, 'display', 390))
                self.assertEqual('repeat(2, minmax(0, 1fr))', self.value(table, 'grid-template-columns', 390))
                self.assertNotEqual('grid', self.value(table, 'display', 601))
                orders = [self.value(chain_of(CELL, 'td', {'id': 'filter-checkboxes-column-%d' % column},
                                              classes), 'order', 390) for column in range(4)]
                self.assertEqual(['1', '1', '3', '3'], orders)
