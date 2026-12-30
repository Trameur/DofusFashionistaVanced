# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Changing language in the gallery keeps the search; canonical and hreflang do not carry it."""
import html
import re
from unittest import mock

from django.test import TestCase

LANGUAGES = {'en': '', 'fr': '/fr', 'es': '/es', 'pt': '/pt', 'de': '/de'}
_FLAG = re.compile(r'<a\b[^>]*flag-btn[^>]*>')
_LINK = re.compile(r'<link\b[^>]*rel="?(?:canonical|alternate)[^>]*>')


def _attribute(tag, name):
    found = re.search(r'(?<![\w-])%s="?([^"\s>]+)' % name, tag)
    return html.unescape(found.group(1)) if found else None


class GalleryLanguageLinksTests(TestCase):

    def _page(self, address):
        response = self.client.get(address)
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')

    def test_the_link_and_the_form_destination_carry_the_query(self):
        query = '?search=feu+%26+%C3%A9lan&min_level=100'
        for path in ('/sharedbuilds/', '/touch/sharedbuilds/', '/sharedbuilds/iop/'):
            with mock.patch('chardata.shared_builds_view.class_build_counts',
                            return_value={'Iop': 1}):
                page = self._page('/fr' + path + query)
            flags = _FLAG.findall(page)
            wanted = {prefix + path + query for language, prefix in LANGUAGES.items()
                      if language != 'fr'}
            with self.subTest(path=path):
                self.assertEqual(wanted, {_attribute(flag, 'href') for flag in flags})
                self.assertEqual(wanted, {_attribute(flag, 'data-next') for flag in flags})

    def test_canonical_and_hreflang_stay_without_the_query(self):
        for query in ('?search=feu', '?order_by=recent', '?utm_source=x'):
            links = _LINK.findall(self._page('/fr/sharedbuilds/' + query))
            with self.subTest(query=query):
                self.assertTrue(links)
                for link in links:
                    self.assertNotIn('?', _attribute(link, 'href'))

    def test_without_a_query_the_links_have_none(self):
        for flag in _FLAG.findall(self._page('/fr/sharedbuilds/')):
            self.assertNotIn('?', _attribute(flag, 'href'))

    def test_the_language_form_follows_the_query_and_refuses_another_site(self):
        followed = self.client.post('/i18n/setlang/', {
            'language': 'de', 'next': '/de/sharedbuilds/?search=feu'})
        self.assertEqual('/de/sharedbuilds/?search=feu', followed['Location'])
        refused = self.client.post('/i18n/setlang/', {
            'language': 'de', 'next': 'https://example.com/?search=feu'})
        self.assertNotIn('example.com', refused['Location'])
