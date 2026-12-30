# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The line that says where a piece comes from wraps instead of leaving its card."""
import re
from pathlib import Path

from django.test import SimpleTestCase

SHEET = Path(__file__).parent / 'static' / 'chardata' / 'solution.css'


class OriginLineTests(SimpleTestCase):

    def test_the_line_may_wrap_and_is_never_wider_than_the_card(self):
        rule, = re.findall(r'(?m)^\.solution-item-source\s*\{([^}]*)\}', SHEET.read_text('utf-8'))
        self.assertNotIn('nowrap', rule)
        self.assertRegex(rule, r'max-width:\s*100%')
