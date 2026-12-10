# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The staff page reads each section from a snapshot of the live period, and its Usage tab shares add up."""
import datetime
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import admin_stats, admin_tools_view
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


def at(when):
    return mock.patch('django.utils.timezone.now', return_value=when)


UTC = datetime.timezone.utc


class TheSnapshotIsReadWithoutRecomputingTests(_Staff):

    def key(self, period_key='30d', name='solver'):
        return admin_stats.snapshot_key(name, admin_stats.resolve_period(period_key), None)

    def test_a_snapshot_of_the_live_period_is_read_without_recomputing(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot(self.key(), {'kept': 7}, period)
        fake = mock.Mock(return_value={'kept': 0})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            data, _made = admin_stats.section('solver', period, None)
        fake.assert_not_called()
        self.assertEqual({'kept': 7}, data)

    def test_a_snapshot_of_another_period_is_computed_again_and_stored(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot(self.key(), {'kept': 7}, admin_stats.resolve_period(
            start=(period.start - datetime.timedelta(days=1)).isoformat(),
            end=(period.end - datetime.timedelta(days=1)).isoformat()))
        fake = mock.Mock(return_value={'kept': 9})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            self.assertEqual({'kept': 9}, admin_stats.section('solver', period, None)[0])
            self.assertEqual({'kept': 9}, admin_stats.section('solver', period, None)[0])
        self.assertEqual(1, fake.call_count)

    def test_a_rebuild_between_paris_and_utc_midnight_is_stale_after_utc_midnight(self):
        # 00:30 in Paris on 4 Dec is still 3 Dec for the periods, which end on the day before
        night = datetime.datetime(2026, 12, 3, 23, 30, tzinfo=UTC)
        fake = mock.Mock(side_effect=lambda period, version: {'end': period.end})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            with at(night):
                admin_stats.section('solver', admin_stats.resolve_period('7d'), None)
            with at(night + datetime.timedelta(minutes=20)):
                data, _made = admin_stats.section('solver', admin_stats.resolve_period('7d'), None)
            self.assertEqual(datetime.date(2026, 12, 2), data['end'])
            self.assertEqual(1, fake.call_count)
            with at(datetime.datetime(2026, 12, 4, 0, 5, tzinfo=UTC)):
                data, _made = admin_stats.section('solver', admin_stats.resolve_period('7d'), None)
        self.assertEqual(2, fake.call_count)
        self.assertEqual(datetime.date(2026, 12, 3), data['end'])

    def test_a_stale_snapshot_is_served_while_another_request_rebuilds_it(self):
        period = admin_stats.resolve_period('30d')
        yesterday = admin_stats.resolve_period(
            start=(period.start - datetime.timedelta(days=1)).isoformat(),
            end=(period.end - datetime.timedelta(days=1)).isoformat())
        admin_stats.store_snapshot(self.key(), {'kept': 7}, yesterday)
        cache.add('admin_snapshot_lock:' + self.key(), 1)
        fake = mock.Mock(return_value={'kept': 9})
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            self.assertEqual({'kept': 7}, admin_stats.section('solver', period, None)[0])
        fake.assert_not_called()

    def test_a_failed_rebuild_serves_the_stale_snapshot_with_its_date_and_logs(self):
        period = admin_stats.resolve_period('30d')
        yesterday = admin_stats.resolve_period(
            start=(period.start - datetime.timedelta(days=1)).isoformat(),
            end=(period.end - datetime.timedelta(days=1)).isoformat())
        made = timezone.now() - datetime.timedelta(days=1)
        admin_stats.store_snapshot(self.key(), {'kept': 7}, yesterday, made=made)
        fake = mock.Mock(side_effect=RuntimeError('database went away'))
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}), \
                self.assertLogs('chardata.admin_stats', 'WARNING') as logs:
            data, shown = admin_stats.section('solver', period, None)
        self.assertEqual({'kept': 7}, data)
        self.assertEqual(admin_stats.stamp(made), shown)
        self.assertIn('rebuild failed', logs.output[0])
        self.assertTrue(cache.add('admin_snapshot_lock:' + self.key(), 1))

    def test_a_snapshot_of_another_shape_version_is_never_read(self):
        period = admin_stats.resolve_period('30d')
        admin_stats.store_snapshot(self.key(), {'old': 'shape'}, period)
        fake = mock.Mock(return_value={'new': 'shape'})
        with mock.patch.object(admin_stats, 'SNAPSHOT_VERSION', admin_stats.SNAPSHOT_VERSION + 1), \
                mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            self.assertTrue(self.key().startswith('v%d:' % admin_stats.SNAPSHOT_VERSION))
            self.assertEqual({'new': 'shape'}, admin_stats.section('solver', period, None)[0])
        fake.assert_called_once()

    def test_the_page_reads_the_snapshot_and_says_when_it_was_made(self):
        made = timezone.now().replace(microsecond=0)
        period = admin_stats.resolve_period('6m')
        admin_stats.store_snapshot(self.key('6m'), admin_stats.solver(period, None), period, made=made)
        fake = mock.Mock()
        with mock.patch.dict(admin_stats.SECTIONS, {'solver': fake}):
            page = self.client.get('/admin-tools/', {'tab': 'solver'})
        fake.assert_not_called()
        self.assertContains(page, made.astimezone(admin_stats.STAMP_ZONE).strftime('%d/%m %H:%M'))

    def test_refresh_computes_the_tab_again(self):
        admin_stats.store_snapshot(self.key('6m'), {'hits': [], 'misses': [], 'hit_rate': 1,
                                                    'no_solution': []},
                                   admin_stats.resolve_period('6m'))
        with mock.patch.object(admin_stats, 'solver', wraps=admin_stats.solver) as solver, \
                mock.patch.dict(admin_stats.SECTIONS, {'solver': admin_stats.solver}):
            self.client.get('/admin-tools/', {'tab': 'solver', 'refresh': '1'})
            self.assertEqual(1, solver.call_count)

    def test_a_custom_range_is_never_stored(self):
        period = admin_stats.resolve_period(start='2026-03-05', end='2026-03-20')
        admin_stats.section('solver', period, None)
        self.assertFalse(AdminSnapshot.objects.exists())

    def test_a_snapshot_gives_back_the_dates_numbers_and_period_it_was_given(self):
        data = {'since': datetime.date(2026, 11, 8), 'rows': [('a', 1, 2.5)], 'none': None}
        period = admin_stats.resolve_period('7d')
        admin_stats.store_snapshot('x', data, period)
        stored = admin_stats.read_snapshot('x')
        self.assertEqual({'since': datetime.date(2026, 11, 8), 'rows': [['a', 1, 2.5]],
                          'none': None}, stored[0])
        self.assertEqual(admin_stats.bounds(period), stored[2])


