# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The gallery, the importer and the tools are submitted in every sitemap language, as pages that can be indexed."""
import re
from html import unescape

from django.test import TestCase

HOST = 'https://dofusfashionista.gg'
VERSIONED = ('/sharedbuilds/', '/forgemagie/', '/import/text/')
SINGLE = ('/quickstart/', '/smartbuild/', '/choose_compare_sets/', '/faq/',
          '/about/')


def _read(html, marker, attribute):
    tags = [tag for tag in re.findall(r'<(?:meta|link)[^>]*>', html) if marker in tag]
    assert len(tags) == 1, (marker, tags)
    return unescape(re.search(attribute + r'="([^"]*)"', tags[0]).group(1)).strip()


class TheSitemapListsTheToolsInEveryLanguageTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        body = cls.client_class().get('/sitemap-pages.xml').content.decode('utf-8')
        cls.submitted = re.findall(r'<loc>([^<]*)</loc>', body)

    def _expected(self):
        for language in ('/fr', '/es', '/pt'):
            for page in VERSIONED:
                for version in ('', '/dofus2', '/retro', '/touch'):
                    yield language + version + page
            for page in SINGLE:
                yield language + page

    def test_every_tool_is_submitted_once(self):
        for path in self._expected():
            self.assertEqual(1, self.submitted.count(HOST + path), path)

    def test_every_submitted_tool_is_its_own_canonical_and_indexed(self):
        for path in self._expected():
            response = self.client.get(path)
            self.assertEqual(200, response.status_code, path)
            html = response.content.decode('utf-8')
            self.assertEqual(HOST + path, _read(html, 'rel="canonical"', 'href'))
            self.assertEqual('index, follow', _read(html, 'name="robots"', 'content'))
