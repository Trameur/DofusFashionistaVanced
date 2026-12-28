# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On the result page's stat editor, the add row wraps inside its card and a four digit malus fits its box."""
from pathlib import Path

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet

PAGE = Path(__file__).parent / 'templates' / 'chardata' / 'solution.html'


class TheEditRowsInANarrowCardTests(SimpleTestCase):

    def test_the_add_row_wraps(self):
        source = PAGE.read_text(encoding='utf-8')
        style = source.split("<div class='sol-stat-add-row' style='", 1)[1].split("'", 1)[0]
        self.assertIn('flex-wrap:wrap', style)

    def test_the_enhanced_number_boxes_leave_room_for_four_digits_and_a_sign(self):
        sheet = stylesheet('solution_overrides.css')
        for row in ('sol-stat-edit-row', 'sol-stat-add-row'):
            with self.subTest(row=row):
                box = 'html.fm-enhanced .%s > input[type="number"]' % row
                width, padding = (declared(sheet, box, name)[0] for name in ('width', 'padding'))
                self.assertGreaterEqual(int(width.replace('px', '')) - 2 * int(padding.split()[1].replace('px', '')), 52)
