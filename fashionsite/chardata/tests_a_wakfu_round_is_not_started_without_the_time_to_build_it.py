from unittest import mock

from chardata import tests_a_solve_that_picks_systems_is_worth_at_least_its_plain_set as floor
from chardata.tests_a_solve_that_picks_systems_is_worth_at_least_its_plain_set import (
    PLAIN, FloorCase, outfit)

BUILD_SECONDS = 40


class ARoundIsNotStartedWithoutTheTimeToBuildItTests(FloorCase):
    """Every joint model takes BUILD_SECONDS of the scripted clock to build."""

    def joint_rounds(self, left):
        """How many joint rounds run when the first one ends with `left` seconds to go."""
        clock = [0.0]
        scripted = floor.kinded_build

        def slow(*given):
            class SlowBuild(scripted(*given)):
                def build(self):
                    if self.kind == 'joint':
                        clock[0] += BUILD_SECONDS
                    return self
            return SlowBuild

        patch = mock.patch.object(floor, 'kinded_build', slow)
        patch.start()
        self.addCleanup(patch.stop)
        self.run_solve({'plain': PLAIN, 'locked': [outfit(1, ap=9)],
                        'joint': [outfit(2, ap=10), outfit(3, ap=11), outfit(4, ap=12)]},
                       deadline=1000.0, clock=clock,
                       after=[0.0, 0.0, 500.0, 1000.0 - left, 2000.0, 2000.0])
        return self.kinds().count('joint')

    def test_a_round_starts_when_the_time_left_covers_a_build_and_a_round_minimum(self):
        from fashionistapulp import wakfu_value
        self.assertEqual(2, self.joint_rounds(BUILD_SECONDS + wakfu_value.MIN_ROUND_SECONDS))

    def test_no_round_starts_on_less_than_a_build_and_a_round_minimum(self):
        from fashionistapulp import wakfu_value
        left = BUILD_SECONDS + wakfu_value.MIN_ROUND_SECONDS - 1
        self.assertGreater(left, 2 * wakfu_value.MIN_ROUND_SECONDS)
        self.assertEqual(1, self.joint_rounds(left))
