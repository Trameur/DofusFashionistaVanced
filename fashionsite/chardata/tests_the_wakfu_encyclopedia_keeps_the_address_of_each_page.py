# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The address stays in its own language and a slice of a list describes its own page."""
import json

from django.test import TestCase
from django.utils.translation import gettext, override

from chardata import wakfu_encyclopedia_data as data
from chardata.tests_a_page_in_five_languages_says_so import (
    LANGUAGES, _alternates_of, _canonical_of, _language_of)
from chardata.tests_every_hub_page_previews_itself import _meta, _titre
from chardata.tests_every_wakfu_encyclopedia_family_answers_in_five_languages import (
    list_paths, sample_details)
from chardata.url_language import SITE_URL
from chardata.wakfu_flag_for_tests import wakfu_flag

HUB = '/wakfu/encyclopedia/'


class TheWakfuEncyclopediaKeepsTheAddressOfEachPageTests(TestCase):
    def page(self, path, language='fr'):
        response = self.client.get(path, HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, response.status_code, path)
        html = response.content.decode()
        self.assertEqual(SITE_URL + path, _canonical_of(html))
        self.assertEqual(SITE_URL + path, _meta(html, 'og:url'))
        return response, html

    def test_the_header_selects_the_words_but_never_the_address_of_a_list(self):
        with wakfu_flag(True):
            for path in [HUB] + list_paths():
                with self.subTest(path=path):
                    response, html = self.page(path)
                    self.assertEqual('fr', _language_of(html))
                    self.assertEqual(SITE_URL + path, _alternates_of(html)['en'])
                    crumbs = json.loads(response.context['breadcrumb_jsonld'])
                    self.assertEqual(SITE_URL + path, crumbs['itemListElement'][-1]['item'])

    def test_an_english_slug_still_opens_and_a_stale_one_keeps_its_query(self):
        with wakfu_flag(True):
            french = data.index('fr').by_id
            item = next(one for one in data.index('en').items
                        if one.id in french and one.name != french[one.id].name)
            paths = [HUB + 'item/equipment/%d-stale/' % item.id]
            paths += [HUB + '%s/%d/' % pair for pair in sample_details(1)]
            for path in paths:
                with self.subTest(path=path):
                    english = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en')
                    self.assertEqual(301, english.status_code)
                    target = english['Location']
                    self.page(target)
                    stale = self.client.get(path + '?x=1', HTTP_ACCEPT_LANGUAGE='fr')
                    self.assertEqual(301, stale.status_code)
                    self.assertEqual(target + '?x=1', stale['Location'])

    def test_the_second_page_keeps_the_flags_and_names_the_page_in_both_fields(self):
        with wakfu_flag(True):
            for language in LANGUAGES:
                prefix = '' if language == 'en' else '/' + language
                with override(language):
                    marker = gettext('Page') + ' 2'
                for family in ('', 'sets/'):
                    path = prefix + HUB + family
                    with self.subTest(path=path):
                        _, first = self.page(path, language)
                        second, html = self.page(path + '?page=2', language)
                        self.assertIn('x-default', _alternates_of(first))
                        self.assertEqual({}, _alternates_of(html))
                        self.assertEqual(set(LANGUAGES), set(second.context['alternate_urls']))
                        for read in (_titre, lambda text: _meta(text, 'description')):
                            self.assertNotIn(marker, read(first))
                            self.assertIn(marker, read(html))
