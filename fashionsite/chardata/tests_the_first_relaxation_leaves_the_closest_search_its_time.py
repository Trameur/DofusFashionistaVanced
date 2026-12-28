# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""While no set is found, a search among many pieces ends its relaxation and its solve without runes in time for the closest search."""
from types import SimpleNamespace
from unittest import mock

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.solver_guard import pulp_solver_required
from fashionistapulp import lpproblem, model as model_module
from fashionistapulp.model import Model

LIMIT = 90
MOMENT = 50


class _SlowModel(SmallModel):
    """Its relaxation and its solves end without an answer after all the seconds they were given."""

    def __init__(self, items, clock, relaxation=None):
        super().__init__(items)
        self.given = []

        def used(_start=None, _seed=None, _gap=0, time_limit=None):
            self.given.append(time_limit)
            clock.now += LIMIT if time_limit is None else time_limit
            self.problem.forget_solution()

        def relaxed(time_limit=None):
            clock.now += min(time_limit, relaxation or time_limit)

        self.problem.run, self.problem.relaxation = used, relaxed


@pulp_solver_required
class TheFirstRelaxationLeavesTheClosestSearchItsTimeTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.clock = SimpleNamespace(now=1000.0)
        self.clock.monotonic = lambda: self.clock.now
        for patch in (mock.patch.object(Model, '_MANY_PIECES', 0),
                      mock.patch.object(Model, '_MANY_RUNELESS_PIECES', 0),
                      mock.patch.object(lpproblem, 'time', self.clock),
                      mock.patch.object(model_module, 'time', self.clock)):
            patch.start()
            self.addCleanup(patch.stop)

    def searched(self, runes=None, moment=MOMENT, start=None, relaxation=None):
        """The seconds a search with no answer took."""
        model = _SlowModel([piece('Hat', {'str': 40})], self.clock, relaxation)
        model.setup(build_input({'str': 1, 'int': 1}, runes, {'Strength': 20}))
        began = self.clock.now
        with lpproblem.first_set_by(moment and began + moment):
            model.run(warm_start=start, time_limit=LIMIT)
        return self.clock.now - began

    def test_a_relaxation_without_an_end_stops_at_the_moment(self):
        for runes in (None, 1):
            with self.subTest(runes=runes):
                self.assertLessEqual(self.searched(runes), MOMENT + 2 * lpproblem.MIN_RERUN_SECONDS)

    def test_a_relaxation_just_before_the_moment_leaves_little_to_the_solve_without_runes(self):
        self.assertLessEqual(self.searched(1, relaxation=MOMENT - 1),
                             MOMENT + 2 * lpproblem.MIN_RERUN_SECONDS)

    def test_it_has_the_whole_time_when_no_closest_search_would_follow(self):
        self.assertGreater(self.searched(moment=None), MOMENT + 2 * lpproblem.MIN_RERUN_SECONDS)
