# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The sidebar counters: same numbers as a count per version, grouped queries, refreshed at most hourly, off the page path."""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Sum
from django.test import TestCase
from django.utils import timezone

from chardata import site_stats
from chardata.context_processors import ACTIVE_GAME_VERSIONS, site_stats as context
from chardata.models import Char, SiteSetting, SolutionCounter


def _char(owner, version, shared=False, deleted=False, equipment=b'x'):
    return Char.objects.create(
        name='p', char_name='c', char_class='Iop', char_build='', level=200,
        minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
        inclusions=b'', exclusions=b'', minimal_solution=equipment, owner=owner, game_version=version,
        link_shared=shared, deleted=deleted)


def _per_version_reference():
    """The numbers the old footer computed, one set of queries per version."""
    out = {}
    for slug, label in ACTIVE_GAME_VERSIONS:
        characters = Char.objects.filter(game_version=slug).count()
        shared = Char.objects.filter(link_shared=True, deleted=False, game_version=slug).exclude(
            minimal_solution=b'').count()
        runs = (SolutionCounter.objects.filter(game_version=slug)
                .aggregate(t=Sum('get_count'))['t']) or 0
        if characters or shared or runs:
            out[label] = (characters, shared, runs)
    return out


class TheSiteStatsTests(TestCase):

    def setUp(self):
        cache.delete(site_stats.CACHE_KEY)
        owner = User.objects.create_user('stats-owner', 's@test.local', 'pw-42-solid')
        User.objects.create_user('stats-other', 'o@test.local', 'pw-42-solid')
        versions = [slug for slug, _ in ACTIVE_GAME_VERSIONS]
        self.first, self.second, self.runs_only = versions[0], versions[1], versions[2]
        for shared, deleted in ((True, False), (True, True), (False, False), (True, False)):
            _char(owner, self.first, shared, deleted)
        _char(owner, self.second, True)
        _char(owner, self.second, True, equipment=b'')
        for i, (version, count) in enumerate(((self.first, 1200), (self.first, 34),
                                               (self.second, 7), (self.runs_only, 3))):
            SolutionCounter.objects.create(input_hash=i + 1, get_count=count, game_version=version)

    def _store(self, age_seconds, users=99):
        raw = site_stats.compute()
        raw['made'] = timezone.now().timestamp() - age_seconds
        raw['users'] = users
        SiteSetting.objects.update_or_create(key=site_stats.KEY, defaults={'value': json.dumps(raw)})

    def test_the_numbers_match_a_count_per_version(self):
        stats = context(None)
        got = {v['label']: (v['characters_n'], v['shared_builds_n'], v['solver_runs_n'])
               for v in stats['stat_per_version']}
        self.assertEqual(_per_version_reference(), got)
        self.assertEqual(2, stats['stat_users_n'])
        first = stats['stat_per_version'][0]
        self.assertEqual((4, 2, 1234),
                         (first['characters_n'], first['shared_builds_n'], first['solver_runs_n']))
        self.assertEqual((2, 1), tuple(stats['stat_per_version'][1][field]
                                       for field in ('characters_n', 'shared_builds_n')))

    def test_the_versions_keep_the_switcher_order(self):
        labels = [v['label'] for v in context(None)['stat_per_version']]
        order = [label for _, label in ACTIVE_GAME_VERSIONS]
        self.assertEqual(sorted(labels, key=order.index), labels)

    def test_computing_takes_four_queries_whatever_the_number_of_versions(self):
        with self.assertNumQueries(4):
            site_stats.compute()

    def test_a_page_reads_one_row_and_counts_nothing_when_the_row_is_fresh(self):
        self._store(age_seconds=60)
        with self.assertNumQueries(1):
            stats = context(None)
        self.assertEqual(99, stats['stat_users_n'])

    def test_a_second_page_in_the_same_process_reads_no_row(self):
        self._store(age_seconds=60)
        context(None)
        with self.assertNumQueries(0):
            context(None)

    def test_a_stale_row_is_served_and_refreshed_in_the_background(self):
        self._store(age_seconds=site_stats.REFRESH_SECONDS + site_stats.PAGE_GRACE_SECONDS + 1)
        with mock.patch.object(site_stats, '_start_background_refresh') as start:
            stats = context(None)
        self.assertEqual(99, stats['stat_users_n'])
        start.assert_called_once_with()

    def test_a_row_an_hour_old_waits_for_the_worker(self):
        self._store(age_seconds=site_stats.REFRESH_SECONDS + 1)
        with mock.patch.object(site_stats, '_start_background_refresh') as start:
            context(None)
        start.assert_not_called()

    def test_the_worker_refreshes_a_row_older_than_an_hour(self):
        self._store(age_seconds=site_stats.REFRESH_SECONDS + 1)
        self.assertTrue(site_stats.refresh_if_stale())
        raw = json.loads(SiteSetting.objects.get(key=site_stats.KEY).value)
        self.assertEqual(2, raw['users'])

    def test_the_worker_leaves_a_row_younger_than_an_hour(self):
        self._store(age_seconds=site_stats.REFRESH_SECONDS - 60)
        with self.assertNumQueries(1):
            self.assertFalse(site_stats.refresh_if_stale())

    def test_only_one_process_wins_the_refresh_of_a_stale_row(self):
        self._store(age_seconds=site_stats.REFRESH_SECONDS + 1)
        value = SiteSetting.objects.get(key=site_stats.KEY).value
        raw = json.loads(value)
        self.assertTrue(site_stats._claim(value, raw))
        self.assertFalse(site_stats._claim(value, raw))

    def test_the_worker_reads_the_row_at_most_once_a_minute(self):
        self._store(age_seconds=60)
        with mock.patch.object(site_stats, '_next_worker_check', 0.0):
            with self.assertNumQueries(1):
                site_stats.refresh_from_worker()
            with self.assertNumQueries(0):
                site_stats.refresh_from_worker()
