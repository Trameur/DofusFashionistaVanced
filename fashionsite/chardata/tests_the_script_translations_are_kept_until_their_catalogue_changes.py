# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A browser keeps the script translations under an address that changes with them, and never keeps another address."""
import html
import os
import re
import tempfile

from django.test import SimpleTestCase, TestCase, override_settings

from chardata.util_views import js_catalogue_version


def write_catalogue(folder, language, content):
    path = os.path.join(folder, language, 'LC_MESSAGES')
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, 'djangojs.mo'), 'wb') as handle:
        handle.write(content)


class TheAddressOfThePageIsKeptTests(TestCase):

    def test_each_page_language_asks_for_an_address_the_browser_keeps(self):
        for language, prefix in (('en', ''), ('fr', '/fr'), ('de', '/de')):
            with self.subTest(language=language):
                page = self.client.get(prefix + '/faq/', headers={'accept-language': language}).content.decode()
                address = html.unescape(re.search(r'src="(/jsi18n/[^"]*)"', page).group(1))
                self.assertEqual('/jsi18n/?lang=%s&v=%s' % (language, js_catalogue_version()), address)
                answer = self.client.get(address, headers={'accept-language': 'pt'})
                self.assertEqual({'private', 'max-age=86400'}, set(answer['Cache-Control'].split(', ')))
                self.assertEqual(language, answer['Content-Language'])

    def test_an_address_without_the_right_version_or_language_is_asked_again(self):
        version = js_catalogue_version()
        for query in ('', '?lang=fr', '?lang=fr&v=old', '?v=' + version, '?lang=xx&v=' + version):
            with self.subTest(query=query):
                answer = self.client.get('/jsi18n/' + query, headers={'accept-language': 'fr'})
                self.assertEqual(200, answer.status_code)
                self.assertEqual('no-cache', answer['Cache-Control'])
                self.assertIn('Erreur de connexion.', answer.content.decode())


class TheVersionFollowsTheCataloguesTests(SimpleTestCase):

    def version_of(self, folder):
        with override_settings(LOCALE_PATHS=(folder,)):
            return js_catalogue_version.__wrapped__()

    def test_the_version_changes_with_any_catalogue_and_only_then(self):
        with tempfile.TemporaryDirectory() as folder:
            write_catalogue(folder, 'fr', b'one')
            write_catalogue(folder, 'de', b'two')
            first = self.version_of(folder)
            self.assertEqual(first, self.version_of(folder))
            write_catalogue(folder, 'de', b'three')
            self.assertNotEqual(first, self.version_of(folder))
