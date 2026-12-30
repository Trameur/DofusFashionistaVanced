# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone a setup field scrolls clear of the save bar, and a button of the bar itself does not move the page."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import parse, read_css


class TheSaveBarScrollMarginTests(SimpleTestCase):

    def test_the_margin_leaves_the_bar_out(self):
        rules = [rule for rule in parse(read_css('responsive.css')) if 'scroll-margin-bottom' in rule['declarations']]
        self.assertTrue(rules)
        for rule in rules:
            self.assertIn('max-width', rule['media'] or '')
            for selector in rule['selectors']:
                with self.subTest(selector=selector):
                    self.assertTrue(selector.endswith(':not(.setup-savebar *)'))
