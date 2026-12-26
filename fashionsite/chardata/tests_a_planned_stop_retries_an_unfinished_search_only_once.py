# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest import mock

from django.test import TestCase

from chardata import long_search
from chardata.management.commands.long_search_worker import _stop
from chardata.models import LongSearch
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import _LongMixin


class PlannedStopTests(_LongMixin, TestCase):

    def interrupt(self, job, stored=False):
        def stop(held, free_versions):
            self.assertEqual(job.pk, held.pk)
            if stored:
                self.assertTrue(long_search.mark_stored(held))
            _stop(15, None)

        with mock.patch.object(long_search, 'close_old_connections'), \
                mock.patch.object(long_search, '_Beat'), \
                mock.patch.object(long_search, 'run', side_effect=stop), \
                mock.patch.object(long_search, 'stop_solver'), self.assertRaises(SystemExit):
            long_search.work_once('test-worker')
        long_search.boot()
        job.refresh_from_db()

    def test_a_first_attempt_keeps_its_place_and_the_next_interruption_ends_it(self):
        job = self.queue(self.build())
        user, client = self.other('waiting')
        second = self.build()
        second.owner = user
        second.save()
        self.queue(second, client=client)
        created = job.created
        self.interrupt(job)
        self.assertEqual((LongSearch.QUEUED, 1, created, None, None, None),
                         (job.state, job.tries, job.created, job.lane, job.started, job.beat))
        self.interrupt(job)
        self.assertEqual((LongSearch.FAILED, 2), (job.state, job.tries))

    def test_a_committed_result_is_never_retried(self):
        job = self.queue(self.build())
        self.interrupt(job, stored=True)
        self.assertEqual((LongSearch.FOUND, 1, job.beat), (job.state, job.tries, job.finished))
