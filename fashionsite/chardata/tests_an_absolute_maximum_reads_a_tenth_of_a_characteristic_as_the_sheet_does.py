# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An absolute maximum accepts every total the sheet shows within it: 109 Agility gives 10 Lock, not 10.9."""

from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_stat_maximum_bounds_or_stops_scoring_the_solved_set import _ASolve
from fashionistapulp.model import MAXIMUM_ABSOLUTE, Model


class _TheSheetRoundsDown(object):

    #: (stat with a maximum, its characteristic, points behind one of the stat)
    shares = (('Lock', 'Agility', 10),)
    weights = {'vit': 1}

    def run_at(self, name, characteristic, amount, most):
        """A solve with exactly amount of the characteristic and at most most of the stat."""
        exact = {'value': amount, 'mode': MAXIMUM_ABSOLUTE}
        model = Model()
        model.setup(self.model_input(
            {characteristic: exact, name: {'value': most, 'mode': MAXIMUM_ABSOLUTE}},
            minimums={characteristic: amount}))
        model.run(1)
        return model

    def test_a_total_the_sheet_rounds_down_to_the_maximum_is_accepted(self):
        for name, characteristic, points in self.shares:
            with self.subTest(name=name):
                model = self.run_at(name, characteristic, 5 * points + points - 1, 5)
                self.assertEqual('Optimal', model.get_solved_status())
                self.assertLessEqual(self.sheet(model, name), 5)

    def test_the_scored_set_never_passes_the_maximum_on_the_sheet(self):
        for name, characteristic, points in self.shares:
            with self.subTest(name=name):
                key = self.structure.get_stat_by_name(name).key
                self.weights = {key: 100, self.structure.get_stat_by_name(characteristic).key: 1}
                model = self.solved(self.model_input({name: {'value': 12, 'mode': MAXIMUM_ABSOLUTE}}))
                self.assertEqual(12, self.sheet(model, name))


@pulp_solver_required
class Dofus3TheSheetRoundsDownTests(_TheSheetRoundsDown, _ASolve):
    pass


@pulp_solver_required
class TouchTheSheetRoundsDownTests(_TheSheetRoundsDown, _ASolve):
    version = 'touch'
    shares = (('Dodge', 'Chance', 10),)


@pulp_solver_required
class RetroTheSheetRoundsDownTests(_TheSheetRoundsDown, _ASolve):
    version = 'retro'
    char_class = 'Ecaflip'
    shares = (('AP Loss Resist', 'Wisdom', 4),)
