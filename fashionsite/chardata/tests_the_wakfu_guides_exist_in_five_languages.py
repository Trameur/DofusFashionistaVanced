# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The three Wakfu guides exist in five languages, each at its own address, flag on only."""
import re

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import guides_content, wakfu_guides_content
from chardata.wakfu_flag_for_tests import wakfu_flag

HOST = 'https://dofusfashionista.gg'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
KEYS = ('wakfu-optimizer', 'wakfu-enchantment', 'wakfu-aptitudes')
NOTICE = 'WAKFU MMORPG: (c) 2012-2026 Ankama Studio. All rights reserved.'


def _links(html, rel):
    """The attributes of each link of one kind: the minifier reorders them."""
    links = [dict(re.findall(r'([a-z]+)="([^"]*)"', tag))
             for tag in re.findall(r'<link [^>]*>', html)]
    return [link for link in links if link.get('rel') == rel]


def _canonical(html):
    return [link['href'] for link in _links(html, 'canonical')]


def _tokens(text):
    return sorted(re.findall(r'\[\[(?!link|state|rune_name|ability|category)[^\]]+\]\]', text))


class TheGuidesAreWrittenInFiveLanguagesTests(SimpleTestCase):
    def test_each_guide_has_its_own_text_in_every_language(self):
        self.assertEqual(KEYS, tuple(wakfu_guides_content.ORDER))
        for key in KEYS:
            texts = wakfu_guides_content.GUIDES[key]['i18n']
            self.assertEqual(set(LANGUAGES), set(texts))
            for field in ('slug', 'title', 'desc', 'lead', 'body'):
                self.assertEqual(len(LANGUAGES), len({texts[one][field] for one in LANGUAGES}),
                                 (key, field))

    def test_every_language_shows_the_same_tables_and_measured_numbers(self):
        for key in KEYS:
            texts = wakfu_guides_content.GUIDES[key]['i18n']
            for language in LANGUAGES[1:]:
                self.assertEqual(set(_tokens(texts['en']['body'])),
                                 set(_tokens(texts[language]['body'])), (key, language))
                self.assertEqual(texts['en']['body'].count('<h2>'),
                                 texts[language]['body'].count('<h2>'), (key, language))

    def test_a_slug_names_one_guide_and_one_language_and_no_dofus_guide(self):
        slugs = [slug for key in KEYS
                 for slug in wakfu_guides_content.alternate_slugs(key).values()]
        self.assertEqual(len(KEYS) * len(LANGUAGES), len(set(slugs)))
        for key in KEYS:
            for language, slug in wakfu_guides_content.alternate_slugs(key).items():
                self.assertEqual((key, language), wakfu_guides_content.resolve_slug(slug))
                self.assertEqual((None, None), guides_content.resolve_slug(slug))

    def test_no_text_has_a_long_dash_or_claims_a_proven_result(self):
        for key in KEYS:
            for language, texts in wakfu_guides_content.GUIDES[key]['i18n'].items():
                whole = ' '.join(texts.values())
                self.assertNotRegex(whole, '[\u2013\u2014]', (key, language))
                self.assertNotRegex(whole.lower(), r'\b(optimal|óptim|ótim|optimale)', (key, language))


