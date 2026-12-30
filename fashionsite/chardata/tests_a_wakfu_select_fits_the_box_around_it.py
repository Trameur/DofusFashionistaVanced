# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The selects of the Wakfu tools and filters keep to their box and show their first choice."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet

WIDE = '(min-width: 981px)'
GAP, COLUMNS, READABLE = 10, 6, 170


class WakfuSelectWidthTests(SimpleTestCase):

    def test_a_form_of_the_tools_is_never_wider_than_its_group(self):
        self.assertEqual(('100%', False), declared(
            stylesheet('wakfu-solution.css'), '.wakfu-tool-group > form', 'max-width'))

    def test_a_filter_column_is_never_narrower_than_its_longest_first_choice(self):
        columns = declared(stylesheet('wakfu-encyclopedia.css'), '.encyclopedia-filter-grid',
                           'grid-template-columns', WIDE)[0]
        found = re.fullmatch(r'repeat\(auto-fill, minmax\(max\((\d+)px, '
                             r'\(100% - (\d+)px\) / (\d+)\), 1fr\)\)', columns)
        self.assertIsNotNone(found, columns)
        least, gaps, most = map(int, found.groups())
        self.assertGreaterEqual(least, READABLE)
        self.assertEqual(COLUMNS, most)
        self.assertGreaterEqual(gaps, GAP * (COLUMNS - 1))
