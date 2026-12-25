# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A change of the Wakfu flag takes effect while the previous answers are still cached."""
from unittest import mock

from django.core.cache import cache
from django.test import RequestFactory

from chardata import admin_history, admin_stats, home_view, shared_builds_view
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase


class AWarmCacheFollowsTheGamesTheSiteServesTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(cache.clear)
        self.client.logout()
        self.char.link_shared = True
        self.char.save()
        self.detail = '/api/v1/shared-builds/%s/' % encode_char_id(self.char.pk)
        self.lists = ('/api/v1/shared-builds/?game_version=wakfu',
                      '/api/v1/tier-list/?game_version=wakfu')

    def test_closing_wakfu_hides_a_cached_list_ranking_and_detail(self):
        for path in self.lists + (self.detail,):
            self.assertContains(self.client.get(path), 'Braise')
        with wakfu_flag(False):
            for path in self.lists:
                self.assertNotContains(self.client.get(path), 'Braise')
            self.assertEqual(404, self.client.get(self.detail).status_code)

    def test_opening_wakfu_replaces_empty_answers(self):
        with wakfu_flag(False):
            for path in self.lists:
                self.assertNotContains(self.client.get(path), 'Braise')
        for path in self.lists:
            self.assertContains(self.client.get(path), 'Braise')

    def test_a_cache_hit_checks_the_game_of_the_current_row(self):
        with wakfu_flag(False):
            Char.objects.filter(pk=self.char.pk).update(game_version='dofus3')
            self.assertContains(self.client.get(self.detail), 'Braise')
            Char.objects.filter(pk=self.char.pk).update(game_version='wakfu')
            self.assertEqual(404, self.client.get(self.detail).status_code)

    def test_the_home_and_gallery_do_not_return_kept_rows_of_a_closed_game(self):
        request = RequestFactory().get('/wakfu/')
        request.game_version = 'wakfu'
        self.assertTrue(shared_builds_view.has_shared_builds('wakfu'))
        self.assertTrue(shared_builds_view.class_build_counts('wakfu'))
        row = dict(name='Braise', char_name='Braise', char_class='Iop', level=110,
                   creator='moon', encoded_char_id=encode_char_id(self.char.pk))
        with mock.patch.object(home_view, '_score_featured_builds', return_value=[row]):
            self.assertTrue(home_view.get_featured_builds(request, 'wakfu'))
        with wakfu_flag(False):
            self.assertFalse(shared_builds_view.has_shared_builds('wakfu'))
            self.assertEqual({}, shared_builds_view.class_build_counts('wakfu'))
            self.assertEqual([], home_view.get_featured_builds(request, 'wakfu'))

    def test_the_history_removes_the_wakfu_series_when_the_game_closes(self):
        from chardata.tests_the_admin_history_adds_what_happened_after_the_snapshot import (
            _snapshot, _store)
        _store(_snapshot())
        self.assertIn('v_wakfu', admin_history.payload()['live'])
        with wakfu_flag(False):
            closed = admin_history.payload()
            self.assertNotIn('v_wakfu', closed['live'])
            self.assertNotIn('v_wakfu', closed['series'])

    def test_the_staff_snapshot_cannot_keep_a_closed_game_in_the_top_builds(self):
        period = admin_stats.resolve_period('30d')

        def names():
            data, _made = admin_stats.section('community', period, None)
            return [row['name'] for row in data['top_builds']]

        self.assertIn('Braise', names())
        with wakfu_flag(False):
            self.assertNotIn('Braise', names())
