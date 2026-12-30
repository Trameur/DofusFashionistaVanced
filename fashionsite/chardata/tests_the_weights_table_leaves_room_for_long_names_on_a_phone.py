# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the weights table of the classic and enhanced designs gives its names the room its fields do not need."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('forms.css', 'responsive.css', 'enhanced.css')]
ROW = {'class': 'wm-row weight-stat-line wm-member'}


class WeightsTableTests(SimpleTestCase):

    def test_the_fields_and_the_indent_shrink_on_a_phone_only(self):
        for html_classes in ([], ['fm-enhanced']):
            row = chain_of((('html', {}), ('body', {})), 'div', ROW, html_classes)
            name = chain_of((('html', {}), ('body', {}), ('div', ROW)), 'span', {'class': 'wm-name'}, html_classes)
            with self.subTest(html_classes=html_classes):
                columns = winning(SHEETS, row, 'grid-template-columns', 390)[0]
                self.assertLessEqual(sum(int(size) for size in re.findall(r'(\d+)px', columns)), 150)
                self.assertEqual('4px', winning(SHEETS, name, 'padding-left', 390)[0])
                self.assertEqual('18px', winning(SHEETS, name, 'padding-left', 1280)[0])
