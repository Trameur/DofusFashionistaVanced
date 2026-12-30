# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Tool links in a guide body stay in the guide's language and version."""
import re

from django.test import SimpleTestCase, TestCase

from chardata.guides_content import ORDER, get_guide, slug_for
from chardata.guides_view import add_language_prefix, add_version_prefix
from chardata.url_language import is_routed, split_language_prefix

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
_HREF = re.compile(r'href="(/[^"]*)"')
_TOOL = re.compile(r'<a\b[^>]*href="([^"]*/(?:setup|inventory)/)"')


class ToolLinksTests(SimpleTestCase):

    def test_a_tool_link_takes_the_language_before_the_version(self):
        for language in ('fr', 'es', 'pt', 'de'):
            for path in ('/setup/', '/touch/setup/', '/encyclopedia/monsters/'):
                with self.subTest(language=language, path=path):
                    self.assertEqual(
                        '<a href="/%s%s">x</a>' % (language, path),
                        add_language_prefix('<a href="%s">x</a>' % path, language))

    def test_an_anchor_or_a_query_survives(self):
        self.assertEqual('href="/fr/setup/?class=Iop#top"',
                         add_language_prefix('href="/setup/?class=Iop#top"', 'fr'))

    def test_english_links_have_no_prefix(self):
        self.assertEqual('href="/setup/"', add_language_prefix('href="/setup/"', 'en'))

    def test_the_other_links_are_left_alone(self):
        for html in ('href="https://example.com/setup/"', 'href="//example.com/setup/"',
                     'href="#top"', 'href="/fr/setup/"', 'href="/static/chardata/a.png"',
                     'href="/guides/%s/"' % slug_for('critical-hits', 'fr'),
                     'href="/touch/guides/%s/"' % slug_for('critical-hits', 'fr')):
            with self.subTest(html=html):
                self.assertEqual(html, add_language_prefix(html, 'fr'))


class EveryGuideTests(TestCase):

    def test_every_local_link_of_every_body_opens_in_its_language(self):
        seen = 0
        for language in LANGUAGES:
            for version in VERSIONS:
                for key in ORDER:
                    guide = get_guide(key, language, version)
                    body = add_language_prefix(
                        add_version_prefix(guide['body'], version), language)
                    for path in _HREF.findall(body):
                        if path.startswith('/static/'):
                            continue
                        seen += 1
                        prefix, rest = split_language_prefix(path)
                        guide_page = re.match(r'/(?:\w+/)?guides/[^/]+/', rest)
                        expected = '' if guide_page or language == 'en' else '/' + language
                        with self.subTest(language=language, version=version, key=key, path=path):
                            self.assertEqual(expected, prefix)
                            self.assertTrue(is_routed(path.partition('#')[0].partition('?')[0]))
        self.assertGreater(seen, 500)

    def test_the_page_served_carries_the_prefix(self):
        for language in LANGUAGES:
            page = self.client.get('/touch/guides/%s/' % slug_for(
                'inventory-and-your-own-rolls', language)).content.decode('utf-8')
            body = page[page.index('<h2'):]
            prefix = '' if language == 'en' else '/' + language
            with self.subTest(language=language):
                self.assertIn(prefix + '/touch/inventory/', _TOOL.findall(body))
