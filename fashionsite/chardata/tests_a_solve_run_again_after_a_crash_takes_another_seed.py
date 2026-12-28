# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve run again after a CBC crash takes another seed and only the time the crash left."""

import time
from types import SimpleNamespace
from unittest import mock

import pulp

from chardata import fashion_action
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input,
                                         element_move, piece)
from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem

WEIGHTS = {'str': 1, 'vit': 0}
MINIMUMS = {'Strength': 80}


def pieces():
    return [piece('Hat', {'str': 50, 'vit': 5}, 0), piece('Hat', {'vit': 60}, 1)]


def seeds_of(solver):
    return [option for option in solver.options if 'eed' in option]


class Clock:
    """The time module of the solver code, moved on by hand."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


class CrashingModel(SmallModel):
    """CBC raises on the first crashes solves, each after seconds on the clock; solvers keeps what each solve was given."""

    def __init__(self, crashes=0, clock=None, seconds=0, items=None):
        super().__init__(items or pieces())
        self.solvers = []
        self.objectives = []
        lp = self.problem.pulp_lp
        solve = lp.solve

        def solve_or_crash(solver):
            self.solvers.append(solver)
            self.objectives.append(str(lp.objective))
            if len(self.solvers) <= crashes:
                if clock is not None:
                    clock.now += seconds
                raise pulp.PulpSolverError('injected crash')
            return solve(solver)
        lp.solve = solve_or_crash


@pulp_solver_required
class ACrashedSolveTests(BetaModelTestCase):

    def ready(self, *args, weights=WEIGHTS, runes=None, shortfall=False, **kwargs):
        model = CrashingModel(*args, **kwargs)
        model_input = build_input(weights, runes, MINIMUMS if shortfall else None)
        model.setup(model_input)
        if shortfall:
            model.minimise_shortfall(model.add_elastic_minimums(model_input.minimum_stats, 200))
        return model

    def on_a_clock(self, crashes, seconds, limit=90, **kwargs):
        clock = Clock()
        model = self.ready(crashes, clock, seconds, **kwargs)
        with mock.patch('fashionistapulp.model.time', clock), \
                mock.patch.object(lpproblem.SOLVER, 'timeLimit', limit):
            try:
                model.run(2)
            except pulp.PulpSolverError:
                return model, True
        return model, False

    def test_each_retry_of_a_shortfall_solve_has_a_seed_of_its_own(self):
        model = self.ready(2, shortfall=True)
        model.run(2)
        seeds = [seeds_of(solver) for solver in model.solvers]
        self.assertEqual([], seeds[0])
        self.assertEqual(3, len({tuple(one) for one in seeds}))
        self.assertEqual(1, len(set(model.objectives)))

    def test_a_retry_leaves_the_seed_the_caller_asked(self):
        model = self.ready(1)
        model.run(2, seed=4)
        first, second = (seeds_of(solver) for solver in model.solvers)
        self.assertIn('randomCbcSeed 4', first)
        self.assertTrue(second)
        self.assertFalse(set(first) & set(second))

    def test_a_shortfall_solved_again_keeps_the_proof_of_the_same_problem(self):
        plain, retried = self.ready(shortfall=True), self.ready(1, shortfall=True)
        plain.run(2)
        retried.run(2)
        self.assertTrue(plain.solution_is_proven())
        self.assertTrue(retried.solution_is_proven())
        self.assertAlmostEqual(plain.problem.objective_value, retried.problem.objective_value)
        self.assertEqual(WEIGHTS, retried.input['objective_values'])

    def test_a_retry_gets_the_time_the_crashes_left(self):
        for shortfall, limits in ((False, [90, 60, 30]), (True, [18, 12, 6])):
            with self.subTest(shortfall=shortfall):
                model, crashed = self.on_a_clock(2, 30, shortfall=shortfall)
                self.assertFalse(crashed)
                self.assertEqual(limits, [solver.timeLimit for solver in model.solvers])

    def test_the_solve_without_runes_of_a_retry_counts_in_the_time_left(self):
        source, target = element_move()
        model, crashed = self.on_a_clock(2, 30, runes=1, weights={target: 1},
                                         items=[piece('Hat', {source: 40})])
        self.assertFalse(crashed)
        self.assertEqual([30, 60, 10, 30], [solver.timeLimit for solver in model.solvers[:4]])

    def test_no_retry_starts_with_too_little_time_left(self):
        model, crashed = self.on_a_clock(1, 87)
        self.assertTrue(crashed)
        self.assertEqual(1, len(model.solvers))

    def test_a_solve_that_does_not_crash_gets_the_usual_options(self):
        model = self.ready()
        model.run(2)
        solver, = model.solvers
        self.assertEqual([*lpproblem.SOLVER.options, *lpproblem._SOUND_PROOF], solver.options)
        self.assertEqual(lpproblem.SOLVER.timeLimit, solver.timeLimit)

    def test_the_closest_set_is_found_after_two_crashes(self):
        model = CrashingModel(2)
        with mock.patch.object(fashion_action, 'Model', return_value=model), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {}, clear=True):
            found = fashion_action._closest_solve(
                SimpleNamespace(id=0), build_input(WEIGHTS, None, MINIMUMS), 'proof',
                time.monotonic() + 600)
        self.assertEqual('found', found['state'])
        self.assertTrue(found['closest_proven'])
        self.assertAlmostEqual(30 / 80, found['shortfall'])

    def test_the_closest_set_found_is_kept_when_the_next_solves_crash(self):
        model = CrashingModel()
        solve = model.problem.pulp_lp.solve

        def solve_once_then_crash(solver):
            if model.solvers:
                raise pulp.PulpSolverError('injected crash')
            return solve(solver)
        model.problem.pulp_lp.solve = solve_once_then_crash
        with mock.patch.object(fashion_action, 'Model', return_value=model), \
                mock.patch.dict(fashion_action._BUILD_SECONDS, {}, clear=True), \
                self.assertLogs('chardata.fashion_action', 'WARNING'):
            found = fashion_action._closest_solve(
                SimpleNamespace(id=0), build_input(WEIGHTS, None, MINIMUMS), 'proof',
                time.monotonic() + 600)
        self.assertEqual('found', found['state'])
        self.assertAlmostEqual(30 / 80, found['shortfall'])
        self.assertNotIn('tie_break', found)
