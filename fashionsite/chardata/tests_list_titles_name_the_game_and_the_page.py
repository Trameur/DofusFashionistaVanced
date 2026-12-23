# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""List titles name a version that is not the main one, and a further page of a list does not repeat the first one's title."""
import re
from html import unescape

from django.test import TestCase

from chardata.tests_a_class_gets_its_own_gallery import _builds

LANGUAGES = ('', '/fr', '/es', '/pt', '/de')
LISTS = ('/encyclopedia/', '/encyclopedia/sets/', '/encyclopedia/monsters/')


def _read(html, marker, attribute):
    tags = [tag for tag in re.findall(r'<(?:meta|link)[^>]*>', html) if marker in tag]
    assert len(tags) == 1, (marker, tags)
    return unescape(re.search(attribute + r'="([^"]*)"', tags[0]).group(1)).strip()


def _head(html):
    title = unescape(re.search(r'<title>(.*?)</title>', html, re.S).group(1)).strip()
    return title, _read(html, 'name="description"', 'content')


class ListTitlesNameTheGameAndThePageTests(TestCase):

    def _get(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return _head(response.content.decode('utf-8'))

    def test_the_main_version_carries_no_suffix(self):
        _builds(2)
        for language in LANGUAGES:
            for page in ('/encyclopedia/sets/', '/encyclopedia/monsters/',
                         '/forgemagie/', '/sharedbuilds/cra/'):
                self.assertNotIn('(Dofus', self._get(language + page)[0])

    def test_another_version_names_only_itself(self):
        for page in ('/encyclopedia/sets/', '/encyclopedia/monsters/',
                     '/forgemagie/'):
            title = self._get('/retro' + page)[0]
            self.assertIn('(Dofus Retro)', title)
            self.assertNotIn('Dofus 3', title)

    def test_the_second_page_of_a_list_says_so(self):
        for language in LANGUAGES:
            for page in LISTS:
                first = self._get(language + page)
                second = self._get(language + page + '?page=2')
                self.assertNotEqual(first[0], second[0], language + page)
                self.assertNotEqual(first[1], second[1], language + page)
                self.assertRegex(second[0], r' - \w+ 2 ')

    def test_the_second_page_of_the_gallery_says_so(self):
        _builds(60)
        first = self._get('/sharedbuilds/')
        second = self._get('/sharedbuilds/?page=2')
        self.assertNotIn('Page', first[0])
        self.assertIn(' - Page 2 ', second[0])
        self.assertTrue(second[1].startswith('Page 2. '), second[1])
