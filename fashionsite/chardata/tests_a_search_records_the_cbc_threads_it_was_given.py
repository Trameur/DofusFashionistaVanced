# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search run by a lane worker stores the most CBC threads one of its solves was given."""
import contextlib
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from chardata import long_search
from chardata.models import Char, LongSearch
from fashionistapulp import lpproblem


def giving(count):
    @contextlib.contextmanager
    def taker(_wanted):
        yield count
    return taker


class TheGrantedThreadsAreListedTests(SimpleTestCase):

    def test_each_solve_adds_the_threads_it_was_given(self):
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True):
            with lpproblem.threads_for(3, giving(2)) as granted:
                for _ in range(2):
                    with lpproblem._threads_taken():
                        pass
        self.assertEqual([2, 2], granted)

    def test_a_cbc_that_cannot_take_threads_lists_one(self):
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', False):
            with lpproblem.threads_for(3, giving(3)) as granted:
                with lpproblem._threads_taken() as threads:
                    self.assertEqual(1, threads)
        self.assertEqual([1], granted)

    def test_a_solve_outside_a_search_lists_nothing(self):
        with lpproblem.threads_for(3, giving(3)) as granted:
            pass
        with lpproblem._threads_taken() as threads:
            self.assertEqual(1, threads)
        self.assertEqual([], granted)


class TheWorkerStoresTheThreadsTests(TestCase):

    def setUp(self):
        super().setUp()
        char = Char.objects.create(
            name='Threads', char_name='threads', char_class='Iop', char_build='b', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
            inclusions=b'', exclusions=b'', minimal_solution=b'', link_shared=False,
            game_version='dofus3')
        now = timezone.now()
        self.job = LongSearch.objects.create(char=char, level='max', scale=4, visitor='v',
                                             created=now, seen=now)
        for patch in (mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True),
                      mock.patch.object(long_search, 'hold_lease', return_value=True),
                      mock.patch.object(long_search, '_Beat'),
                      mock.patch.object(long_search, 'claim_next', return_value=self.job)):
            patch.start()
            self.addCleanup(patch.stop)

    def work(self, solves, taker=giving(3)):
        def run(_job, _free_versions=False):
            for _ in range(solves):
                with lpproblem._threads_taken():
                    pass
        with mock.patch.object(long_search, 'run', side_effect=run), \
                mock.patch('chardata.solver_threads.take', taker):
            self.assertTrue(long_search.work_once('test-worker'))
        self.job.refresh_from_db()
        return self.job.threads

    def test_a_max_search_given_three_threads_stores_three(self):
        self.assertEqual(3, self.work(2))

    def test_a_search_held_to_one_thread_stores_one(self):
        self.assertEqual(1, self.work(1, giving(1)))

    def test_a_search_that_solved_nothing_stores_nothing(self):
        self.assertIsNone(self.work(0))

    def test_a_search_that_raised_stores_nothing(self):
        with mock.patch.object(long_search, 'run', side_effect=RuntimeError('boom')), \
                mock.patch.object(long_search, 'stop_solver'), \
                mock.patch.object(long_search, 'release'):
            with self.assertRaises(RuntimeError):
                long_search.work_once('test-worker')
        self.job.refresh_from_db()
        self.assertIsNone(self.job.threads)