class TheDataStampIsParisTimeOnEveryTabTests(_Staff):

    def test_every_tab_stamps_its_data_in_paris_time(self):
        # 12:34 UTC is 13:34 in Paris in winter and 14:34 in summer
        now = timezone.now().replace(hour=12, minute=34, second=0, microsecond=0)
        paris = now.astimezone(admin_stats.STAMP_ZONE).strftime('%d/%m %H:%M')
        utc = now.strftime('%d/%m %H:%M')
        tabs = [name for name, _label in admin_tools_view.TABS if name != 'history']
        with at(now), mock.patch.object(admin_tools_view, '_preview_cache', return_value=None):
            for tab in tabs:
                with self.subTest(tab=tab):
                    html = self.client.get('/admin-tools/', {'tab': tab, 'fragment': '1'}).content.decode()
                    self.assertIn('data-generated="%s"' % paris, html)
                    self.assertNotIn('data-generated="%s"' % utc, html)


class TheChartsSurviveAMissingKeyTests(TestCase):

    def test_each_tab_draws_its_charts_from_sections_that_lack_keys(self):
        for tab in admin_tools_view.TAB_SECTIONS:
            for data in ({}, {name: {} for name in admin_stats.SECTIONS}):
                with self.subTest(tab=tab, sections=bool(data)):
                    charts = admin_tools_view._charts(tab, data)
                    self.assertTrue(all(chart in ('', {}) for chart in charts.values()), charts)


