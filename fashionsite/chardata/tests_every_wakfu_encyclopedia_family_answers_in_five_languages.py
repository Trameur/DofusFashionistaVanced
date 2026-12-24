# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Every family of the Wakfu encyclopedia, its lists and its pages, in the five languages."""
import html
import json
import os
import random
import re

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_catalogue_view as view
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_sidekicks_data as sidekicks_data
from chardata.wakfu_flag_for_tests import wakfu_flag

PREFIXES = {'en': '', 'fr': '/fr', 'es': '/es', 'pt': '/pt', 'de': '/de'}
LISTS = ('sets', 'sublimations', 'runes', 'states', 'pets', 'mounts', 'sidekicks')
UNKNOWN = ('set/999999/', 'sublimation/999999/', 'rune/999999/', 'state/999999/',
           'sidekick/999999/')
HOST = 'https://dofusfashionista.gg'
SEED = 1194


def list_paths(prefix=''):
    return ['%s/wakfu/encyclopedia/%s/' % (prefix, one) for one in LISTS]


def sample_details(count):
    """A few entries of every family with a page of its own, with the kinds all present."""
    held = catalogue_data.catalogue('en')
    pick = random.Random(SEED).sample
    found = [('set', one.id) for one in pick(list(data.index('en').sets), count)]
    for kind in catalogue_data.KINDS:
        found += [('sublimation', one.id) for one in pick(
            [one for one in held.sublimations if one.kind == kind], count)]
    found += [('rune', one.id) for one in pick(list(held.runes), count)]
    found += [('sidekick', one.id)
              for one in pick(list(sidekicks_data.index('en').sidekicks), count)]
    return found + [('state', one.id) for one in pick(list(held.states), count)]


class EveryWakfuEncyclopediaFamilyAnswersInFiveLanguagesTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def page(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return response

    def test_every_list_answers_in_five_languages_with_the_flag_on(self):
        with wakfu_flag(True):
            for language, prefix in PREFIXES.items():
                for path in list_paths(prefix):
                    with self.subTest(path=path):
                        response = self.client.get(path)
                        self.assertEqual(200, response.status_code)
                        self.assertEqual(language, response.context['LANGUAGE_CODE'])
                        self.assertGreater(response.context['items_count'], 0)

    def test_a_sample_of_every_family_answers_in_five_languages(self):
        with wakfu_flag(True):
            for family, ident in sample_details(2):
                for prefix in PREFIXES.values():
                    path = '%s/wakfu/encyclopedia/%s/%d/' % (prefix, family, ident)
                    with self.subTest(path=path):
                        response = self.page(path)
                        name = response.context['name']
                        self.assertTrue(name)
                        self.assertIn(name, html.unescape(
                            response.content.decode('utf-8')))

    def test_every_page_of_every_family_answers_in_one_language(self):
        with wakfu_flag(True):
            paths = view.sitemap_paths('fr')
            self.assertGreater(len(paths), 450)
            for path in paths:
                self.assertEqual(200, self.client.get(path).status_code, path)

    def test_every_list_and_page_is_missing_with_the_flag_off(self):
        details = ['%s/%d/' % one for one in sample_details(1)]
        with wakfu_flag(False):
            for prefix in PREFIXES.values():
                for path in list_paths(prefix) + [
                        '%s/wakfu/encyclopedia/%s' % (prefix, one) for one in details]:
                    with self.subTest(path=path):
                        self.assertEqual(404, self.client.get(path).status_code)

    def test_an_unknown_id_is_missing(self):
        with wakfu_flag(True):
            for one in UNKNOWN:
                self.assertEqual(404, self.client.get(
                    '/wakfu/encyclopedia/' + one).status_code, one)

    def test_an_address_without_the_name_moves_for_good_to_the_one_that_has_it(self):
        with wakfu_flag(True):
            for family, ident in sample_details(1):
                path = '/fr/wakfu/encyclopedia/%s/%d/' % (family, ident)
                response = self.client.get(path + '?x=1')
                self.assertEqual(301, response.status_code, path)
                self.assertTrue(response['Location'].endswith('/?x=1'))
                self.assertIn('%d-' % ident, response['Location'])

    def test_a_page_names_itself_as_canonical_and_its_five_languages(self):
        with wakfu_flag(True):
            for family, ident in sample_details(1):
                response = self.page('/fr/wakfu/encyclopedia/%s/%d/' % (family, ident))
                own = HOST + response.request['PATH_INFO']
                self.assertEqual(own, response.context['canonical_url'])
                text = response.content.decode('utf-8')
                tags = [dict(re.findall(r'(\w+)="([^"]*)"', one))
                        for one in re.findall(r'<link [^>]*>', text)]
                self.assertEqual([own], [one['href'] for one in tags
                                         if one.get('rel') == 'canonical'])
                found = {one['hreflang']: one['href'] for one in tags if 'hreflang' in one}
                self.assertEqual({'en', 'fr', 'es', 'pt', 'de', 'x-default'}, set(found))
                self.assertEqual(own, found['fr'])
                self.assertEqual(found['en'], found['x-default'])
                for language, url in found.items():
                    path = url[len(HOST):]
                    self.assertEqual(200, self.client.get(path).status_code, path)

    def test_a_filtered_list_names_the_plain_list_as_canonical(self):
        with wakfu_flag(True):
            for query in ('?q=a', '?kind=epic', '?colour1=2', '?colour=1'):
                family = 'runes' if query == '?colour=1' else 'sublimations'
                path = '/wakfu/encyclopedia/%s/' % family
                self.assertEqual(HOST + path, self.page(
                    path + query).context['canonical_url'], query)

    def test_the_structured_data_is_the_breadcrumb_the_page_shows(self):
        with wakfu_flag(True):
            for family, ident in sample_details(1):
                response = self.page('/es/wakfu/encyclopedia/%s/%d/' % (family, ident))
                scripts = [json.loads(one) for one in re.findall(
                    r'<script type="application/ld\+json"[^>]*>(.*?)</script>',
                    response.content.decode('utf-8'), re.S)]
                crumbs = [one for one in scripts if one.get('@type') == 'BreadcrumbList']
                self.assertEqual(1, len(crumbs))
                items = crumbs[0]['itemListElement']
                self.assertEqual([1, 2, 3, 4], [one['position'] for one in items])
                self.assertEqual(response.context['name'], items[-1]['name'])
                self.assertEqual(response.context['canonical_url'], items[-1]['item'])

    def test_a_german_page_marks_its_english_game_text(self):
        with wakfu_flag(True):
            for family, ident in sample_details(1):
                text = self.page('/de/wakfu/encyclopedia/%s/%d/' % (
                    family, ident)).content.decode('utf-8')
                self.assertIn('<span lang="en">', text)
                self.assertNotIn('<span lang="en">', self.page(
                    '/fr/wakfu/encyclopedia/%s/%d/' % (family, ident)).content.decode('utf-8'))

    def test_the_sitemap_lists_every_page_only_with_the_flag_on(self):
        with wakfu_flag(True):
            wanted = {HOST + path for language in ('en', 'fr', 'es', 'pt')
                      for path in view.sitemap_paths(language)}
            on = set(re.findall(r'<loc>([^<]+)</loc>', self.client.get(
                '/sitemap-pages.xml').content.decode('utf-8')))
        self.assertEqual(set(), wanted - on)
        self.assertFalse([one for one in on if '/de/wakfu/' in one])
        cache.clear()
        with wakfu_flag(False):
            off = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        self.assertNotIn('wakfu', off)
