import time
from unittest import mock

from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)


class ASearchShortOfTimeStillGivesASetTests(SublimationModelCase):
    def search(self, seconds):
        """A search whose every solve that picks sublimations ends on its clock with no set."""
        from fashionistapulp import wakfu_value
        from fashionistapulp.wakfu_model import TIME_LIMIT, WakfuBuild
        self.invent({3: state(lines=[('A', 'ferocity', 40, 0, ())])},
                    {120: (3, 1, 'normal', ())})
        solved = WakfuBuild.solve

        def solve(build, deadline=None):
            if build._sublimating:
                build.reason = TIME_LIMIT
                return None
            return solved(build, deadline)

        role = wakfu_value.DamageDealer(('fire',), 'distance')
        with mock.patch.object(WakfuBuild, 'solve', solve):
            return wakfu_value.solve(self.structure, LEVEL, role, class_id=ALPHA,
                                     sublimations='optimistic', passives='none',
                                     deadline=time.monotonic() + seconds)

    def test_under_floor_seconds_the_plain_set_is_returned(self):
        from fashionistapulp import wakfu_value
        from fashionistapulp.wakfu_model import STEPWISE, TIME_LIMIT
        result = self.search(wakfu_value.FLOOR_SECONDS - 5)
        self.assertIsNotNone(result.best)
        self.assertGreater(len(result.best.worn), 5)
        self.assertEqual(STEPWISE, result.best.worn.status)
        self.assertEqual({}, result.best.worn.sublimations)
        self.assertEqual([], self.rules_broken(result.best.worn))
        self.assertFalse(result.converged)
        self.assertEqual(TIME_LIMIT, result.reason)
