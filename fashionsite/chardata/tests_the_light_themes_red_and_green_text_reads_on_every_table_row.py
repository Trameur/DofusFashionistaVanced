# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The green and red of a difference reach 4.5 to 1 on the rows they stand on, in both themes and all three designs."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import contrast, declared, stylesheet

# The darkest row each design draws under a difference, as a browser composes it
LIGHT_ROWS = {'classic': (202, 204, 167), 'enhanced': (224, 214, 192), 'atelier': (238, 228, 205)}


def _channels(value):
    digits = value.lstrip('#')
    digits = digits if len(digits) == 6 else ''.join(each * 2 for each in digits)
    return tuple(int(digits[index:index + 2], 16) for index in (0, 2, 4))


def _colour(theme, name):
    return _channels(declared(stylesheet('forms_%stheme.css' % theme), name, 'color')[0])


class TheDifferenceColourTests(SimpleTestCase):

    def test_both_colours_reach_the_text_contrast_on_the_light_rows(self):
        for name in ('.red-text', '.green-text'):
            for design, row in LIGHT_ROWS.items():
                with self.subTest(colour=name, design=design):
                    self.assertGreaterEqual(contrast(_colour('light', name), row), 4.5)

    def test_the_classic_row_is_the_one_its_light_sheet_paints(self):
        painted = declared(stylesheet('solution_lighttheme.css'), '.solution-stat-summary-line:nth-child(odd)',
                           'background-color')
        self.assertEqual(LIGHT_ROWS['classic'], _channels(painted[0]))

    def test_the_dark_theme_keeps_its_own_pair(self):
        self.assertEqual([(255, 112, 112), (94, 255, 94)], [_colour('dark', name) for name in ('.red-text', '.green-text')])
