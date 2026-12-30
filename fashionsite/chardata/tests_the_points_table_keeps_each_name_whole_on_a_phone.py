# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the picture and the last column of the points table leave their width to the names."""
import re
from pathlib import Path

from django.test import SimpleTestCase

SHEET = Path(__file__).parent / 'static' / 'chardata' / 'responsive.css'


class PointsTableTests(SimpleTestCase):

    def test_the_narrow_columns_have_a_width_of_their_own(self):
        text = SHEET.read_text('utf-8')
        for column in ('first-child', r'nth-child\(2\)', 'last-child'):
            with self.subTest(column=column):
                self.assertRegex(text, r'\.register-stat tr > :%s \{\s*width: \d+(px|%%);' % column)
