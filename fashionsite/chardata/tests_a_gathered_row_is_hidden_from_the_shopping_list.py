# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A gathered row marked hidden is not drawn in the shopping list."""

import re
from pathlib import Path

from django.test import SimpleTestCase

WORKSHOP_CSS = Path(__file__).parent / 'static' / 'chardata' / 'workshop.css'


class GatheredRowTests(SimpleTestCase):

    def test_a_hidden_row_is_taken_out_after_the_grid_rule(self):
        css = WORKSHOP_CSS.read_text(encoding='utf-8')
        grid = re.search(r'^\.ws-row \{\s*display: grid;', css, re.M)
        hidden = re.search(r'^\.ws-row\[hidden\] \{\s*display: none;', css, re.M)
        self.assertIsNotNone(grid)
        self.assertIsNotNone(hidden)
        self.assertGreater(hidden.start(), grid.start())
