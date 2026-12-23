# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An item whose name is the same in English and French opens in the language of the page the reader left."""
import re

from django.test import TestCase

GELANO = '/encyclopedia/item/equipment/2469-gelano/'
SPANISH_BELT = '/encyclopedia/item/equipment/15699-cintaceo/'
LANG = re.compile(r'<html[^>]*\blang="?([a-z]{2})')


class ALinkToANameTwoLanguagesShareKeepsTheLanguageLeftTests(TestCase):

    def _lang(self, path, left=None, **extra):
        if left:
            extra['HTTP_REFERER'] = left
        response = self.client.get(path, **extra)
        self.assertEqual(200, response.status_code)
        return LANG.search(response.content.decode('utf-8')).group(1)

    def test_a_french_build_page_leads_to_the_french_item(self):
        self.assertEqual('fr', self._lang(GELANO, 'http://testserver/fr/solution/4/'))

    def test_another_site_and_no_page_left_keep_english(self):
        self.assertEqual('en', self._lang(GELANO))
        self.assertEqual('en', self._lang(GELANO, 'https://example.org/fr/'))

    def test_an_address_that_names_its_language_ignores_the_page_left(self):
        self.assertEqual('es', self._lang(SPANISH_BELT, 'http://testserver/fr/'))
