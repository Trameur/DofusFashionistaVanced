# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Quick start and compare exist once per version: each copy names its own."""
import re
from html import unescape

from django.test import TestCase

PAGES = ('/quickstart/', '/choose_compare_sets/')
LANGUAGES = ('', '/fr', '/es', '/pt', '/de')
VERSIONS = {'': '', '/beta': 'Dofus 3 Beta', '/dofus2': 'Dofus 2',
            '/retro': 'Dofus Retro', '/touch': 'Dofus Touch'}


def _read(html, marker, attribute):
    tags = [tag for tag in re.findall(r'<(?:meta|link)[^>]*>', html) if marker in tag]
    assert len(tags) == 1, (marker, tags)
    return unescape(re.search(attribute + r'="([^"]*)"', tags[0]).group(1)).strip()


def _head(html):
    title = unescape(re.search(r'<title>(.*?)</title>', html, re.S).group(1)).strip()
    return title, _read(html, 'name="description"', 'content')


class QuickStartAndCompareNameTheirVersionTests(TestCase):

    def test_no_two_versions_share_a_title_or_a_description(self):
        for page in PAGES:
            for language in LANGUAGES:
                titles, descriptions = set(), set()
                for version, label in VERSIONS.items():
                    path = language + version + page
                    response = self.client.get(path)
                    self.assertEqual(200, response.status_code, path)
                    title, description = _head(response.content.decode('utf-8'))
                    titles.add(title)
                    descriptions.add(description)
                    if label:
                        self.assertIn('(%s)' % label, title, path)
                        self.assertTrue(description.startswith(label + '. '), path)
                self.assertEqual(len(VERSIONS), len(titles), language + page)
                self.assertEqual(len(VERSIONS), len(descriptions), language + page)
