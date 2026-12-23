# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every hub page has its own description, short enough for a result page in the five languages."""
import html as html_module
import re

from django.core.cache import cache
from django.test import TestCase

from chardata.tests_a_class_gets_its_own_gallery import _builds

PAGES = ('/', '/setup/', '/sharedbuilds/', '/sharedbuilds/eliotrope/',
         '/encyclopedia/', '/guides/', '/forgemagie/',
         '/about/', '/contact/', '/support/', '/license/')
LONGEST = 160


def _description(page):
    for tag in re.findall(r'<meta[^>]*>', page):
        if re.search(r'name="?description"?[\s>/]', tag):
            return html_module.unescape(re.search(r'content="([^"]*)"', tag).group(1)).strip()
    return None


class EachPageDescribesItselfTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        _builds(10, char_class='Eliotrope')

    def test_descriptions_are_distinct_and_fit(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            prefix = '' if language == 'en' else '/' + language
            seen = {}
            for path in PAGES:
                with self.subTest(language=language, path=path):
                    response = self.client.get(prefix + path, HTTP_ACCEPT_LANGUAGE=language)
                    self.assertEqual(200, response.status_code)
                    text = _description(response.content.decode('utf-8'))
                    self.assertTrue(text)
                    self.assertLessEqual(len(text), LONGEST, text)
                    self.assertNotIn(text, seen, 'same as %s' % seen.get(text))
                    seen[text] = path

    def test_the_four_site_pages_are_translated(self):
        for path in ('/about/', '/contact/', '/support/', '/license/'):
            texts = {_description(self.client.get(
                ('' if language == 'en' else '/' + language) + path,
                HTTP_ACCEPT_LANGUAGE=language).content.decode('utf-8'))
                for language in ('en', 'fr', 'es', 'pt', 'de')}
            self.assertEqual(5, len(texts), path)
