# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve gets as many CBC threads as it asked for only while cores are free and the host has memory for them, and never waits for either."""
import os
import shutil
import tempfile
from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import solver_threads
from chardata.solver_threads import take

MEGABYTE = 1024 * 1024


class _Host(SimpleTestCase):

    def setUp(self):
        super().setUp()
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.cgroup = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cgroup, True)
        override = override_settings(SOLVER_SLOT_DIR=self.directory, SOLVER_CORES=3)
        override.enable()
        self.addCleanup(override.disable)
        for patch in (mock.patch.object(solver_threads, 'CGROUP_DIRECTORY', self.cgroup),
                      mock.patch.object(solver_threads, 'MEMINFO_PATH',
                                        os.path.join(self.cgroup, 'meminfo')),
                      mock.patch.dict(os.environ, {}, clear=False)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop('SOLVER_CORES', None)
        os.environ.pop('MULTI_THREAD_HEADROOM_MB', None)

    def write(self, name, text):
        with open(os.path.join(self.cgroup, name), 'w') as handle:
            handle.write(text)

    def roomy(self):
        patch = mock.patch.object(solver_threads, 'headroom_mb', return_value=4000.0)
        patch.start()
        self.addCleanup(patch.stop)


class TheCoresAreSharedBetweenSolvesTests(_Host):

    def setUp(self):
        super().setUp()
        self.roomy()

    def test_a_lone_max_search_gets_three_threads(self):
        with take(3) as threads:
            self.assertEqual(3, threads)

    def test_a_max_search_beside_a_running_solve_gets_two_threads(self):
        with take(1) as running:
            self.assertEqual(1, running)
            with take(3) as threads:
                self.assertEqual(2, threads)

    def test_a_standard_search_gets_one_thread_when_every_core_is_taken(self):
        with take(3) as taken:
            self.assertEqual(3, taken)
            with take(1) as threads:
                self.assertEqual(1, threads)

    def test_a_max_search_waits_for_no_core_and_runs_on_one_thread_when_all_are_taken(self):
        with take(3):
            with take(3) as threads:
                self.assertEqual(1, threads)

    def test_the_cores_are_free_again_after_a_solve_that_raised(self):
        with self.assertRaises(RuntimeError):
            with take(3):
                raise RuntimeError('boom')
        with take(3) as threads:
            self.assertEqual(3, threads)

    def test_the_cores_are_free_again_after_a_solve_that_ended(self):
        with take(2):
            pass
        with take(3) as threads:
            self.assertEqual(3, threads)

    def test_a_search_never_asks_for_more_cores_than_the_pool_has(self):
        with take(8) as threads:
            self.assertEqual(3, threads)

    def test_the_cores_are_lock_files_of_the_slot_directory(self):
        with take(2):
            self.assertEqual(['solver-core-0.lock', 'solver-core-1.lock'],
                             sorted(os.listdir(self.directory)))


class TheMemoryHeadroomKeepsMaxOnOneThreadTests(_Host):

    def test_a_low_headroom_keeps_a_max_search_on_one_thread(self):
        with mock.patch.object(solver_threads, 'headroom_mb', return_value=1399.0):
            with take(3) as threads:
                self.assertEqual(1, threads)
                self.assertEqual(['solver-core-0.lock'], sorted(os.listdir(self.directory)))

    def test_the_headroom_floor_is_1400_megabytes_unless_a_variable_changes_it(self):
        with mock.patch.object(solver_threads, 'headroom_mb', return_value=1400.0):
            with take(3) as threads:
                self.assertEqual(3, threads)
        with mock.patch.object(solver_threads, 'headroom_mb', return_value=1400.0), \
                mock.patch.dict(os.environ, {'MULTI_THREAD_HEADROOM_MB': '2000'}):
            with take(3) as threads:
                self.assertEqual(1, threads)

    def test_a_standard_search_needs_no_headroom(self):
        with mock.patch.object(solver_threads, 'headroom_mb', return_value=10.0):
            with take(1) as threads:
                self.assertEqual(1, threads)

    def test_an_unreadable_headroom_puts_no_cap_on_the_threads(self):
        self.assertIsNone(solver_threads.headroom_mb())
        with take(3) as threads:
            self.assertEqual(3, threads)

    def test_the_headroom_is_the_cgroup_limit_less_its_anonymous_use(self):
        self.write('memory.max', str(4608 * MEGABYTE))
        self.write('memory.current', str(3000 * MEGABYTE))
        self.write('memory.stat', 'anon 1\ninactive_file %d\nactive_file 5\n' % (1000 * MEGABYTE))
        self.assertAlmostEqual(2608.0, solver_threads.headroom_mb())

    def test_a_cgroup_without_a_limit_reads_the_memory_the_host_calls_available(self):
        self.write('memory.max', 'max\n')
        self.write('memory.current', str(3000 * MEGABYTE))
        self.write('meminfo', 'MemTotal: 9000000 kB\nMemAvailable:  2048000 kB\n')
        self.assertAlmostEqual(2000.0, solver_threads.headroom_mb())

    def test_a_cgroup_headroom_under_the_floor_keeps_max_on_one_thread(self):
        self.write('memory.max', str(4608 * MEGABYTE))
        self.write('memory.current', str(4000 * MEGABYTE))
        self.write('memory.stat', 'inactive_file 0\n')
        with take(3) as threads:
            self.assertEqual(1, threads)


class TheCoreCountTests(_Host):

    def test_the_pool_is_the_usable_cpus_less_one_unless_a_variable_sets_it(self):
        with override_settings(SOLVER_CORES=None):
            with mock.patch.object(solver_threads, 'usable_cpus', return_value=4):
                self.assertEqual(3, solver_threads.core_count())
            with mock.patch.object(solver_threads, 'usable_cpus', return_value=1):
                self.assertEqual(1, solver_threads.core_count())
            with mock.patch.object(solver_threads, 'usable_cpus', return_value=4), \
                    mock.patch.dict(os.environ, {'SOLVER_CORES': '2'}):
                self.assertEqual(2, solver_threads.core_count())
            with mock.patch.object(solver_threads, 'usable_cpus', return_value=4), \
                    mock.patch.dict(os.environ, {'SOLVER_CORES': 'many'}):
                self.assertEqual(3, solver_threads.core_count())

    def test_the_cpus_are_the_affinity_cut_to_the_cgroup_quota(self):
        with mock.patch.object(os, 'sched_getaffinity', create=True,
                               return_value={0, 1, 2, 3}):
            self.assertEqual(4, solver_threads.usable_cpus())
            self.write('cpu.max', 'max 100000\n')
            self.assertEqual(4, solver_threads.usable_cpus())
            self.write('cpu.max', '150000 100000\n')
            self.assertEqual(2, solver_threads.usable_cpus())
            self.write('cpu.max', '800000 100000\n')
            self.assertEqual(4, solver_threads.usable_cpus())
