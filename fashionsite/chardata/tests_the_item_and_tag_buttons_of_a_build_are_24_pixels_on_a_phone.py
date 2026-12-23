# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone, the small buttons of a build page take a finger."""

import os
import re

from django.test import SimpleTestCase

STYLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'responsive.css')


class PhoneButtonTests(SimpleTestCase):

    def setUp(self):
        with open(STYLES, encoding='utf-8') as handle:
            self.css = handle.read()

    def test_the_tag_button_is_24_pixels_in_the_three_designs(self):
        rule = re.search(r'([^{}]*fm-modern \.build-tag-remove) \{([^}]*)\}', self.css)
        self.assertEqual(3, rule.group(1).count('.build-tag-remove'))
        self.assertIn('min-width: 24px; min-height: 24px', rule.group(2))

    def test_the_classic_item_icons_pad_their_16_pixels_up_to_24(self):
        self.assertRegex(self.css, r'\.solution-item-icons \.solution-item-button '
                                   r'\{ padding: 4px; box-sizing: content-box; \}')
