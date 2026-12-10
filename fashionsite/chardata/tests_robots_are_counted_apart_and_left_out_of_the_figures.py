# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The staff figures count readers and the unsorted days from before the split, never robots, and show robots apart with their share."""
import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from chardata import admin_history, admin_stats
from chardata.models import PageHit, UsageHit, VisitSource


def _usage(day, human, count, design='atelier'):
    UsageHit.objects.create(day=day, design=design, theme='light', theme_mode='auto',
                            device='desktop', language='en', game_version='dofus3',
                            human=human, count=count)


def _arrival(day, human, count, country='FR', language='fr'):
    VisitSource.objects.create(day=day, source='google', medium='organic', language=language,
                               country=country, human=human, count=count)


class RobotsAreLeftOutAndShownApartTests(TestCase):

    def setUp(self):
        cache.clear()
        self.last_day = admin_stats.last_full_day()
        self.day_before = self.last_day - datetime.timedelta(days=1)
        since = mock.patch.object(admin_stats, 'REAL_BROWSERS_SINCE',
                                  timezone.localdate() - datetime.timedelta(days=5))
        since.start()
        self.addCleanup(since.stop)
        PageHit.objects.create(day=self.day_before, path='/before/', human=None, count=5)
        PageHit.objects.create(day=self.last_day, path='/read/', human=True, count=3)
        PageHit.objects.create(day=self.last_day, path='/read/', human=False, count=2)
        PageHit.objects.create(day=self.last_day, path='/bots-only/', human=False, count=90)

    def period(self):
        return admin_stats.resolve_period('7d')

    def test_pages_count_readers_and_unsorted_days_only(self):
        pages = admin_stats.pages(self.period(), None)
        self.assertEqual(8, pages['total'])
        self.assertEqual({'/before/': 5, '/read/': 3}, dict(pages['top']))
        self.assertEqual({'count': 92, 'share': 92.0}, pages['robots'])
        self.assertEqual(self.last_day, pages['sorted_since'])

    def test_usage_counts_readers_and_unsorted_days_only(self):
        _usage(self.day_before, None, 4)
        _usage(self.last_day, True, 6)
        _usage(self.last_day, False, 10, design='classic')
        usage = admin_stats.usage(self.period(), None)
        self.assertEqual(10, usage['total'])
        self.assertEqual(0, {row['key']: row['count'] for row in usage['designs']}['classic'])
        self.assertEqual({'count': 10, 'share': 50.0}, usage['robots'])

    def test_arrivals_count_readers_and_unsorted_days_only(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        _arrival(self.day_before, None, 4)
        _arrival(self.last_day, True, 1)
        _arrival(self.last_day, False, 45, country='US', language='de')
        page = self.client.get('/admin-tools/provenance/')
        week = page.context['periods'][0]
        self.assertEqual(5, week['total'])
        self.assertEqual({'count': 45, 'share': 90.0}, week['robots'])
        self.assertEqual([{'country': 'FR', 'visits': 5}], page.context['by_country'])
        self.assertEqual([{'language': 'fr', 'visits': 5}], page.context['by_language'])
        html = page.content.decode('utf-8')
        self.assertIn('Robots, left out: 45 arrivals, 90.0% of all', html)
        self.assertIn('counted apart since', html)

    def test_the_history_reads_readers_and_unsorted_days_only(self):
        live = admin_history._live_counts(self.last_day - datetime.timedelta(days=10))
        self.assertEqual(8, sum(live['pages_real'].values()))

    def test_the_panels_show_the_robots_and_the_split_day(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        _usage(self.last_day, False, 10)
        for tab in ('pages', 'usage'):
            html = self.client.get('/admin-tools/?tab=%s&period=7d' % tab).content.decode('utf-8')
            self.assertIn('left out', html, tab)
            self.assertIn('Days before', html, tab)
            self.assertIn('unsorted', html, tab)


class BeforeTheSplitEverythingIsUnsortedTests(TestCase):

    def test_no_sorted_row_says_so(self):
        cache.clear()
        today = admin_stats.last_full_day()
        with mock.patch.object(admin_stats, 'REAL_BROWSERS_SINCE', today):
            PageHit.objects.create(day=today, path='/old/', human=None, count=7)
            pages = admin_stats.pages(admin_stats.resolve_period('7d'), None)
        self.assertEqual(7, pages['total'])
        self.assertEqual({'count': 0, 'share': 0.0}, pages['robots'])
        self.assertIsNone(pages['sorted_since'])
