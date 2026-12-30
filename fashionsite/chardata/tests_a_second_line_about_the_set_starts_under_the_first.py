# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The line about a theoretical build never shares a row with the crafting line."""
import os
import re

from django.test import SimpleTestCase

from chardata.modern_sheets import STATIC

PAIR = ('html.fm-modern .solution-item-summary > .solution-acquisition-summary'
        ' + .solution-acquisition-summary')


class ASecondLineAboutTheSetTests(SimpleTestCase):

    def test_the_second_line_is_a_block_after_the_rule_that_sets_both_inline(self):
        for name in ('modern.css', 'modern-solution.css'):
            with self.subTest(sheet=name):
                with open(os.path.join(STATIC, name), encoding='utf-8') as handle:
                    sheet = handle.read()
                self.assertRegex(sheet, re.escape(PAIR) + r'\s*\{\s*display:block;\s*\}')
