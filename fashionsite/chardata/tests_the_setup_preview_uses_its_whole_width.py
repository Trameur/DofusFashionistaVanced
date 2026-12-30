# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The weights preview of the setup page uses its whole width: never more than two columns in the atelier design, and names given more room than the fields in the classic and enhanced ones."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

GAP = 26
CLASSIC = [(name, stylesheet(name)) for name in ('forms.css', 'responsive.css', 'setup.css', 'enhanced.css')]
ATELIER = [('modern-setup.css', stylesheet('modern-setup.css'))]


class PreviewWidthTests(SimpleTestCase):

    def test_the_atelier_preview_has_one_or_two_columns(self):
        block = chain_of((('html', {}), ('body', {}), ('form', {'class': 'setup-atelier setup-new'})),
                         'div', {'id': 'setup-preview-block'}, ('fm-modern',))
        value = winning(ATELIER, block, 'grid-template-columns', 1280)[0]
        floor, share = re.match(r'repeat\(auto-fit,\s*minmax\(max\((\d+)px,\s*\(100%% - %dpx\) / (\d)\),\s*1fr\)\)$' % GAP,
                                value).groups()
        for width, columns in ((326, 1), (684, 2), (1188, 2), (1340, 2), (1900, 2)):
            with self.subTest(width=width):
                least = max(int(floor), (width - GAP) / int(share))
                self.assertEqual(columns, int((width + GAP) // (least + GAP)))

    def test_the_names_of_the_classic_and_enhanced_preview_keep_160_pixels(self):
        above = (('html', {}), ('body', {}), ('div', {'id': 'setup-preview'}))
        for classes in ((), ('fm-enhanced',)):
            for tag in ('wm-row', 'wm-head'):
                row = chain_of(above, 'div', {'class': tag}, classes)
                for width in (901, 1024, 1280, 1440):
                    with self.subTest(classes=classes, tag=tag, width=width):
                        columns = winning(CLASSIC, row, 'grid-template-columns', width)[0]
                        fixed = [int(size) for size in re.findall(r'(?<![\w,(])(\d+)px', columns)]
                        self.assertEqual(3, len(fixed))
                        self.assertGreaterEqual(342 - 16 - 3 * 6 - sum(fixed), 160)
