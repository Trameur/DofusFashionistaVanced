# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A worker that stalls past the dead line keeps the run it claimed: the next run of the search belongs to the next worker."""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from chardata import long_search
from chardata.models import LongSearch, LongSearchLease
from chardata.tests_wakfu_searches_go_through_the_queue_of_every_game import (
    ANY_LANE, STANDARD_LANE, _QueueCase)


class AWorkerThatLostItsSearchTests(_QueueCase):
    def setUp(self):
        super().setUp()
        self.job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)

    def stalled(self):
        """The search of a worker that gave no beat for too long."""
        LongSearch.objects.filter(pk=self.job.pk).update(
            beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))

    def lost(self):
        """(the job as a stalled worker holds it, as the worker that runs it now holds it)."""
        stale = long_search.claim_next(STANDARD_LANE)
        self.stalled()
        again = long_search.claim_next(ANY_LANE)
        self.assertEqual((self.job.pk, 1, 2), (again.pk, stale.tries, again.tries))
        return stale, again

    def row(self):
        self.job.refresh_from_db()
        return self.job.state, self.job.lane, self.job.tries

    def test_a_worker_that_wakes_before_its_run_solves_and_stores_nothing(self):
        stale, again = self.lost()
        with self.solver(self.better(value=50.0)) as run:
            long_search.run(stale)
        run.assert_not_called()
        self.assertEqual((LongSearch.RUNNING, ANY_LANE, 2), self.row())
        self.assertEqual(10.0, self.held().value)
        with self.solver(self.better()):
            long_search.run(again)
        self.assertEqual((LongSearch.FOUND, ANY_LANE, 2), self.row())
        self.assertEqual(20.0, self.held().value)

    def test_a_worker_that_stalls_inside_its_claim_keeps_the_number_of_its_run(self):
        start = long_search._start
        taken = []

        def stall(*asked):
            started = start(*asked)
            if not taken:
                taken.append(None)
                self.stalled()
                taken.append(long_search.claim_next(ANY_LANE))
            return started

        with mock.patch.object(long_search, '_start', stall):
            stale = long_search.claim_next(STANDARD_LANE)
        self.assertEqual((1, 2), (stale.tries, taken[1].tries))

    def test_a_worker_that_wakes_after_the_next_run_ended_leaves_the_search_asked_since(self):
        start = long_search._start
        asked_since = []

        def stall(*asked):
            started = start(*asked)
            if not asked_since:
                asked_since.append(None)
                self.stalled()
                again = long_search.claim_next(ANY_LANE)
                with self.solver(self.better()):
                    long_search.run(again)
                self.client.post(self.path('searchagain'))
                asked_since.append(long_search.latest(self.char))
            return started

        with mock.patch.object(long_search, '_start', stall):
            long_search.claim_next(STANDARD_LANE)
        self.assertEqual([(self.job.pk, LongSearch.FOUND), (asked_since[1].pk, LongSearch.QUEUED)],
                         list(LongSearch.objects.order_by('id').values_list('pk', 'state')))

    def test_an_older_search_that_starts_drops_the_later_ones_of_its_build(self):
        LongSearch.objects.create(char=self.char, level='standard', scale=1, visitor='v',
                                  created=timezone.now(), seen=timezone.now())
        self.assertEqual(self.job.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.assertEqual([self.job.pk], list(LongSearch.objects.values_list('pk', flat=True)))

    def taken_over(self):
        """The standard lane goes to another worker, its last one having given no beat for too long."""
        LongSearchLease.objects.filter(pk=STANDARD_LANE + 1).update(
            beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))
        self.assertTrue(long_search.hold_lease('next', STANDARD_LANE))

    def test_a_worker_that_wakes_without_its_lane_leaves_the_search_running_there(self):
        hold = long_search.hold_lease

        def stall(holder, lane):
            held = hold(holder, lane)
            if holder == 'next':
                return held
            self.taken_over()
            self.assertEqual(self.job.pk, long_search.claim_next(STANDARD_LANE, 'next').pk)
            return held

        with mock.patch.object(long_search, 'hold_lease', stall), \
                mock.patch.object(long_search, 'run') as run:
            self.assertFalse(long_search.work_once('standard', STANDARD_LANE))
        run.assert_not_called()
        self.assertEqual((LongSearch.RUNNING, STANDARD_LANE, 1), self.row())

    def test_a_worker_that_loses_its_lane_before_its_claim_starts_nothing(self):
        startable = long_search.startable

        def stall(lane):
            found = startable(lane)
            self.taken_over()
            return found

        with mock.patch.object(long_search, 'startable', stall), \
                mock.patch.object(long_search, 'run') as run:
            self.assertFalse(long_search.work_once('standard', STANDARD_LANE))
        run.assert_not_called()
        self.assertEqual((LongSearch.QUEUED, None, 0), self.row())

    def test_a_search_back_in_the_queue_stops_the_solver_of_its_lost_run(self):
        stale = long_search.claim_next(STANDARD_LANE)
        self.stalled()
        long_search.expire()
        self.assertEqual((LongSearch.QUEUED, None, 1), self.row())
        with mock.patch.object(long_search, 'stop_solver') as stop:
            long_search._Beat('standard', stale).tick()
        stop.assert_called_once_with()

    def test_the_beat_of_a_lost_run_stops_its_solver_and_not_the_new_one(self):
        stale, again = self.lost()
        with mock.patch.object(long_search, 'stop_solver') as stop:
            long_search._Beat('any', again).tick()
            stop.assert_not_called()
            self.stalled()
            before = LongSearch.objects.get(pk=self.job.pk).beat
            long_search._Beat('standard', stale).tick()
            stop.assert_called_once_with()
        self.assertEqual(before, LongSearch.objects.get(pk=self.job.pk).beat)

    def test_a_lost_run_leaves_the_threads_of_the_new_one(self):
        stale, again = self.lost()
        long_search._record_threads(again, [2])
        long_search._record_threads(stale, [8])
        self.assertEqual(2, LongSearch.objects.get(pk=self.job.pk).threads)
