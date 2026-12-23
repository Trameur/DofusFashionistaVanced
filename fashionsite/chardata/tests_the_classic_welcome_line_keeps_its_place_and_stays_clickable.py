# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'base.html')
SHEETS = ('common.css', 'common_darktheme.css', 'common_lighttheme.css', 'forms.css', 'responsive.css')


class TheClassicWelcomeLineTest(SimpleTestCase):

    def setUp(self):
        self.sheets = [(name, stylesheet(name)) for name in SHEETS]

    def value(self, ancestors, tag, attrs, prop, width):
        found = winning(self.sheets, chain_of([('html', {})] + ancestors, tag, attrs, ('fm-dark',)), prop, width)
        return found[0] if found else None

    def test_no_margin_pushes_it_out_of_the_header_row(self):
        for width in (901, 1000, 1400):
            with self.subTest(width=width):
                self.assertIn(self.value([('div', {'class': 'header-controls'})], 'div', {'class': 'login'},
                                         'margin-left', width), (None, '0', '0px'))

    def test_it_is_painted_over_the_link_of_the_character(self):
        with io.open(BASE, encoding='utf-8') as handle:
            character = re.search(r'class="char-overlay" style="[^"]*z-index:\s*(\d+)', handle.read()).group(1)
        for width in (901, 1000, 1400):
            with self.subTest(width=width):
                line = [('div', {'class': 'header-controls'})], 'div', {'class': 'login'}
                self.assertEqual('relative', self.value(*line, 'position', width))
                self.assertGreater(int(self.value(*line, 'z-index', width) or 0), int(character))
