# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus 3 and its beta the percent stage computes in float32 and floors like the client: 100 into 47 % lands 52, where integer math gives 53."""
import ctypes
import math

from django.test import SimpleTestCase

from fashionistapulp.combat.mitigation import mitigated, percent_stage
from fashionistapulp.combat.rules import load_rules

VERSIONS = ('dofus3', 'beta')
HITS = range(1, 1001)
PERCENTS = range(0, 101)
PERCENTS_BELOW_INTEGER_MATH = {22, 34, 35, 47, 48, 61, 74, 87, 93}


def _single(value):
    return ctypes.c_float(value).value


def client_percent(value, percent):
    """floor((float)value * max(0, 1f - (float)percent * 0.01f)), every step a C# float."""
    factor = max(0.0, _single(1.0 - _single(_single(percent) * _single(0.01))))
    return max(math.floor(_single(_single(value) * factor)), 0)


def integer_percent(value, percent):
    return max(value * (100 - percent) // 100, 0)


class TheFloat32PercentTests(SimpleTestCase):

    def test_a_hundred_into_forty_seven_percent_lands_fifty_two(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(52, mitigated(100, 47, load_rules(version)))
                self.assertEqual(53, integer_percent(100, 47))

    def test_every_percent_matches_the_float32_reference(self):
        for version in VERSIONS:
            rules = load_rules(version)
            for percent in range(-100, 300):
                misses = [value for value in HITS
                          if percent_stage(value, percent, rules) != client_percent(value, percent)]
                with self.subTest(version=version, percent=percent):
                    self.assertEqual([], misses)

    def test_these_percents_land_one_below_integer_math_and_never_above(self):
        rules = load_rules('dofus3')
        below = {}
        for percent in PERCENTS:
            for value in HITS:
                landed = percent_stage(value, percent, rules)
                exact = integer_percent(value, percent)
                self.assertIn(exact - landed, (0, 1), (value, percent))
                if landed != exact:
                    below.setdefault(percent, []).append(value)
        self.assertEqual(PERCENTS_BELOW_INTEGER_MATH, set(below))
        self.assertIn(100, below[47])
        self.assertEqual([150, 300, 550, 600, 650], below[22])

    def test_a_percent_at_or_above_a_hundred_lands_nothing_and_a_negative_one_raises(self):
        for version in VERSIONS:
            rules = load_rules(version)
            with self.subTest(version=version):
                self.assertEqual(0, mitigated(100, 100, rules))
                self.assertEqual(0, mitigated(100, 250, rules))
                self.assertEqual(150, mitigated(100, -50, rules))
