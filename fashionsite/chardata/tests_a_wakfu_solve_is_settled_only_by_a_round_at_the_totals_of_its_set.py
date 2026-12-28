from unittest import mock

from django.test import SimpleTestCase

from chardata.tests_the_wakfu_round_loop_stops_on_a_certified_gap import OBJECTIVE, stub_build
from chardata.tests_wakfu_build_solves_on_the_damage_model import Catalogue, outfit


class ASolveIsSettledOnlyAtTheTotalsOfItsSetTests(SimpleTestCase):
    """Scripted sets, the value of a set being its AP and the objective AP + HP."""

    def run_loop(self, *sets, **modes):
        from fashionistapulp import wakfu_value
        role = wakfu_value.DamageDealer(('fire',), 'distance')
        self.solved = []

        def weights(role, level, totals, turn=None):
            return dict(OBJECTIVE, point_ap=totals['ap'])

        with mock.patch('fashionistapulp.wakfu_model.WakfuBuild',
                        stub_build(list(sets), self.solved)), \
                mock.patch.object(wakfu_value, 'linear_weights', weights), \
                mock.patch.object(wakfu_value, '_floor',
                                  lambda *args: (None, None, None, ())), \
                mock.patch.object(wakfu_value, 'value',
                                  lambda role, level, totals, turn=None: float(totals['ap'])):
            return wakfu_value.solve(Catalogue(), 50, role, rounds=5, **modes)

    def points(self):
        return [build.weights['point_ap'] for build in self.solved]

    def outcome(self, result):
        return min(result.best.ids), result.settled_by, result.converged

    def test_a_set_found_again_between_two_sets_is_not_settled(self):
        result = self.run_loop(outfit(1, ap=2), outfit(2, ap=-1, hp=5), outfit(1, ap=2),
                               sublimations='optimistic')
        self.assertEqual([6, 8, 6.5], self.points())
        self.assertEqual((1, None, False), self.outcome(result))
        self.assertEqual(2, result.gap)

    def test_a_set_found_again_at_its_own_totals_is_settled(self):
        for modes in ({'sublimations': 'optimistic'}, {}):
            with self.subTest(**modes):
                result = self.run_loop(outfit(1, ap=2), outfit(1, ap=2), **modes)
                self.assertEqual([6, 8], self.points())
                self.assertEqual((1, 'key', True), self.outcome(result))

    def test_a_set_that_comes_back_on_the_way_to_another_is_not_settled(self):
        result = self.run_loop(outfit(1, ap=1), outfit(2, ap=5), outfit(2, ap=5))
        self.assertNotEqual(11, self.points()[-1])
        self.assertEqual((2, None, False), self.outcome(result))

    def test_a_set_that_comes_back_does_not_settle_a_better_one(self):
        result = self.run_loop(outfit(1, ap=5), outfit(2, ap=1), outfit(2, ap=1))
        self.assertEqual((1, None, False), self.outcome(result))

    def test_a_round_ended_by_its_clock_settles_nothing(self):
        from fashionistapulp.wakfu_model import PROVEN, TIME_LIMIT
        for first, last, settled in ((PROVEN, TIME_LIMIT, None), (PROVEN, PROVEN, 'key')):
            with self.subTest(last=last):
                sets = [outfit(1, ap=2), outfit(1, ap=2)]
                sets[0].status, sets[1].status = first, last
                self.assertEqual(settled, self.run_loop(*sets).settled_by)
