# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A reader whose browser picks the language on an unprefixed address keeps the same page when they change version."""
import re

from django.test import TestCase


class TheSwitcherKeepsThePageTests(TestCase):

    def _hrefs(self, path, language):
        page = self.client.get(path, headers={'accept-language': language}).content.decode()
        return [re.search(r'href="?([^"\s>]+)', tag).group(1)
                for tag in re.findall(r'<a [^>]*version-link[^>]*>', page)]

    def test_an_unprefixed_page_links_to_the_same_page_of_the_other_versions(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            for page in ('/setup/', '/sharedbuilds/', '/encyclopedia/sets/'):
                with self.subTest(language=language, page=page):
                    hrefs = self._hrefs('/retro' + page, language)
                    self.assertIn(page, hrefs)
                    self.assertIn('/touch' + page, hrefs)

    def test_a_page_one_version_lacks_still_falls_back_in_french(self):
        hrefs = self._hrefs('/encyclopedia/most-used/', 'fr')
        self.assertIn('/touch/encyclopedia/', hrefs)
        self.assertNotIn('/touch/encyclopedia/most-used/', hrefs)
