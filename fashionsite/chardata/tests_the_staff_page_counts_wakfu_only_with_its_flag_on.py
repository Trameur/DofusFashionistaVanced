# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The staff page counts the Wakfu builds, in their own colour, only when the flag is on."""

import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata import admin_stats
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag

TABS = ('overview', 'versions', 'community', 'pages', 'imports', 'solver')


class TheStaffPageCountsWakfuOnlyWithItsFlagOnTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.boss = User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid')
        self.client.force_login(self.boss)
        for name, version in (('One', 'wakfu'), ('Two', 'wakfu'), ('Three', 'dofus3')):
            Char.objects.create(
                owner=self.boss, name=name, char_name=name, char_class='Iop', char_build='',
                level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
                inclusions=b'', exclusions=b'', minimal_solution=b'x', game_version=version,
                link_shared=False)

    def totals(self):
        rows = admin_stats.versions(admin_stats.resolve_period(), None)['rows']
        return {row['slug']: row['total'] for row in rows}

    def test_the_versions_section_counts_wakfu_builds(self):
        with wakfu_flag(True):
            self.assertEqual((2, 1), (self.totals()['wakfu'], self.totals()['dofus3']))
        with wakfu_flag(False):
            self.assertNotIn('wakfu', self.totals())
            self.assertEqual(1, self.totals()['dofus3'])

    def test_every_tab_opens_for_wakfu(self):
        for tab in TABS:
            with self.subTest(tab=tab), wakfu_flag(True):
                page = self.client.get('/admin-tools/', {'tab': tab, 'version': 'wakfu'})
                self.assertEqual(200, page.status_code)
                self.assertRegex(page.content.decode(), r'version=wakfu')

    def overview(self):
        return self.client.get('/admin-tools/', {'tab': 'overview'}).content.decode()

    def test_a_chart_draws_wakfu_in_its_own_colour(self):
        with wakfu_flag(True):
            self.assertIn('var(--ad-s8)', self.overview())

    def test_no_chart_and_no_filter_shows_wakfu_with_the_flag_off(self):
        with wakfu_flag(False):
            self.assertEqual([], re.findall(r'version=wakfu|--ad-s8', self.overview()))
