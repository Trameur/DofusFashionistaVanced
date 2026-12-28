# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a wide page the gallery state of a build and the button that changes it are apart in every design."""
import os
import re

from django.test import SimpleTestCase

from chardata.modern_sheets import STATIC

STATE = '.load-project-line .visibility-state'


class TheGalleryStateKeepsAGapTests(SimpleTestCase):

    def wide_rules(self, sheet, narrowest):
        with open(os.path.join(STATIC, sheet), encoding='utf-8') as source:
            css = source.read()
        blocks = re.findall(r'@media \(min-width: ?%dpx\) ?\{(.*?\})\s*\}' % narrowest, css, re.S)
        return [selectors for block in blocks
                for selectors, body in re.findall(r'([^{}]+)\{([^{}]*)\}', block)
                if re.search(r'margin-right: ?6px', body)]

    def test_each_design_has_the_gap_where_the_row_is_a_table_row(self):
        for sheet, narrowest, design in (
                ('forms.css', 768, 'html:not(.fm-modern, .fm-enhanced)'),
                ('forms.css', 768, 'html.fm-enhanced'),
                ('modern-rest.css', 1024, 'html.fm-modern'),
                ('modern-gallery.css', 1024, 'html.fm-modern')):
            with self.subTest(sheet=sheet, design=design):
                self.assertTrue(any('%s %s' % (design, STATE) in rule
                                    for rule in self.wide_rules(sheet, narrowest)))
