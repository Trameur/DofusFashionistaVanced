# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

from django.test import SimpleTestCase

from chardata.tests_wakfu_turn_counts_rows_under_the_roles_conditions import (
    InventedSpells, totals)
from fashionistapulp import wakfu_turn, wakfu_value

LEVEL = 200
FIRE_AT_DISTANCE = wakfu_value.DamageDealer(('fire',), 'distance')
INFLICTED = wakfu_value.FINAL_DAMAGE


class APercentOfDamageInflictedIsWeighedBesideTheElementsOwnTests(SimpleTestCase):
    def setUp(self):
        spells = InventedSpells()
        self.addCleanup(spells.remove)
        book = spells.book()
        self.addCleanup(book.close)
        self.turn = wakfu_turn.TurnModel(book.spells(spells.CLASS, LEVEL), FIRE_AT_DISTANCE)

    def weight_and_slope(self, **point):
        point = totals(ap=8, wp=6, mp=3, hp=2000, dmg_fire_percent=500, **point)
        less, more = dict(point), dict(point)
        less[INFLICTED] -= 0.5
        more[INFLICTED] += 0.5
        weight = wakfu_value.linear_weights(FIRE_AT_DISTANCE, LEVEL, point, self.turn)
        return weight.get(INFLICTED, 0), 100 * (
            wakfu_value.value(FIRE_AT_DISTANCE, LEVEL, more, self.turn)
            - wakfu_value.value(FIRE_AT_DISTANCE, LEVEL, less, self.turn))

    def test_alone(self):
        weight, slope = self.weight_and_slope(final_dmg_in_percent=20)
        self.assertGreater(slope, 0)
        self.assertAlmostEqual(1, weight / slope, places=3)

    def test_beside_the_percent_of_the_element(self):
        weight, slope = self.weight_and_slope(final_dmg_in_percent=20, final_dmg_fire_percent=48)
        self.assertGreater(slope, 0)
        self.assertAlmostEqual(1, weight / slope, places=3)

    def test_under_the_floor_until_the_element_lifts_it(self):
        weight, slope = self.weight_and_slope(final_dmg_in_percent=-60, final_dmg_fire_percent=24)
        self.assertGreater(slope, 0)
        self.assertAlmostEqual(1, weight / slope, places=3)
