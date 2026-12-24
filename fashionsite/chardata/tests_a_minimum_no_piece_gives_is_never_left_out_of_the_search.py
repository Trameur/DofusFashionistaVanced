# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import unittest

from chardata import wakfu_build_options as options
from fashionistapulp import wakfu_closest, wakfu_solve
from fashionistapulp.structure import get_structure

LEVEL = 5


class AMinimumNoPieceGivesIsNeverLeftOutOfTheSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.structure = get_structure('wakfu')

    def arguments(self, **changes):
        choices = options.WakfuChoices(
            class_id=8, preset='damage_melee_single', elements=('fire',),
            minimums={'range': 1}, **changes)
        options.check(self.structure, LEVEL, choices)
        return options.solve_arguments(self.structure, LEVEL, choices)

    def test_a_range_no_set_reaches_is_said_infeasible(self):
        for left_out in ({}, {'sublimations': 'none', 'passives': 'none'}):
            with self.subTest(left_out=left_out):
                found = wakfu_solve.solve_build(
                    self.structure, seconds=40, **self.arguments(**left_out))
                self.assertFalse(found.worn)
                self.assertEqual(wakfu_solve.INFEASIBLE, found.reason)

    def test_the_closest_set_does_not_claim_it(self):
        reached, reason = wakfu_closest.nearest_minimums(
            self.structure, seconds=20, firm=('range',),
            **self.arguments(sublimations='none', passives='none'))
        self.assertIsNone(reached)
        self.assertEqual(wakfu_solve.INFEASIBLE, reason)
