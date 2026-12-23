# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.test import TestCase

from chardata import guides_content
from chardata.guides_view import _guide_url
from chardata.version_content import canonical_version
from fashionistapulp.structure import get_structure

SITE = 'https://dofusfashionista.gg'
VERSION = 'retrobeta'
FLAG = re.compile(r'<a(?=[^>]*\bid="?flag-(\w\w)\b)[^>]*\bhref="?([^"\s>]+)')
CANONICAL = re.compile(r'<link(?=[^>]*\brel="?canonical\b)[^>]*\bhref="?([^"\s>]+)')


def a_copied_item():
    from chardata.encyclopedia_view import get_item_link
    structure = get_structure(VERSION)
    for item in structure.get_items_list():
        if (item.ankama_id and item.ankama_type and not item.removed
                and canonical_version(VERSION, item.ankama_type, item.ankama_id) != VERSION):
            return get_item_link(item.ankama_type, item.ankama_id,
                                 item.localized_names.get('en') or item.name, game_version=VERSION)
    raise AssertionError('no item of %s is a copy' % VERSION)


class ACopyKeepsItsReaderTests(TestCase):

    def _read(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def _check(self, path):
        html = self._read(path)
        canonical = CANONICAL.search(html).group(1)
        self.assertNotEqual(SITE + path, canonical)
        self.assertNotIn('hreflang=', html)
        flags = dict(FLAG.findall(html))
        self.assertGreaterEqual(len(flags), 3, flags)
        for language, href in flags.items():
            with self.subTest(path=path, language=language):
                self.assertTrue(href.startswith('/%s/' % VERSION), href)

    def test_a_copied_guide_offers_its_languages_in_the_version_being_read(self):
        self._check(_guide_url(VERSION, guides_content.slug_for('getting-started', 'en')))

    def test_a_copied_item_offers_its_languages_in_the_version_being_read(self):
        self._check(a_copied_item())

    def test_the_page_it_names_still_lists_its_languages(self):
        html = self._read('/guides/%s/' % guides_content.slug_for('getting-started', 'en'))
        self.assertIn('hreflang=', html)