class ThePreviewCacheReportIsNotSnapshottedTests(_Staff):

    REPORT = {'baked': 3, 'expected': 3, 'missing': [], 'missing_total': 0, 'can_bake': False}

    def test_the_report_is_kept_a_few_minutes_in_the_process_and_never_stored(self):
        with mock.patch('chardata.character_assets.cache_report',
                        side_effect=lambda: dict(self.REPORT)) as report:
            self.assertTrue(admin_tools_view._preview_cache()['ok'])
            admin_tools_view._preview_cache()
            self.assertEqual(1, report.call_count)
            admin_tools_view._preview_cache(refresh=True)
            self.assertEqual(2, report.call_count)
        self.assertFalse(AdminSnapshot.objects.exists())

    def test_a_report_kept_for_one_cache_folder_is_not_served_for_another(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch(
                'chardata.character_assets.cache_report',
                side_effect=lambda: dict(self.REPORT)) as report:
            admin_tools_view._preview_cache()
            with override_settings(CHARACTER_CACHE_DIR=empty):
                admin_tools_view._preview_cache()
        self.assertEqual(2, report.call_count)

    def test_a_report_without_the_expected_skins_is_not_kept(self):
        partial = {'baked': 0, 'expected': None, 'missing': [], 'can_bake': False}
        with mock.patch('chardata.character_assets.cache_report',
                        side_effect=lambda: dict(partial)) as report:
            admin_tools_view._preview_cache()
            admin_tools_view._preview_cache()
        self.assertEqual(2, report.call_count)


class TheNightlyJobTests(_Staff):

    def test_the_job_stores_every_planned_section_then_skips_the_fresh_ones(self):
        out = StringIO()
        call_command('build_admin_snapshot', stdout=out)
        planned = len(admin_stats.snapshot_plan()) * len(admin_stats.SECTIONS)
        self.assertEqual(planned, AdminSnapshot.objects.count())
        self.assertIn('%d stored, 0 already fresh' % planned, out.getvalue())
        out = StringIO()
        call_command('build_admin_snapshot', stdout=out)
        self.assertIn('0 stored, %d already fresh' % planned, out.getvalue())

    def test_the_job_drops_the_snapshots_of_another_shape_version(self):
        period = admin_stats.resolve_period('30d')
        AdminSnapshot.objects.create(key='solver:30d:all', made=timezone.now(), payload='{}')
        admin_stats.store_snapshot('v%d:solver:30d:all' % (admin_stats.SNAPSHOT_VERSION + 1), {}, period)
        call_command('build_admin_snapshot', stdout=StringIO())
        prefix = 'v%d:' % admin_stats.SNAPSHOT_VERSION
        self.assertFalse(AdminSnapshot.objects.exclude(key__startswith=prefix).exists())

    def test_the_job_rebuilds_the_snapshots_once_the_day_changes(self):
        night = datetime.datetime(2026, 12, 3, 23, 30, tzinfo=UTC)
        with at(night):
            call_command('build_admin_snapshot', stdout=StringIO())
        out = StringIO()
        with at(datetime.datetime(2026, 12, 4, 0, 7, tzinfo=UTC)):
            call_command('build_admin_snapshot', stdout=out)
        planned = len(admin_stats.snapshot_plan()) * len(admin_stats.SECTIONS)
        self.assertIn('%d stored, 0 already fresh' % planned, out.getvalue())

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
        today = admin_stats.last_full_day()
        for d in range(20):
            for design in ('atelier', 'classic', 'enhanced'):
                self.usage(today - datetime.timedelta(days=d), 3, design=design,
                           device=('phone', 'desktop')[d % 2])
        with CaptureQueriesContext(connection) as full:
            admin_stats.usage(period, None)
        self.assertEqual(len(empty), len(full))


class TheUsageSharesSumTo100Tests(_Staff):

    def test_every_split_adds_up_to_100(self):
        today = admin_stats.last_full_day()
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
        today = admin_stats.last_full_day()
        self.usage(today, 4, game_version='retro')
        self.usage(today, 6)
        self.assertEqual(4, admin_stats.usage(admin_stats.resolve_period('7d'), 'retro')['total'])

    def test_the_tab_says_since_when_it_counts_and_draws_each_split(self):
        self.usage(admin_stats.last_full_day() - datetime.timedelta(days=2), 3, theme='dark')
        self.usage(admin_stats.last_full_day(), 1, design='classic')
        html = self.client.get('/admin-tools/', {'tab': 'usage', 'period': '7d'}).content.decode()
        since = (admin_stats.last_full_day() - datetime.timedelta(days=2))
        self.assertIn('Counting since', html)
        self.assertIn(str(since.year), html)
        self.assertEqual(6, html.count('class="admin-split"'))
        self.assertIn('New design', html)
        self.assertIn('75.0%', html)

    def test_before_the_first_count_the_tab_says_nothing_is_counted_yet(self):
        html = self.client.get('/admin-tools/', {'tab': 'usage', 'fragment': '1'}).content.decode()
        self.assertIn('Nothing counted yet', html)
        self.assertNotIn('admin-split', html)
