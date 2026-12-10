# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A preset period of the staff figures ends yesterday, so a day shows once it is over; a custom period that names today as its end still includes it."""
import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from chardata import admin_stats
from chardata.models import ExportHit, VisitSource

UTC = datetime.timezone.utc


def _export(day, count):
    ExportHit.objects.create(day=day, destination='json', host='', game_version='dofus3',
                             count=count)


def _clock(when):
    return mock.patch('django.utils.timezone.now', return_value=when)


class TheLastFullDayIsYesterdayTests(TestCase):

    def test_it_is_the_day_before_the_current_one(self):
        self.assertEqual(timezone.localdate() - datetime.timedelta(days=1),
                         admin_stats.last_full_day())

    def test_a_day_that_has_just_begun_is_not_a_full_day(self):
        with _clock(datetime.datetime(2026, 12, 10, 0, 5, tzinfo=UTC)):
            self.assertEqual(datetime.date(2026, 12, 9), admin_stats.last_full_day())
        with _clock(datetime.datetime(2026, 12, 9, 23, 55, tzinfo=UTC)):
            self.assertEqual(datetime.date(2026, 12, 8), admin_stats.last_full_day())

    def test_every_preset_ends_on_it(self):
        with _clock(datetime.datetime(2026, 12, 10, 9, 0, tzinfo=UTC)):
            for key in ('7d', '30d', '90d', '6m', '12m'):
                with self.subTest(preset=key):
                    period = admin_stats.resolve_period(key, scan=False)
                    self.assertEqual(datetime.date(2026, 12, 9), period.end)
                    self.assertFalse(period.custom)

    def test_a_preset_keeps_its_length_counted_back_from_that_day(self):
        with _clock(datetime.datetime(2026, 12, 10, 9, 0, tzinfo=UTC)):
            period = admin_stats.resolve_period('7d')
        self.assertEqual((datetime.date(2026, 12, 3), datetime.date(2026, 12, 9)),
                         (period.start, period.end))

    def test_a_custom_period_without_an_end_ends_on_it_too(self):
        with _clock(datetime.datetime(2026, 12, 10, 9, 0, tzinfo=UTC)):
            period = admin_stats.resolve_period(start='2026-12-01')
        self.assertEqual((datetime.date(2026, 12, 1), datetime.date(2026, 12, 9)),
                         (period.start, period.end))
        self.assertTrue(period.custom)

    def test_a_custom_period_naming_today_ends_today(self):
        with _clock(datetime.datetime(2026, 12, 10, 9, 0, tzinfo=UTC)):
            period = admin_stats.resolve_period(start='2026-12-01', end='2026-12-10')
        self.assertEqual(datetime.date(2026, 12, 10), period.end)


class ARowOfTodayWaitsForTomorrowTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.today = timezone.localdate()
        self.yesterday = self.today - datetime.timedelta(days=1)
        _export(self.yesterday, 2)
        _export(self.today, 5)

    def test_a_preset_leaves_it_out(self):
        for key in ('7d', '30d', '6m'):
            with self.subTest(preset=key):
                self.assertEqual(2, admin_stats.exports(admin_stats.resolve_period(key), None)['total'])

    def test_a_custom_period_ending_today_includes_it(self):
        period = admin_stats.resolve_period(start=self.yesterday.isoformat(),
                                            end=self.today.isoformat())
        self.assertEqual(7, admin_stats.exports(period, None)['total'])

    def test_a_custom_period_without_an_end_leaves_it_out(self):
        period = admin_stats.resolve_period(start=self.yesterday.isoformat())
        self.assertEqual(2, admin_stats.exports(period, None)['total'])

    def test_the_page_ends_a_preset_yesterday_and_a_custom_period_today(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        preset = self.client.get('/admin-tools/', {'tab': 'imports', 'period': '7d'})
        custom = self.client.get('/admin-tools/', {'tab': 'imports', 'from': self.yesterday.isoformat(),
                                                   'to': self.today.isoformat()})
        self.assertEqual(self.yesterday.isoformat(), preset.context['dash']['filters']['end'])
        self.assertEqual(self.today.isoformat(), custom.context['dash']['filters']['end'])


class TheProvenancePageEndsYesterdayTests(TestCase):

    URL = '/admin-tools/provenance/'

    def setUp(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        self.today = timezone.localdate()
        self.yesterday = self.today - datetime.timedelta(days=1)
        since = mock.patch.object(admin_stats, 'REAL_BROWSERS_SINCE',
                                  self.today - datetime.timedelta(days=5))
        since.start()
        self.addCleanup(since.stop)

    def test_a_visit_of_today_is_left_out_until_tomorrow(self):
        VisitSource.objects.create(day=self.yesterday, source='google', medium='organic', count=3)
        VisitSource.objects.create(day=self.today, source='direct', medium='none', count=40)
        page = self.client.get(self.URL)
        self.assertEqual(self.yesterday, page.context['today'])
        for period in page.context['periods']:
            self.assertEqual(3, period['total'])
            self.assertEqual({'google'}, {row['source'] for row in period['rows']})

    def test_the_countries_and_languages_leave_today_out_too(self):
        VisitSource.objects.create(day=self.yesterday, source='google', medium='organic',
                                   language='fr', country='FR', count=3)
        VisitSource.objects.create(day=self.today, source='google', medium='organic',
                                   language='de', country='DE', count=40)
        page = self.client.get(self.URL)
        self.assertEqual([{'country': 'FR', 'visits': 3}], list(page.context['by_country']))
        self.assertEqual([{'language': 'fr', 'visits': 3}], list(page.context['by_language']))
