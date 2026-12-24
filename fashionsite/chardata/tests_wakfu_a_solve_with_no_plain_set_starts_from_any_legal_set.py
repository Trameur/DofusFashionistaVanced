import time
from unittest import mock

from django.test import SimpleTestCase

from chardata.tests_the_wakfu_round_loop_stops_on_a_certified_gap import OBJECTIVE, stub_build
from chardata.tests_wakfu_build_solves_on_the_damage_model import Catalogue, outfit


class ASolveWithNoPlainSetStartsFromAnyLegalSetTests(SimpleTestCase):
    """The loop on scripted sets, sublimations picked, the value of a set being its AP."""

    def run_loop(self, *sets, floor=(None, None, None, ()), seconds=90,
                 reason=None):
        from fashionistapulp import wakfu_value
        self.solved = []

        class Build(stub_build(list(sets), self.solved)):
            def __init__(self, *args, start=None, **kwargs):
                super().__init__(*args, **kwargs)
                self.start = start
                self.reason = reason

        role = wakfu_value.DamageDealer(('fire',), 'distance')
        with mock.patch('fashionistapulp.wakfu_model.WakfuBuild', Build), \
                mock.patch.object(wakfu_value, '_floor', lambda *args: floor), \
                mock.patch.object(wakfu_value, '_start_of', lambda one: min(one.ids)), \
                mock.patch.object(wakfu_value, 'linear_weights',
                                  lambda *args, **kwargs: dict(OBJECTIVE)), \
                mock.patch.object(wakfu_value, 'value',
                                  lambda role, level, totals, turn=None: float(totals['ap'])):
            return wakfu_value.solve(
                Catalogue(), 50, role, rounds=2, sublimations='optimistic',
                deadline=None if seconds is None else time.monotonic() + seconds)

    def test_the_first_solve_asks_for_any_set_and_the_next_starts_from_it(self):
        from fashionistapulp import wakfu_value
        result = self.run_loop(outfit(1, ap=1), outfit(2, ap=4), outfit(2, ap=4))
        self.assertEqual(wakfu_value.FIRST_SET_WEIGHTS, self.solved[0].weights)
        self.assertEqual(OBJECTIVE, self.solved[1].weights)
        self.assertEqual([None, 1], [build.start for build in self.solved[:2]])
        self.assertEqual(2, min(result.best.ids))

    def test_the_first_set_is_kept_when_the_full_solve_ends_on_its_clock_with_none(self):
        from fashionistapulp.wakfu_model import STEPWISE
        result = self.run_loop(outfit(1, ap=1), None)
        self.assertEqual(1, min(result.best.ids))
        self.assertEqual(STEPWISE, result.best.worn.status)
        self.assertFalse(result.converged)

    def test_no_time_is_spent_on_it_when_little_is_left_or_no_clock_runs(self):
        from fashionistapulp import wakfu_value
        for seconds in (wakfu_value.FLOOR_SECONDS - 1, None):
            with self.subTest(seconds=seconds):
                self.run_loop(outfit(1, ap=1), seconds=seconds)
                self.assertEqual(OBJECTIVE, self.solved[0].weights)
                self.assertIsNone(self.solved[0].start)

    def test_minimums_proven_out_of_reach_are_solved_for_once(self):
        from fashionistapulp.wakfu_model import INFEASIBLE, TIME_LIMIT
        for reason, solves in ((INFEASIBLE, 1), (TIME_LIMIT, 2)):
            with self.subTest(reason=reason):
                result = self.run_loop(None, None, reason=reason)
                self.assertIsNone(result.best)
                self.assertEqual(reason, result.reason)
                self.assertEqual(solves, len(self.solved))

    def test_a_first_solve_that_ran_out_of_time_leaves_no_reason_on_a_set(self):
        from fashionistapulp.wakfu_model import TIME_LIMIT
        result = self.run_loop(None, outfit(2, ap=4), outfit(2, ap=4), reason=TIME_LIMIT)
        self.assertEqual(2, min(result.best.ids))
        self.assertIsNone(result.reason)
