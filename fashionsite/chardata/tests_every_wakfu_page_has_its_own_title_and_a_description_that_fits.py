# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The title and the description each Wakfu page sends, in the five languages of the site."""

import collections
import html
import re

from django.test import TestCase
from django.utils import translation

from chardata import wakfu_catalogue_data, wakfu_catalogue_view, wakfu_encyclopedia_data
from chardata import wakfu_sidekicks_data, wakfu_urls
from chardata.tests_every_wakfu_encyclopedia_family_answers_in_five_languages import (
    sample_details)
from chardata.wakfu_builds import class_names
from chardata.wakfu_encyclopedia_view import _item_path
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_guides_content import GUIDES
from chardata.wakfu_solution_for_tests import ResultPageCase

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
SITE = 'Dofus Fashionista'
HUB_TITLE, HUB_DESCRIPTION = (30, 60), (80, 155)
TITLE, DESCRIPTION = (20, 105), (40, 220)
STUDIED = ('/', '/setup/', '/sharedbuilds/', '/sharedbuilds/iop/', '/encyclopedia/',
           '/encyclopedia/sublimations/', '/encyclopedia/runes/', '/spells/', '/import/text/')
OWN = ('loadprojects', 'workshop', 'inventory', 'choose_compare_sets', 'feed')
OF_A_BUILD = ('project', 'solution', 'enchant', 'spells')
# States that share a name and a level: nothing on them but their effect differs
SAME_TITLE = {(7106, 7108), (8784, 8787), (9364, 9365), (3462, 7080)}


def head(text):
    title = re.search(r'<title>(.*?)</title>', text, re.S).group(1)
    tag = next(one for one in re.findall(r'<meta [^>]*>', text) if 'name="description"' in one)
    description = re.search(r'content="([^"]*)"', tag).group(1)
    return tuple(' '.join(html.unescape(one).split()) for one in (title, description))


def prefixed(language, path):
    return path if language == 'en' else '/%s%s' % (language, path)


class EveryWakfuPageHasItsOwnTitleAndADescriptionThatFitsTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()

    def head_of(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return head(response.content.decode('utf-8'))

    def assert_fits(self, path, held, title_span, description_span):
        for text, (low, high) in zip(held, (title_span, description_span)):
            self.assertTrue(low <= len(text) <= high, (path, len(text), text))
            self.assertNotRegex(text, '[\u2013\u2014]|%\\(', path)
        self.assertIn(SITE, held[0], path)

    def test_the_nine_studied_pages_fit_a_search_result_and_share_no_text(self):
        for language in LANGUAGES:
            heads = {}
            for path in STUDIED:
                path = prefixed(language, '/wakfu' + path)
                heads[path] = self.head_of(path)
                self.assert_fits(path, heads[path], HUB_TITLE, HUB_DESCRIPTION)
                self.assertIn('Wakfu', heads[path][0])
            for place in (0, 1):
                self.assertEqual(len(STUDIED), len({one[place] for one in heads.values()}))

    def test_the_home_title_opens_with_wakfu_builder(self):
        for language, opening in (('en', 'Wakfu Builder'), ('fr', 'Builder Wakfu'),
                                  ('es', 'Builder de Wakfu'), ('pt', 'Builder de Wakfu'),
                                  ('de', 'Wakfu Builder')):
            title, _description = self.head_of(prefixed(language, '/wakfu/'))
            self.assertTrue(title.startswith(opening), title)

    def test_every_other_page_has_a_title_and_a_description_that_fit(self):
        items = sorted(wakfu_encyclopedia_data.index('en').items, key=lambda one: len(one.name))
        for language in LANGUAGES:
            paths = ['/wakfu' + one for one in wakfu_urls.SITEMAP_PATHS if one not in STUDIED]
            paths += ['/wakfu/%s/' % one for one in OWN]
            paths += [self.path(one) for one in OF_A_BUILD]
            paths += ['/wakfu/encyclopedia/%s/%d/' % one for one in sample_details(1)]
            paths += ['/wakfu/guides/%s/' % one['i18n'][language]['slug']
                      for one in GUIDES.values()]
            with translation.override(language):
                paths += [_item_path(one.id, one.name).replace('/%s/' % language, '/', 1)
                          for one in (items[0], items[len(items) // 2], items[-1])]
            for path in paths:
                path = path if path.startswith('/%s/' % language) else prefixed(language, path)
                with self.subTest(path=path):
                    self.assert_fits(path, self.head_of(path), TITLE, DESCRIPTION)

    def test_a_class_gallery_names_wakfu_for_every_class_and_length(self):
        for language in LANGUAGES:
            with translation.override(language):
                for name in class_names(language).values():
                    title = translation.gettext('Wakfu %(class_name)s Builds') % {
                        'class_name': name}
                    self.assertIn('Wakfu', title)
                    self.assertIn(name, title)
                    self.assertLessEqual(len('%s - %s' % (title, SITE)), HUB_TITLE[1])


class EveryCataloguePageHasItsOwnTitleTests(TestCase):
    def test_only_the_pinned_states_share_a_title(self):
        for language in LANGUAGES:
            with wakfu_flag(True), translation.override(language):
                held = wakfu_catalogue_data.catalogue(language)
                titles = collections.defaultdict(list)
                for route, found in (
                        ('set', wakfu_encyclopedia_data.index(language).sets),
                        ('sublimation', held.sublimations), ('rune', held.runes),
                        ('state', held.states),
                        ('sidekick', wakfu_sidekicks_data.index(language).sidekicks)):
                    names = collections.Counter(one.name for one in found)
                    for one in found:
                        name = one.name
                        if names[name] > 1:
                            text = self.client.get(
                                wakfu_catalogue_view.detail_path('encyclopedia_' + route,
                                                                 one.id, name),
                                follow=True).content.decode('utf-8')
                            titles[head(text)[0]].append((route, one.id))
                        else:
                            titles[(route, name)].append((route, one.id))
                shared = {tuple(sorted(ident for _route, ident in one))
                          for one in titles.values() if len(one) > 1}
                self.assertEqual(SAME_TITLE, shared, language)

    def test_the_sitemap_lists_no_wakfu_item_page(self):
        with wakfu_flag(True):
            index = self.client.get('/sitemap.xml').content.decode('utf-8')
            paths = re.findall(r'<loc>https?://[^/]+(/[^<]+)</loc>', index)
            text = ''.join(self.client.get(path).content.decode('utf-8') for path in paths)
        self.assertIn('/wakfu/encyclopedia/set/', text)
        self.assertNotIn('/wakfu/encyclopedia/item/', text)
