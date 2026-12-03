# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The staff page reads each section from a snapshot made since midnight, Paris time, and its Usage tab shares add up."""
import datetime
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import admin_stats
from chardata.models import AdminSnapshot, UsageHit

# Whatever data there is, a tab read from its snapshot stays under this
QUERIES_FROM_A_SNAPSHOT = 8


class _Staff(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.boss = User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid')
        self.client.force_login(self.boss)

    def usage(self, day, n, **look):
        line = dict({'design': 'atelier', 'theme': 'light', 'theme_mode': 'auto',
                     'device': 'desktop', 'language': 'en', 'game_version': 'dofus3'}, **look)
        UsageHit.objects.create(day=day, count=n, **line)


class TheSnapshotIsReadWithoutRecomputingTests(_Staff):

    def test_a_snapshot_made_since_midnight_is_read_without_recomputing(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot('solver:30d:all', {'kept': 7})
        fake = mock.Mock(return_value={'kept': 0})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            data, _made = admin_stats.section('solver', period, None)
        fake.assert_not_called()
        self.assertEqual({'kept': 7}, data)

    def test_a_snapshot_made_before_midnight_is_computed_again_and_stored(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot('solver:30d:all', {'kept': 7},
                                   made=admin_stats.last_midnight() - datetime.timedelta(minutes=1))
        fake = mock.Mock(return_value={'kept': 9})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            self.assertEqual({'kept': 9}, admin_stats.section('solver', period, None)[0])
            self.assertEqual({'kept': 9}, admin_stats.section('solver', period, None)[0])
        self.assertEqual(1, fake.call_count)

    def test_a_stale_snapshot_is_served_while_another_request_rebuilds_it(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot('solver:30d:all', {'kept': 7},
                                   made=admin_stats.last_midnight() - datetime.timedelta(hours=3))
        cache.add('admin_snapshot_lock:solver:30d:all', 1)
        fake = mock.Mock(return_value={'kept': 9})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            self.assertEqual({'kept': 7}, admin_stats.section('solver', period, None)[0])
        fake.assert_not_called()

    def test_the_page_reads_the_snapshot_and_says_when_it_was_made(self):
        made = timezone.now().replace(microsecond=0)
        admin_stats.store_snapshot('solver:6m:all', admin_stats.solver(
            admin_stats.resolve_period('6m'), None), made=made)
        fake = mock.Mock()
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            page = self.client.get('/admin-tools/', {'tab': 'solver'})
        fake.assert_not_called()
        self.assertContains(page, made.astimezone(admin_stats.SNAPSHOT_ZONE).strftime('%d/%m %H:%M'))

    def test_refresh_computes_the_tab_again(self):
        admin_stats.store_snapshot('solver:6m:all', {'hits': [], 'misses': [], 'hit_rate': 1,
                                                     'no_solution': []})
        with mock.patch.object(admin_stats, 'solver', wraps=admin_stats.solver) as solver, \
                mock.patch.dict(admin_stats.SECTIONS, {'solver': admin_stats.solver}):
            self.client.get('/admin-tools/', {'tab': 'solver', 'refresh': '1'})
            self.assertEqual(1, solver.call_count)

    def test_a_custom_range_is_never_stored(self):
        period = admin_stats.resolve_period(start='2026-03-05', end='2026-03-20')
        admin_stats.section('solver', period, None)
        self.assertFalse(AdminSnapshot.objects.exists())

    def test_a_snapshot_gives_back_the_dates_and_numbers_it_was_given(self):
        data = {'since': datetime.date(2026, 11, 8), 'rows': [('a', 1, 2.5)], 'none': None}
        admin_stats.store_snapshot('x', data)
        self.assertEqual({'since': datetime.date(2026, 11, 8), 'rows': [['a', 1, 2.5]],
                          'none': None}, admin_stats.read_snapshot('x')[0])

    def test_the_midnight_is_paris_midnight(self):
        winter = datetime.datetime(2026, 12, 3, 23, 30, tzinfo=datetime.timezone.utc)
        self.assertEqual(datetime.datetime(2026, 12, 4, 0, 0),
                         admin_stats.last_midnight(winter).replace(tzinfo=None))
        summer = datetime.datetime(2026, 7, 3, 21, 59, tzinfo=datetime.timezone.utc)
        self.assertEqual(datetime.datetime(2026, 7, 3, 0, 0),
                         admin_stats.last_midnight(summer).replace(tzinfo=None))


class TheNightlyJobTests(_Staff):

    def test_the_job_stores_every_planned_section_then_skips_the_fresh_ones(self):
        out = StringIO()
        call_command('build_admin_snapshot', stdout=out)
        planned = len(admin_stats.snapshot_plan()) * len(admin_stats.SECTIONS)
        self.assertEqual(planned, AdminSnapshot.objects.exclude(key='preview_cache').count())
        self.assertTrue(AdminSnapshot.objects.filter(key='preview_cache').exists())
        self.assertIn('%d stored, 0 already fresh' % planned, out.getvalue())
        out = StringIO()
        call_command('build_admin_snapshot', stdout=out)
        self.assertIn('0 stored, %d already fresh' % planned, out.getvalue())

    def test_after_the_job_each_planned_tab_reads_without_computing(self):
        call_command('build_admin_snapshot', stdout=StringIO())
        fakes = {name: mock.Mock() for name in admin_stats.SECTIONS}
        with mock.patch.dict(admin_stats.SECTIONS, fakes):
            for tab in ('overview', 'versions', 'community', 'pages', 'usage', 'imports', 'solver'):
                with self.subTest(tab=tab):
                    self.assertEqual(200, self.client.get('/admin-tools/', {'tab': tab}).status_code)
        for name, fake in fakes.items():
            fake.assert_not_called()


class ThePageQueryCountIsBoundedTests(_Staff):

    def test_a_tab_read_from_its_snapshot_runs_a_bounded_number_of_queries(self):
        call_command('build_admin_snapshot', stdout=StringIO())
        for tab in ('overview', 'versions', 'community', 'pages', 'usage', 'imports', 'solver'):
            with self.subTest(tab=tab):
                cache.clear()
                with CaptureQueriesContext(connection) as queries:
                    self.client.get('/admin-tools/', {'tab': tab, 'fragment': '1'})
                self.assertLessEqual(len(queries), QUERIES_FROM_A_SNAPSHOT)

    def test_the_usage_section_query_count_does_not_grow_with_the_data(self):
        period = admin_stats.resolve_period('30d')
        with CaptureQueriesContext(connection) as empty:
            admin_stats.usage(period, None)
        today = timezone.localdate()
        for d in range(20):
            for design in ('atelier', 'classic', 'enhanced'):
                self.usage(today - datetime.timedelta(days=d), 3, design=design,
                           device=('phone', 'desktop')[d % 2])
        with CaptureQueriesContext(connection) as full:
            admin_stats.usage(period, None)
        self.assertEqual(len(empty), len(full))


class TheUsageSharesSumTo100Tests(_Staff):

    def test_every_split_adds_up_to_100(self):
        today = timezone.localdate()
        self.usage(today, 7, design='classic', theme='dark', theme_mode='chosen', device='phone',
                   language='fr')
        self.usage(today, 5, design='enhanced', language='', game_version='retro')
        self.usage(today, 1, device='tablet', language='de')
        data = admin_stats.usage(admin_stats.resolve_period('7d'), None)
        self.assertEqual(13, data['total'])
        for name in ('designs', 'themes', 'theme_modes', 'devices', 'languages', 'versions', 'looks'):
            with self.subTest(split=name):
                self.assertAlmostEqual(100.0, sum(row['share'] for row in data[name]), places=6)
                self.assertEqual(13, sum(row['count'] for row in data[name]))
        for line in data['design_by_device']:
            if line['total']:
                self.assertAlmostEqual(100.0, sum(row['share'] for row in line['designs']), places=6)
        self.assertEqual(['atelier', 'enhanced', 'classic'], [row['key'] for row in data['designs']])
        self.assertEqual([1, 5, 7], [row['count'] for row in data['designs']])
        self.assertIn('', [row['key'] for row in data['languages']])

    def test_a_version_filter_counts_that_version_only(self):
        today = timezone.localdate()
        self.usage(today, 4, game_version='retro')
        self.usage(today, 6)
        self.assertEqual(4, admin_stats.usage(admin_stats.resolve_period('7d'), 'retro')['total'])

    def test_the_tab_says_since_when_it_counts_and_draws_each_split(self):
        self.usage(timezone.localdate() - datetime.timedelta(days=2), 3, theme='dark')
        self.usage(timezone.localdate(), 1, design='classic')
        html = self.client.get('/admin-tools/', {'tab': 'usage', 'period': '7d'}).content.decode()
        since = (timezone.localdate() - datetime.timedelta(days=2))
        self.assertIn('Counting since', html)
        self.assertIn(str(since.year), html)
        self.assertEqual(6, html.count('class="admin-split"'))
        self.assertIn('New design', html)
        self.assertIn('75.0%', html)

    def test_before_the_first_count_the_tab_says_nothing_is_counted_yet(self):
        html = self.client.get('/admin-tools/', {'tab': 'usage', 'fragment': '1'}).content.decode()
        self.assertIn('Nothing counted yet', html)
        self.assertNotIn('admin-split', html)
