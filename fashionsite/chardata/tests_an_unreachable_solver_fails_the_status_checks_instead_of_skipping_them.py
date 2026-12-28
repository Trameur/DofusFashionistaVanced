from unittest import TestResult, mock

from django.test import SimpleTestCase

from chardata import solver_guard
from chardata import tests_the_solve_status_adapter_reads_every_way_a_search_can_end as adapter
from fashionistapulp import lpproblem


class StatusGuardTests(SimpleTestCase):

    def test_an_installed_solver_that_stays_unreachable_fails_setup(self):
        case = adapter.AProblemAnswersFromItsOutcomeTests(
            'test_an_optimal_run_is_optimal_finished_and_proven')
        with mock.patch('pulp.listSolvers', side_effect=OSError('busy')), \
                mock.patch.object(lpproblem.SOLVER, 'available', side_effect=OSError('busy')) as probe, \
                mock.patch.object(solver_guard.time, 'sleep'):
            result = case.run(TestResult())
        self.assertEqual([], result.skipped)
        self.assertEqual(1, len(result.failures))
        self.assertIn('PulpSolverUnreachable', result.failures[0][1])
        self.assertEqual(solver_guard.ATTEMPTS, probe.call_count)
