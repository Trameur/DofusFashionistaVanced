# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from chardata import long_search, solver_slots
from chardata.models import Char, LongSearch


@override_settings(EXPERIMENTS={'WAKFU': False})
class ClosedGameQueueTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().post('/', REMOTE_ADDR='192.0.2.17')
        self.request.user = User.objects.create_user('birch')
        long_search.hold_lease('any', 0)
        long_search.hold_lease('standard', 1)

    def build(self, game='dofus3'):
        return Char.objects.create(name='Wood', char_name='', char_class='Iop', level=120,
                                   owner=self.request.user, game_version=game, link_shared=False,
                                   minimum_stats=b'', stats_weight=b'', options=b'',
                                   inclusions=b'', exclusions=b'', minimal_solution=b'')

    def wakfu(self, state, scale=4):
        now = timezone.now()
        return LongSearch.objects.create(
            char=self.build('wakfu'), state=state, scale=scale,
            level='max' if scale > 1 else 'standard', visitor=long_search.visitor_of(self.request),
            address=long_search._sealed('192.0.2.17'),
            created=now - timedelta(minutes=2), started=now - timedelta(minutes=1),
            seen=now, beat=now, lane=0, finished=now if state in long_search.DONE else None)

    def test_active_rows_leave_both_queues_free(self):
        self.wakfu(LongSearch.RUNNING)
        self.wakfu(LongSearch.QUEUED)
        self.wakfu(LongSearch.QUEUED, 1)
        job, why = long_search.queue(self.request, self.build(), 'max', 4)
        self.assertIsNone(why)
        self.assertEqual((4, 0), (job.scale, long_search.ahead_of(job)))
        self.assertEqual([job], long_search.startable(0))
        with patch.object(long_search, 'STANDARD_QUEUE_CAP', 1):
            standard, why = long_search.queue(self.request, self.build(), 'standard', 1)
        self.assertIsNone(why)
        self.assertEqual(standard, long_search.claim_next(1))
        self.assertEqual(5, LongSearch.objects.count())

    def test_completed_and_retired_jobs_count_towards_neither_daily_limit(self):
        self.wakfu(LongSearch.FOUND)
        self.wakfu(LongSearch.CHANGED)
        with patch.object(long_search, 'DAILY_PER_VISITOR', 1), patch.object(
                long_search, 'DAILY_PER_ADDRESS', 1):
            job, why = long_search.queue(self.request, self.build(), 'max', 4)
        self.assertIsNone(why)
        self.assertEqual(4, job.scale)

    def test_standard_hits_are_shared_only_while_the_game_is_open(self):
        with patch.object(solver_slots, 'SOLVES_PER_CLIENT', 1):
            with self.settings(EXPERIMENTS={'WAKFU': True}):
                job, why = long_search.queue(self.request, self.build('wakfu'), 'standard', 1)
                self.assertIsNone(why)
                self.assertEqual(solver_slots.TOO_MANY, long_search.queue(
                    self.request, self.build(), 'standard', 1)[1])
            self.assertIsNone(long_search.queue(self.request, self.build(), 'standard', 1)[1])
            self.assertTrue(LongSearch.objects.filter(pk=job.pk).exists())

    def test_closed_searches_have_no_wait_and_boot_keeps_the_rows(self):
        for _ in range(long_search.PACE_LEAST):
            self.wakfu(LongSearch.FOUND)
        self.wakfu(LongSearch.QUEUED)
        job = self.wakfu(LongSearch.QUEUED)
        self.assertIsNone(long_search.wakfu_wait(job, timezone.now()))
        long_search.boot()
        job.refresh_from_db()
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.assertEqual(long_search.PACE_LEAST + 2, LongSearch.objects.count())
