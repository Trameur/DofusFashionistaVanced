# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest import mock

from django.core.cache import caches
from django.db import connection
from django.test.utils import CaptureQueriesContext

from chardata import gallery_filters, wakfu_builds, wakfu_solution
from chardata.inventory_changes import note_change
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.tests_the_wakfu_gallery_and_lists_show_wakfu_builds import SharedWakfuCase
from chardata.wakfu_solution_for_tests import make_solution


class TheWakfuGalleryReusesTheSetsItsFiltersCheckedTests(SharedWakfuCase):

    def setUp(self):
        super().setUp()
        for name in ('fights', 'best_turn'):
            caches[name].clear()
            self.addCleanup(caches[name].clear)

    def gallery(self, **filters):
        answer = self.client.get('/wakfu/sharedbuilds/', filters, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, answer.status_code)
        return answer

    def ids(self, answer):
        return [entry['char'].pk for entry in answer.context['builds']]

    def test_one_check_also_serves_another_filter_and_the_next_worker(self):
        tank = self.tank()
        tank.level = 183
        tank.save()
        lost = self.tank()
        stored = make_solution(lost, preset='tank')
        stored.item_per_slot['HEAD'] = 999999999
        set_minimal_solution(lost, stored)
        filters = dict(role='tank', min_level=110, max_level=110, hide_invalid=1)
        with mock.patch.object(wakfu_builds, 'filter_facts', wraps=wakfu_builds.filter_facts) as check:
            with CaptureQueriesContext(connection) as queries:
                cold = self.gallery(**filters)
            table = connection.ops.quote_name(Char._meta.db_table)
            field = connection.ops.quote_name('game_version')
            selects = [q['sql'].split(' FROM ')[0] for q in queries]
            self.assertEqual(3, sum('%s.%s' % (table, field) in sql and 'COUNT(' not in sql for sql in selects))
            self.assertEqual([tank.pk], self.ids(cold))
            self.assertEqual(3, check.call_count)
            caches['best_turn'].clear()
            with mock.patch.object(wakfu_solution, 'read', wraps=wakfu_solution.read) as read:
                with CaptureQueriesContext(connection) as warm_queries:
                    warm = self.gallery(**filters)
            warm_selects = [q['sql'].split(' FROM ')[0] for q in warm_queries]
            self.assertEqual(1, sum('%s.%s' % (table, field) in sql for sql in warm_selects))
            read.assert_not_called()
            self.assertEqual(self.ids(cold), self.ids(warm))
            for answer in (cold, warm):
                self.assertContains(answer, 'data-build-level="110"')
                self.assertContains(answer, '>Tank<')
            caches['default'].clear()
            self.assertEqual([lost.pk, tank.pk], self.ids(self.gallery(role='tank')))
            self.assertEqual([], self.ids(self.gallery(min_level=111)))
            self.assertEqual(3, check.call_count)

    def test_a_save_inventory_change_and_new_catalogue_each_expire_the_facts(self):
        self.assertEqual([], self.ids(self.gallery(role='tank')))
        with mock.patch.object(wakfu_builds, 'filter_facts', wraps=wakfu_builds.filter_facts) as check:
            set_minimal_solution(self.char, make_solution(self.char, preset='tank'))
            self.assertEqual([self.char.pk], self.ids(self.gallery(role='tank')))
            self.assertEqual(1, check.call_count)
            note_change(self.owner, 'wakfu')
            self.assertEqual([self.char.pk], self.ids(self.gallery(role='tank')))
            self.assertEqual(2, check.call_count)
            with mock.patch.object(gallery_filters, 'data_revision', return_value='next'):
                self.assertEqual([self.char.pk], self.ids(self.gallery(role='tank')))
            self.assertEqual(3, check.call_count)

    def test_a_slow_first_walk_still_returns_the_complete_second_page_in_order(self):
        tank = self.tank()
        Char.objects.bulk_create([
            Char(owner=self.owner, name='Azure %d' % n, char_name='Azure', char_class='Iop',
                 char_build='', level=183, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
                 options=tank.options, inclusions=b'', exclusions=b'', minimal_solution=tank.minimal_solution,
                 link_shared=True, game_version='wakfu') for n in range(28)])
        expected = list(Char.objects.exclude(pk=self.char.pk).order_by(
            '-created_time', '-modified_time', '-id').values_list('pk', flat=True))
        with mock.patch.object(wakfu_builds, 'filter_facts', wraps=wakfu_builds.filter_facts) as check, \
                mock.patch('chardata.turn_limits.cpu_clock', side_effect=lambda: check.call_count / 8):
            second = self.gallery(role='tank', page=2)
            self.assertTrue(second.context['complete'])
            self.assertEqual(expected[24:], self.ids(second))
            self.assertEqual(expected[:24], self.ids(self.gallery(role='tank')))
            self.assertEqual(30, check.call_count)
