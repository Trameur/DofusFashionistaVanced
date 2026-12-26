# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A class and level range with enough shared builds has its own gallery page, in the sitemap; a thinner one leads back to the class page."""
import json
import re

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from chardata.models import Char
from chardata.tests_a_class_gets_its_own_gallery import SITE, _builds, _Page


class ALevelRangeHasItsOwnGalleryTests(_Page):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _at(self, level, count, char_class='Cra', game_version='dofus3'):
        before = set(Char.objects.values_list('pk', flat=True))
        _builds(count, char_class, game_version)
        Char.objects.exclude(pk__in=before).update(level=level)

    def _level_links(self, html):
        return re.findall(r'href="([^"]*/level-[^"]*)"', html)

    def test_the_page_lists_only_its_levels_and_names_them(self):
        self._at(150, 6)
        self._at(199, 5)
        self._at(200, 12)
        html = self._html('/sharedbuilds/cra/level-150-199/')
        self.assertEqual('Cra Builds, level 150-199 (Dofus 3) \u00b7 The Dofus Fashionista',
                         self._title(html))
        listed = self._get('/sharedbuilds/cra/level-150-199/').context['builds']
        self.assertEqual([150] * 6 + [199] * 5,
                         sorted(build['char'].level for build in listed))
        self.assertEqual(SITE + '/sharedbuilds/cra/level-150-199/', self._canonical(html))
        self.assertEqual('index, follow', self._robots(html))
        self.assertIn('fr', self._hreflangs(html))
        trail = next(data for data in map(json.loads, re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', html, re.S))
            if data.get('@type') == 'BreadcrumbList')['itemListElement']
        self.assertEqual(4, len(trail))
        self.assertEqual(SITE + '/sharedbuilds/cra/', trail[2]['item'])
        self.assertIn('Stuffs et builds Cr\u00e2 niveau 150-199',
                      self._title(self._html('/fr/sharedbuilds/cra/level-150-199/', 'fr')))

    def test_the_class_page_links_the_ranges_that_have_a_page(self):
        self._at(60, 9)
        self._at(120, 10)
        self._at(200, 10)
        self.assertEqual(['/sharedbuilds/cra/level-100-149/', '/sharedbuilds/cra/level-200/'],
                         self._level_links(self._html('/sharedbuilds/cra/')))
        self.assertEqual([], self._level_links(self._html('/sharedbuilds/')))

    def test_a_thin_range_leads_back_to_the_class(self):
        self._at(60, 9)
        self._at(200, 10)
        response = self._get('/fr/sharedbuilds/cra/level-50-99/', 'fr')
        self.assertEqual((302, '/fr/sharedbuilds/cra/'),
                         (response.status_code, response['Location']))

    def test_a_range_holding_the_whole_class_is_not_a_second_copy(self):
        self._at(200, 12)
        self.assertEqual([], self._level_links(self._html('/sharedbuilds/cra/')))
        self.assertEqual(302, self._get('/sharedbuilds/cra/level-200/').status_code)

    def test_an_invented_range_is_not_found(self):
        self._at(200, 12)
        self.assertEqual(404, self._get('/sharedbuilds/cra/level-3-7/').status_code)

    def test_a_translated_class_name_keeps_the_range(self):
        self._at(60, 10, 'Rogue')
        self._at(200, 10, 'Rogue')
        response = self._get('/fr/sharedbuilds/roublard/level-200/', 'fr')
        self.assertEqual((301, '/fr/sharedbuilds/rogue/level-200/'),
                         (response.status_code, response['Location']))

    def test_each_version_submits_its_own_ranges(self):
        self._at(60, 10)
        self._at(200, 10)
        self._at(120, 10, game_version='retro')
        self._at(200, 10, game_version='retro')
        plan = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        submitted = re.findall(r'<loc>%s([^<]*/level-[^<]*)</loc>' % re.escape(SITE), plan)
        self.assertEqual(16, len(submitted), submitted)
        self.assertIn('/fr/sharedbuilds/cra/level-50-99/', submitted)
        self.assertIn('/es/retro/sharedbuilds/cra/level-100-149/', submitted)
        self.assertNotIn('/retro/sharedbuilds/cra/level-50-99/', submitted)
        for path in submitted:
            with self.subTest(path=path):
                self.assertEqual(SITE + path, self._canonical(self._html(path)))

    def test_a_warm_level_page_counts_nothing_again(self):
        self._at(60, 10)
        self._at(200, 10)
        self._html('/sharedbuilds/cra/')
        self._html('/sharedbuilds/cra/level-200/')
        with CaptureQueriesContext(connection) as whole:
            self._html('/sharedbuilds/cra/')
        with CaptureQueriesContext(connection) as ranged:
            self._html('/sharedbuilds/cra/level-200/')
        self.assertLessEqual(len(ranged), len(whole))
        self.assertFalse([q for q in ranged.captured_queries
                          if 'GROUP BY' in q['sql'] and '"level"' in q['sql'].split('GROUP BY')[1]
                          and 'char_class' in q['sql'].split('GROUP BY')[1][:80]])
