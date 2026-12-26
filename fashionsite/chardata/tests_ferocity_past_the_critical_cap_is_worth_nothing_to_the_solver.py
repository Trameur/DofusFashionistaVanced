from django.test import SimpleTestCase

from chardata.tests_wakfu_build_solves_on_the_damage_model import CAPE, HELMET, ids, piece
from chardata.tests_wakfu_build_solves_on_the_damage_model import catalogue_solve
from chardata.wakfu_invented_sublimation_model import SublimationModelCase, state

STATES = {1: state(lines=[('A', 'ferocity', 200, 0, ())], cap=1),
          2: state(lines=[('A', 'hp', 150, 0, ())], cap=1)}
SUBLIMATIONS = {110: (1, 1, 'normal', ()), 120: (2, 1, 'normal', ())}


class FerocityPastTheCriticalCapIsWorthNothingToTheSolverTests(SimpleTestCase):
    def solved(self, helmet_ferocity):
        pieces = (piece(1, HELMET, ferocity=helmet_ferocity), piece(2, CAPE, ferocity=60),
                  piece(3, CAPE, hp=250))
        return catalogue_solve(pieces, {'ferocity': 10, 'hp': 1})

    def test_a_piece_whose_ferocity_all_counts_beats_the_life(self):
        _build, worn = self.solved(37)
        self.assertEqual({1, 2}, ids(worn))

    def test_a_piece_whose_ferocity_is_mostly_past_the_cap_loses_to_the_life(self):
        _build, worn = self.solved(80)
        self.assertEqual({1, 3}, ids(worn))

    def test_the_objective_past_the_cap_is_read_back_from_the_set(self):
        build, worn = catalogue_solve((piece(1, HELMET, ferocity=80), piece(2, CAPE, ferocity=60)),
                                      {'ferocity': 10})
        self.assertAlmostEqual(970, build.problem.objective_value, places=3)
        self.assertAlmostEqual(build.problem.objective_value, build.objective_of(worn), places=3)

    def test_a_negative_weight_counts_every_point_in_the_solver_and_in_the_read_back(self):
        pieces = (piece(1, HELMET, ferocity=80, hp=1), piece(2, CAPE, ferocity=60),
                  piece(3, CAPE, ferocity=30, hp=1))
        build, worn = catalogue_solve(pieces, {'ferocity': -1, 'hp': 200})
        self.assertEqual({1, 3}, ids(worn))
        self.assertGreater(worn.totals['ferocity'], 97)
        self.assertAlmostEqual(build.problem.objective_value, build.objective_of(worn), places=3)


class ASublimationPastTheCriticalCapTests(SublimationModelCase):
    def test_the_ferocity_of_a_state_counts_up_to_the_cap(self):
        self.invent(STATES, SUBLIMATIONS)
        build, worn = self.sublimate({'ferocity': 1})
        self.assertGreater(worn.totals['ferocity'], 97)
        self.assert_objective_is_read_back(build, worn)
        self.assertAlmostEqual(97, build.problem.objective_value, places=3)
