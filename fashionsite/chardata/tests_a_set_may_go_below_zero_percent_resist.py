# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set whose % resistances add up below zero is allowed unless a minimum asks otherwise, and a sum minimum counts the loss."""

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece, stat_value
from chardata.solver_guard import pulp_solver_required
from chardata.transcendence_fixtures import exo_input, plain_piece, runes_on

SUM = 'Sum of all % Resists'


@pulp_solver_required
class ASetMayGoBelowZeroPercentResistTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.hat = piece('Hat', {'fireresper': -20, 'str': 300})
        self.cloak = piece('Cloak', {'earthresper': 60, 'vit': 1})
        self.boots = piece('Boots', {'waterresper': 10, 'vit': 1})

    def wears_the_hat(self, minimums=None, weights=None):
        model = SmallModel([self.hat, self.cloak, self.boots])
        result = self.solve(model, build_input(weights or {'str': 1, 'vit': 1}, minimums=minimums))
        worn = self.hat.id in result.item_per_slot.values()
        self.assertEqual(-20 if worn else 0, stat_value(model, 'fireresper'))
        return worn

    def test_nothing_asked_lets_the_total_go_below_zero(self):
        self.assertTrue(self.wears_the_hat())

    def test_a_weight_on_the_resistance_pays_for_the_loss(self):
        self.assertTrue(self.wears_the_hat(weights={'str': 1, 'fireresper': 14}))
        self.assertFalse(self.wears_the_hat(weights={'str': 1, 'fireresper': 16}))

    def test_a_minimum_of_zero_still_refuses_it(self):
        self.assertFalse(self.wears_the_hat({'% Fire Resist': 0}))

    def test_a_sum_minimum_takes_the_loss_off_and_stops_each_gain_at_the_cap(self):
        # 50 of the 60 % earth, 10 % water, 20 % lost on fire
        self.assertTrue(self.wears_the_hat({'adv_mins': {SUM: 40}}))
        self.assertFalse(self.wears_the_hat({'adv_mins': {SUM: 41}}))

    def test_a_rune_a_sum_minimum_needs_beside_a_loss_is_kept(self):
        weapon = plain_piece('Weapon', {'fireresper': -20, 'str': 300})
        model = SmallModel([weapon, piece('Belt', {})])
        asked = exo_input({'str': 1}, 1)
        asked.minimum_stats = {'adv_mins': {SUM: -19}}
        self.solve(model, asked)
        self.assertEqual(1, sum(runes_on(model, key) for key in (
            'neutresper', 'earthresper', 'fireresper', 'waterresper', 'airresper')))
