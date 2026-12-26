from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase

from chardata import admin_stats
from chardata.models import Char


class PeriodTests(TestCase):
    @patch.object(admin_stats.timezone, 'localdate', return_value=date(2025, 12, 24))
    def test_partial_buckets_do_not_extend_either_period(self, localdate):
        for key, days in (('90d', 90), ('6m', 182), ('12m', 365)):
            with self.subTest(key=key):
                period = admin_stats.resolve_period(key)
                first = date(2025, 12, 24) - timedelta(days=days)
                self.assertEqual(period.start, first)
                self.assertEqual(period.days, days)
                self.assertEqual(period.previous_start, first - timedelta(days=days))
                self.assertEqual(period.previous_end, first - timedelta(days=1))
                self.assertEqual(period.buckets[0], period.bucket_of(first))
                self.assertLess(period.buckets[0], first)

    @patch.object(admin_stats.timezone, 'localdate', return_value=date(2025, 12, 24))
    def test_the_first_day_and_the_day_before_it_land_in_different_totals(self, localdate):
        period = admin_stats.resolve_period('90d')
        first = date(2025, 9, 25)
        for i in (-91, -90, -1, 0, 90):
            Char.objects.bulk_create([Char(pk=101 + i, link_shared=False, level=20)])
            Char.objects.filter(pk=101 + i).update(
                created_time=admin_stats._midnight(first + timedelta(days=i)))
        counts = admin_stats._period_counts(Char.objects.all(), 'created_time', period)
        self.assertEqual(counts, {'previous': 2, 'recent': 1, 'change': -50})
