from datetime import timedelta
from unittest.mock import Mock, call, patch

from django.test import TestCase
from django.utils import timezone

from chardata import admin_stats as stats


class SnapshotTests(TestCase):
    def setUp(self):
        self.period = stats.resolve_period('7d')
        self.build = Mock(return_value={'figs': 12})
        self.enterContext(patch.object(stats, 'SECTIONS', {'overview': self.build}))
        self.enterContext(patch.object(stats, 'snapshot_plan', return_value=[('7d', None)]))
        self.enterContext(patch.object(stats, 'counted_versions', return_value=['dofus3']))
        self.key = stats.snapshot_key('overview', self.period, None)
        self.db = self.enterContext(patch.object(stats, 'connection', create=True))
        self.db.vendor = 'mysql'
        self.cursor = self.db.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = (0,)

    def store_old(self):
        day = self.period.end - timedelta(days=1)
        self.made = timezone.now() - timedelta(days=1)
        stats.store_snapshot(self.key, {'figs': 3}, stats.Period('7d', day, day), self.made)

    def test_requests_and_commands_try_the_same_lock_without_waiting(self):
        self.store_old()
        for force in (False, True):
            self.assertEqual(stats.section('overview', self.period, None, refresh=force),
                             ({'figs': 3}, stats.stamp(self.made)))
            self.assertEqual(stats.build_snapshots(force=force), (0, 1))
        self.build.assert_not_called()
        lock = self.cursor.execute.call_args.args[1][0]
        self.assertLessEqual(len(lock), 64)
        self.assertEqual(self.cursor.execute.call_args_list, [call('SELECT GET_LOCK(%s, 0)', [lock])] * 4)

    def test_a_missing_section_does_not_start_a_second_build(self):
        self.assertEqual(stats.section('overview', self.period, None), (None, None))
        self.build.assert_not_called()
        self.assertIsNone(stats.read_snapshot(self.key))

    def test_a_rebuild_completed_between_read_and_lock_is_reused(self):
        self.store_old()

        def acquired():
            stats.store_snapshot(self.key, {'figs': 8}, self.period)
            return (1,)

        self.cursor.fetchone.side_effect = acquired
        self.assertEqual(stats.section('overview', self.period, None)[0], {'figs': 8})
        self.build.assert_not_called()
        self.assert_released()

    def test_a_failed_refresh_unlocks_and_serves_the_old_figures(self):
        self.store_old()
        self.cursor.fetchone.return_value = (1,)
        self.build.side_effect = ValueError('bad row')
        with self.assertLogs(stats.logger, level='WARNING'):
            self.assertEqual(stats.section('overview', self.period, None, refresh=True)[0], {'figs': 3})
        self.assert_released()

    def test_a_cold_command_unlocks_and_the_page_reuses_its_work(self):
        self.cursor.fetchone.return_value = (1,)
        self.assertEqual(stats.build_snapshots(), (1, 0))
        self.assert_released()
        self.assertEqual(stats.section('overview', self.period, None)[0], {'figs': 12})
        self.build.assert_called_once()

    def assert_released(self):
        lock = self.cursor.execute.call_args_list[0].args[1]
        self.assertEqual(self.cursor.execute.call_args_list, [
            call('SELECT GET_LOCK(%s, 0)', lock), call('SELECT RELEASE_LOCK(%s)', lock)])

    def test_sqlite_keeps_the_local_lock_for_stale_sections(self):
        self.db.vendor = 'sqlite'
        self.store_old()
        with patch.object(stats.cache, 'add', return_value=False):
            self.assertEqual(stats.section('overview', self.period, None)[0], {'figs': 3})
            self.assertEqual(stats.section('overview', self.period, None, refresh=True)[0], {'figs': 12})
        self.db.cursor.assert_not_called()
