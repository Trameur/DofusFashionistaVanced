# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The level and element dots of a spell card sit under its text, in the two older designs."""

import os
import re

from django.test import SimpleTestCase

STYLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'spells.css')


class SpellCardHeaderTests(SimpleTestCase):

    def test_a_header_with_dots_reserves_their_height(self):
        with open(STYLES, encoding='utf-8') as handle:
            css = handle.read()
        rule = re.search(r'\.header-cell:has\(\.circle-container\),\s*'
                         r'html:not\(\.fm-modern, \.fm-enhanced\) \.header-cell:has\(\.select-stack\),\s*'
                         r'html\.fm-enhanced \.header-cell:has\(\.select-stack\) \{([^}]*)\}', css)
        self.assertGreaterEqual(int(re.search(r'padding-bottom: (\d+)px', rule.group(1)).group(1)), 28)
