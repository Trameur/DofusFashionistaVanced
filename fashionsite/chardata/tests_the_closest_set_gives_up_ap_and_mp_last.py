# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The closest set drops up to half of another minimum before it drops an AP or an MP."""
from types import SimpleNamespace
from unittest import mock

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.fashion_action import _closest_solve, deadline_in
from chardata.solver_guard import pulp_solver_required
from fashionistapulp.model import MAXIMUM_ABSOLUTE


@pulp_solver_required
class TheClosestSetGivesUpApAndMpLastTests(BetaModelTestCase):

    def closest(self, minimums, *lines, maximums=None):
        """The position in lines of the hat the closest set wears, and what the solve found."""
        hats = [piece('Hat', stats, number) for number, stats in enumerate(lines)]
        model_input = build_input({'vit': 1}, minimums=minimums)
        model_input.maximum_stats = maximums or {}
        with mock.patch('chardata.fashion_action.Model', return_value=SmallModel(hats)):
            found = _closest_solve(SimpleNamespace(id=1), model_input, 'proof', deadline_in(120))
        self.assertEqual('found', found['state'])
        self.assertTrue(found['closest_proven'])
        worn, = found['items']
        return [hat.id for hat in hats].index(worn), found

    def test_an_ap_or_mp_is_kept_at_the_cost_of_forty_percent_of_a_characteristic(self):
        for name, key, asked in (('AP', 'ap', 12), ('MP', 'mp', 6)):
            with self.subTest(minimum=name):
                worn, found = self.closest({name: asked, 'Agility': 100},
                                           {key: asked, 'agi': 60}, {key: asked - 1, 'agi': 100})
                self.assertEqual(0, worn)
                self.assertAlmostEqual(0.4, found['shortfall'])

    def test_an_ap_is_kept_at_the_cost_of_a_little_of_several_minimums(self):
        minimums = {'AP': 12, 'Agility': 100, 'Critical Hits': 50, 'Vitality': 1000}
        worn, _found = self.closest(minimums,
                                    {'ap': 12, 'agi': 90, 'ch': 45, 'vit': 850},
                                    {'ap': 11, 'agi': 100, 'ch': 50, 'vit': 1000})
        self.assertEqual(0, worn)

    def test_the_most_ap_in_reach_is_kept_when_the_minimum_is_out_of_reach(self):
        worn, _found = self.closest({'AP': 12, 'Agility': 100},
                                    {'ap': 10, 'agi': 70}, {'ap': 9, 'agi': 100})
        self.assertEqual(0, worn)

    def test_an_ap_is_given_up_for_more_than_half_of_a_characteristic(self):
        worn, _found = self.closest({'AP': 12, 'Agility': 100},
                                    {'ap': 12, 'agi': 40}, {'ap': 11, 'agi': 100})
        self.assertEqual(1, worn)

    def test_range_and_critical_hits_weigh_their_share_like_a_characteristic(self):
        for name, key, asked in (('Range', 'range', 6), ('Critical Hits', 'ch', 80)):
            with self.subTest(minimum=name):
                worn, _found = self.closest({name: asked, 'Agility': 100},
                                            {key: asked, 'agi': 70}, {key: asked - 1, 'agi': 100})
                self.assertEqual(1, worn)

    def test_an_ap_above_its_maximum_weighs_like_any_other_excess(self):
        worn, found = self.closest({'Agility': 100}, {'ap': 11, 'agi': 100}, {'ap': 10, 'agi': 70},
                                   maximums={'AP': (10, MAXIMUM_ABSOLUTE)})
        self.assertEqual(0, worn)
        self.assertAlmostEqual(0.1, found['shortfall'])
