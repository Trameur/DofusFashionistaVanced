# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Standard asks CBC for one thread, High for two and Max for three, and only a search run by a lane worker asks for more than one."""
import shutil
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import long_search, solver_threads
from chardata.dracorune_fixtures import SmallModel, build_input, piece
from chardata.dracorune_fixtures import BetaModelTestCase
from chardata.search_effort import DEFAULT_EFFORT, EFFORT_LEVELS, threads_of
from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem


class TheThreadsOfALevelTests(SimpleTestCase):

    def test_standard_asks_one_thread_high_two_and_max_three(self):
        self.assertEqual([('standard', 1), ('high', 2), ('max', 3)],
                         [(level.key, level.threads) for level in EFFORT_LEVELS])
        self.assertEqual(1, threads_of(DEFAULT_EFFORT))
        self.assertEqual(2, threads_of('high'))
        self.assertEqual(3, threads_of('max'))

    def test_an_unknown_or_retired_key_asks_one_thread(self):
        for key in (None, '', 'flash', 'fast', 'MAX', 'ultra'):
            with self.subTest(key=key):
                self.assertEqual(1, threads_of(key))


class _WorkerCase(SimpleTestCase):

    def setUp(self):
        super().setUp()
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, True)
        override = override_settings(SOLVER_SLOT_DIR=self.directory, SOLVER_CORES=3)
        override.enable()
        self.addCleanup(override.disable)
        for patch in (mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True),
                      mock.patch.object(solver_threads, 'headroom_mb', return_value=None),
                      mock.patch.object(long_search, 'hold_lease', return_value=True),
                      mock.patch.object(long_search, '_Beat'),
                      mock.patch.object(long_search, 'close_old_connections')):
            patch.start()
            self.addCleanup(patch.stop)

    def threads_of_a_search(self, level):
        """The threads the next solve of a search of this level is given when a worker runs it."""
        seen = []

        def run(_job):
            with lpproblem._threads_taken() as threads:
                seen.append(threads)
        job = SimpleNamespace(pk=1, level=level, tries=1)
        with mock.patch.object(long_search, 'claim_next', return_value=job), \
                mock.patch.object(long_search, 'run', side_effect=run):
            self.assertTrue(long_search.work_once('test-worker'))
        return seen


class TheWorkerGivesASearchThreadsByItsLevelTests(_WorkerCase):

    def test_a_worker_runs_a_max_search_on_three_threads(self):
        self.assertEqual([3], self.threads_of_a_search('max'))

    def test_a_worker_runs_a_high_search_on_two_threads(self):
        self.assertEqual([2], self.threads_of_a_search('high'))

    def test_a_worker_runs_a_standard_or_continued_search_on_one_thread(self):
        self.assertEqual([1], self.threads_of_a_search('standard'))
        self.assertEqual([1], self.threads_of_a_search(None))

    def test_the_threads_end_with_the_search(self):
        self.threads_of_a_search('max')
        with lpproblem._threads_taken() as threads:
            self.assertEqual(1, threads)

    def test_the_threads_end_with_a_search_that_raised(self):
        job = SimpleNamespace(pk=1, level='max', tries=1)
        with mock.patch.object(long_search, 'claim_next', return_value=job), \
                mock.patch.object(long_search, 'run', side_effect=RuntimeError('boom')), \
                mock.patch.object(long_search, 'stop_solver'), \
                mock.patch.object(long_search, 'release'):
            with self.assertRaises(RuntimeError):
                long_search.work_once('test-worker')
        with lpproblem._threads_taken() as threads:
            self.assertEqual(1, threads)


@pulp_solver_required
class ASolveOutsideAWorkerAsksOneThreadTests(BetaModelTestCase):

    def test_a_solve_in_a_request_or_a_script_never_passes_threads(self):
        model = SmallModel([piece('Hat', {'str': 50}, 0)])
        model.setup(build_input({'str': 1}))
        lp = model.problem.pulp_lp
        real = lp.solve
        options = []

        def solving(solver, *args, **kwargs):
            options.append(dict(solver.optionsDict))
            return real(solver, *args, **kwargs)
        lp.solve = solving
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True):
            model.run()
        self.assertEqual(1, len(options))
        self.assertNotIn('threads', options[0])
        self.assertTrue(model.solution_is_proven())
