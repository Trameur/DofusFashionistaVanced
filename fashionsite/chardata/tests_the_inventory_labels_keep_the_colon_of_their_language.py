# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The labels of the inventory page carry the colon as their language writes it."""
import os

from django.test import SimpleTestCase

from chardata.inventory_view import LOCALIZED_UI

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'inventory.html')


class TheInventoryLabelsKeepTheirColonTests(SimpleTestCase):

    def test_the_page_adds_no_colon_of_its_own(self):
        with open(PAGE, encoding='utf-8') as handle:
            self.assertNotRegex(handle.read(), r'\{\{ t\.\w+ \}\}\s*:')

    def test_only_french_puts_a_space_before_it(self):
        for language, texts in LOCALIZED_UI.items():
            for key in ('custom_rolls', 'ocr_lang'):
                with self.subTest(language=language, key=key):
                    self.assertRegex(texts[key], r'\S[ \u00a0]:$' if language == 'fr' else r'[^\s:]:$')
