# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""CBC is given -threads only where the solver is PuLP's bundled CBC on Linux, with the time limit still counted on the wall clock."""
import contextlib
import platform
import shutil
import unittest
from unittest import mock

import pulp
from django.test import SimpleTestCase

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem


def bundled_solver():
    return pulp.PULP_CBC_CMD(msg=False, timeLimit=90)


class TheThreadsOptionTests(SimpleTestCase):

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(lpproblem, 'SOLVER', bundled_solver())
        patch.start()
        self.addCleanup(patch.stop)

    def command_options(self, threads, supported):
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', supported):
            solver = lpproblem._solver_for_run(False, threads=threads)
        self.addCleanup(shutil.rmtree, solver.tmpDir, True)
        return solver, solver.getOptions()

    def test_three_threads_become_the_option_and_the_time_stays_on_the_wall_clock(self):
        solver, options = self.command_options(3, True)
        self.assertIn('threads 3', options)
        self.assertIn('timeMode elapsed', options)
        self.assertEqual(90, solver.timeLimit)

    def test_one_thread_adds_no_option(self):
        solver, options = self.command_options(1, True)
        self.assertNotIn('threads', solver.optionsDict)
        self.assertFalse([option for option in options if option.startswith('threads')])

    def test_a_solver_that_cannot_take_threads_gets_no_option(self):
        solver, options = self.command_options(3, False)
        self.assertNotIn('threads', solver.optionsDict)
        self.assertFalse([option for option in options if option.startswith('threads')])

    def test_the_default_run_asks_one_thread(self):
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True):
            solver = lpproblem._solver_for_run(False)
        self.addCleanup(shutil.rmtree, solver.tmpDir, True)
        self.assertNotIn('threads', solver.optionsDict)

    @unittest.skipUnless(platform.system() == 'Windows', 'the Windows build only')
    def test_the_windows_build_never_takes_threads(self):
        self.assertFalse(lpproblem._THREADS_SUPPORTED)


@pulp_solver_required
class TheSharedSolverKeepsNoThreadsTests(BetaModelTestCase):

    def test_the_shared_solver_has_no_threads_option_after_a_threaded_run(self):
        model = SmallModel([piece('Hat', {'str': 50}, 0)])
        model.setup(build_input({'str': 1}))
        lp = model.problem.pulp_lp
        real = lp.solve
        asked = []

        def solving(solver, *args, **kwargs):
            asked.append(solver.optionsDict.get('threads'))
            if asked[-1]:
                raise pulp.PulpSolverError('injected crash')
            return real(solver, *args, **kwargs)
        lp.solve = solving

        @contextlib.contextmanager
        def three(_wanted):
            yield 3
        options = list(lpproblem.SOLVER.options)
        with mock.patch.object(lpproblem, '_THREADS_SUPPORTED', True), \
                lpproblem.threads_for(3, three):
            model.run()
        self.assertEqual([3, None], asked)
        self.assertNotIn('threads', lpproblem.SOLVER.optionsDict)
        self.assertEqual(options, lpproblem.SOLVER.options)