class TheGuidePagesTests(TestCase):
    def setUp(self):
        cache.clear()

    def _paths(self):
        return {(key, language): '/wakfu/guides/%s/' % slug for key in KEYS
                for language, slug in wakfu_guides_content.alternate_slugs(key).items()}

    def test_each_guide_answers_in_its_language_with_every_token_filled(self):
        with wakfu_flag(True):
            for (key, language), path in self._paths().items():
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(200, response.status_code)
                    html = response.content.decode('utf-8')
                    self.assertIn('lang="%s"' % language, html[:600])
                    self.assertNotIn('[[', html)
                    self.assertNotIn(']]', html.split('<article', 1)[1].split('</article>')[0])
                    self.assertGreaterEqual(html.count('fm-guide-table"'), 2)
                    self.assertIn(NOTICE, re.sub(r'\s+', ' ', html))
                    self.assertEqual(key, response.context['guide']['key'])
                    self.assertEqual([HOST + path], _canonical(html))

    def test_each_guide_names_its_five_languages_and_the_default(self):
        with wakfu_flag(True):
            for key in KEYS:
                expected = {language: '%s/wakfu/guides/%s/' % (HOST, slug) for language, slug
                            in wakfu_guides_content.alternate_slugs(key).items()}
                expected['x-default'] = expected['en']
                for slug in wakfu_guides_content.alternate_slugs(key).values():
                    html = self.client.get('/wakfu/guides/%s/' % slug).content.decode('utf-8')
                    self.assertEqual(expected, {link['hreflang']: link['href'] for link
                                                in _links(html, 'alternate')
                                                if 'hreflang' in link}, slug)

    def test_the_hub_lists_the_three_guides_of_its_language(self):
        with wakfu_flag(True):
            for language in LANGUAGES:
                prefix = '' if language == 'en' else '/' + language
                html = self.client.get(prefix + '/wakfu/guides/').content.decode('utf-8')
                self.assertEqual(['%s%s/wakfu/guides/' % (HOST, prefix)], _canonical(html))
                for key in KEYS:
                    self.assertIn('/wakfu/guides/%s/"' % wakfu_guides_content.slug_for(key, language),
                                  html)

    def test_an_unknown_or_a_dofus_slug_is_missing_under_wakfu(self):
        with wakfu_flag(True):
            for slug in ('no-such-guide', guides_content.slug_for('getting-started', 'en')):
                self.assertEqual(404, self.client.get('/wakfu/guides/%s/' % slug).status_code)

    def test_a_wakfu_slug_is_missing_under_dofus(self):
        with wakfu_flag(True):
            slug = wakfu_guides_content.slug_for('wakfu-aptitudes', 'en')
            self.assertEqual(404, self.client.get('/guides/%s/' % slug).status_code)

    def test_the_switcher_of_a_guide_leads_to_the_other_games_guide_list(self):
        def switcher(path):
            html = self.client.get(path).content.decode('utf-8')
            return {target for tag in re.findall(r'<a [^>]*version-link[^>]*>', html)
                    for target in re.findall(r'href="([^"]*)"', tag)}
        with wakfu_flag(True):
            french = wakfu_guides_content.slug_for('wakfu-aptitudes', 'fr')
            links = switcher('/wakfu/guides/%s/' % french)
            self.assertIn('/fr/guides/', links)
            dofus = guides_content.slug_for('getting-started', 'en')
            self.assertIn('/wakfu/guides/', switcher('/guides/%s/' % dofus))
            for link in links:
                self.assertEqual(200, self.client.get(link).status_code, link)

    def test_the_sitemap_lists_each_guide_the_hub_and_the_credits_with_the_flag_on_only(self):
        with wakfu_flag(True):
            pages = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        for path in list(self._paths().values()) + ['/wakfu/guides/', '/fr/wakfu/guides/',
                                                    '/wakfu/credits/', '/es/wakfu/credits/']:
            self.assertEqual(1, pages.count('<loc>%s%s</loc>' % (HOST, path)), path)
        cache.clear()
        with wakfu_flag(False):
            pages = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        self.assertNotIn('wakfu', pages)

    def test_with_the_flag_off_every_guide_and_credits_address_is_missing(self):
        with wakfu_flag(False):
            for path in list(self._paths().values()) + ['/wakfu/guides/', '/fr/wakfu/guides/',
                                                        '/wakfu/credits/', '/de/wakfu/credits/']:
                self.assertEqual(404, self.client.get(path).status_code, path)

    def test_about_faq_and_changelog_name_wakfu_with_the_flag_on_only(self):
        for path, link in (('/about/', '/wakfu/credits/'), ('/faq/', '/wakfu/guides/'),
                           ('/changelog-content/', 'Wakfu joins the site')):
            with self.subTest(path=path):
                cache.clear()
                with wakfu_flag(True):
                    self.assertIn(link, self.client.get(path).content.decode('utf-8'))
                cache.clear()
                with wakfu_flag(False):
                    self.assertNotIn('wakfu',
                                     self.client.get(path).content.decode('utf-8').lower())
