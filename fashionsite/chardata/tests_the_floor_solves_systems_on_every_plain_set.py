from chardata.tests_a_solve_that_picks_systems_is_worth_at_least_its_plain_set import (
    FloorCase)
from chardata.tests_wakfu_build_solves_on_the_damage_model import outfit

TWO_SETS = [outfit(1, ap=3), outfit(2, ap=2)]
LOCKED = [outfit(1, ap=5), outfit(2, ap=9)]


class TheFloorSolvesSystemsOnEveryPlainSetTests(FloorCase):
    def test_the_best_locked_solve_over_every_plain_set_is_kept_when_it_beats_every_round(self):
        result = self.run_solve({'plain': TWO_SETS, 'locked': LOCKED,
                                 'joint': [outfit(3, ap=-1)]})
        self.assertEqual(15.0, result.best.value)
        self.assertEqual(frozenset({2}), result.best.ids)
        self.assertIs(result.best, result.rounds[-1])
        self.assertFalse(result.converged)

    def test_the_rounds_climb_from_the_plain_bests_floor(self):
        result = self.run_solve({'plain': TWO_SETS, 'locked': LOCKED,
                                 'joint': [outfit(3, ap=-1)]})
        self.assertEqual(11.0, result.rounds[0].value)
        self.assertEqual(frozenset({1}), result.rounds[0].ids)

    def test_the_first_systems_round_solves_at_the_plain_bests_totals(self):
        self.run_solve({'plain': TWO_SETS, 'locked': LOCKED, 'joint': [outfit(3, ap=-1)]})
        joint = next(build for build in self.solved if build.kind == 'joint')
        self.assertEqual(9, joint.weights['point_ap'])

    def test_a_better_plain_set_does_not_raise_the_bar_the_rounds_climb_from(self):
        joint = [outfit(3, ap=7), outfit(4, ap=6, hp=50), outfit(5, ap=11)]
        result = self.run_solve({'plain': TWO_SETS, 'locked': LOCKED, 'joint': joint})
        self.assertEqual([11.0, 13.0, 12.0, 17.0], [one.value for one in result.rounds])
        self.assertEqual(frozenset({5}), result.best.ids)

    def test_the_seeds_run_best_plain_value_first_then_descending(self):
        self.run_solve({'plain': [outfit(1, ap=1), outfit(2, ap=2), outfit(3, ap=3)],
                        'locked': [outfit(1, ap=5), outfit(2, ap=5), outfit(3, ap=5)]})
        locked = [build.locked[0][0] for build in self.solved if build.kind == 'locked']
        self.assertEqual([3, 2, 1], locked[:3])

    def test_each_locked_solve_pins_the_pieces_of_its_own_plain_set(self):
        self.run_solve({'plain': TWO_SETS, 'locked': LOCKED, 'joint': [outfit(3, ap=-1)]})
        locked = [build.locked for build in self.solved if build.kind == 'locked']
        self.assertEqual([[(1, 'HEAD')], [(2, 'HEAD')]], [list(one) for one in locked])

    def test_a_plain_set_the_best_one_repeats_is_solved_once(self):
        self.run_solve({'plain': [outfit(1, ap=3), outfit(1, ap=3)], 'locked': LOCKED,
                        'joint': [outfit(3, ap=-1)]})
        self.assertEqual(1, self.kinds().count('locked'))

    def test_a_seed_after_the_first_needs_floor_seconds_left(self):
        from fashionistapulp import wakfu_value
        floor = wakfu_value.FLOOR_SECONDS
        for left, seeds in ((floor - 1, 1), (floor + 1, 2)):
            with self.subTest(left=left):
                self.run_solve({'plain': list(TWO_SETS), 'locked': list(LOCKED)},
                               deadline=100.0, clock=[0.0],
                               after=[0.0, 0.0, 0.0, 100.0 - left])
                self.assertEqual(seeds, self.kinds().count('locked'))

    def test_the_floor_locked_solves_are_pruned(self):
        self.run_solve({'plain': TWO_SETS, 'locked': LOCKED, 'joint': [outfit(3, ap=-1)]})
        locked = [build for build in self.solved if build.kind == 'locked']
        self.assertEqual(2, len(locked))
        self.assertTrue(all(build.pruned for build in locked))
