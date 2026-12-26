# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
from pathlib import Path

from django.test import SimpleTestCase

STATIC = Path(__file__).resolve().parent / 'static' / 'chardata'


def _light(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = [part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4
                        for part in parts]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first, second):
    high, low = sorted((_light(first), _light(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class SwapWarningContrastTests(SimpleTestCase):

    def _colour(self, sheet, selector, name):
        rule = re.search(re.escape(selector) + r' \{([^}]*)\}', sheet).group(1)
        return re.search(r'(?<![-\w])' + name + r':\s*(#[0-9a-fA-F]{6})', rule).group(1)

    def test_errors_and_warnings_reach_the_text_ratio(self):
        for theme in ('dark', 'light'):
            sheet = (STATIC / ('solution_%stheme.css' % theme)).read_text(encoding='utf-8')
            ground = self._colour(sheet, '.item-exchange-violations', 'background-color')
            for kind in ('error', 'warning'):
                with self.subTest(theme=theme, kind=kind):
                    text = self._colour(sheet, '.item-exchange-violations-%s' % kind, 'color')
                    self.assertGreaterEqual(_contrast(text, ground), 4.5)
