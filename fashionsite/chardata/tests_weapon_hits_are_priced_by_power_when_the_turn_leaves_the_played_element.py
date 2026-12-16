# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The price of a weapon's hits stays bounded when the played characteristic barely moves the turn, and is untouched otherwise."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.weapon_terms import LEAST_SHARE_OF_POWER, terms_on_stats

POWER_SLOPE = 2.0
GAIN = 300.0


class _Reader(object):
    """A turn of 1000 plus a set slope per point of each stat, where the one weapon adds GAIN."""

    def __init__(self, **slopes):
        self.slopes = dict(slopes, pow=POWER_SLOPE)

    def full(self, weapon=None, deltas=None):
        return 1000.0 + sum(self.slopes.get(key, 0) * step for key, step in (deltas or {}).items())

    def lower_gain(self, weapon):
        return GAIN

    gain = lower_gain


def _term(weights, **slopes):
    weapons = {1: SimpleNamespace(weapon=SimpleNamespace(id=1))}
    return terms_on_stats(_Reader(**slopes), dict(weights, pow=120), None, weapons).get(1)


class AWeaponIsPricedByTheTurnItsElementMovesTests(SimpleTestCase):

    def test_a_turn_cast_in_the_played_element_pays_the_characteristic_alone(self):
        for share in (1.0, 0.75, 0.45):
            with self.subTest(share=share):
                slope = share * POWER_SLOPE
                self.assertAlmostEqual(GAIN * 180 / slope, _term({'int': 180}, int=slope))

    def test_a_characteristic_that_barely_moves_the_turn_pays_no_more_than_the_floor(self):
        floor = GAIN * 180 / (LEAST_SHARE_OF_POWER * POWER_SLOPE)
        for share in (0.39, 0.1, 0.001, 0.000001):
            with self.subTest(share=share):
                self.assertAlmostEqual(floor, _term({'int': 180}, int=share * POWER_SLOPE))

    def test_two_played_elements_share_what_power_adds(self):
        both = {'str': 180, 'int': 180}
        self.assertAlmostEqual(GAIN * 180 / (POWER_SLOPE / 2), _term(both, str=1.0, int=1.0))
        self.assertAlmostEqual(GAIN * 180 / (POWER_SLOPE / 2), _term(both, str=POWER_SLOPE, int=0))
        self.assertAlmostEqual(GAIN * 180 / (LEAST_SHARE_OF_POWER * POWER_SLOPE / 2),
                               _term(both, str=0.01, int=0))

    def test_a_characteristic_that_adds_nothing_still_prices_no_weapon(self):
        self.assertIsNone(_term({'int': 180}, int=0))
