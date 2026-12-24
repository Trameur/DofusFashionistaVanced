# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A minimum the player asks for holds in the solved set, in the units the player reads."""

import unittest

from chardata import wakfu_build_options as options
from fashionistapulp import wakfu_criteria, wakfu_defense, wakfu_solve
from fashionistapulp.structure import get_structure

LEVEL = 35


class AWakfuMinimumHoldsOrIsSaidUnreachableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.structure = get_structure('wakfu')
        cls.plain = cls.solved()

    @classmethod
    def solved(cls, **minimums):
        choices = options.WakfuChoices(
            class_id=8, preset='damage_melee_single', elements=('fire',), minimums=minimums)
        options.check(cls.structure, LEVEL, choices)
        return wakfu_solve.solve_build(
            cls.structure, seconds=40,
            **options.solve_arguments(cls.structure, LEVEL, choices))

    def test_a_block_and_a_life_minimum_hold(self):
        life = wakfu_defense.life(LEVEL, self.plain.totals)
        block = self.plain.totals.get('block', 0)
        asked = {'hp': int(life) + 20, 'block': int(block) + 5}
        found = self.solved(**asked)
        self.assertTrue(found.worn)
        self.assertGreaterEqual(wakfu_defense.life(LEVEL, found.totals), asked['hp'])
        self.assertGreaterEqual(found.totals.get('block', 0), asked['block'])

    def test_a_critical_chance_minimum_counts_the_base_value_of_the_class_once(self):
        base = wakfu_criteria.base_values(self.structure, 8)['ferocity'][0]
        reached = []
        for asked in range(base + 1, base + 20):
            choices = options.WakfuChoices(
                class_id=8, preset='damage_melee_single', elements=('fire',),
                minimums={'ferocity': asked}, runes='none', sublimations='none',
                passives='none', aptitudes='none')
            found = wakfu_solve.solve_build(
                self.structure, seconds=20,
                **options.solve_arguments(self.structure, 5, choices))
            if not found.worn:
                break
            reached.append(found.totals.get('ferocity', 0) + base)
            self.assertGreaterEqual(reached[-1], asked)
        self.assertEqual(wakfu_solve.INFEASIBLE, found.reason)
        self.assertEqual(asked, max(reached) + 1)

    def test_a_minimum_nothing_reaches_is_said_infeasible(self):
        found = self.solved(ap=60)
        self.assertFalse(found.worn)
        self.assertEqual(wakfu_solve.INFEASIBLE, found.reason)

    def test_minimums_need_a_preset_and_a_known_stat(self):
        plain = {'level': LEVEL, 'elements': ('fire',), 'reach': 'melee'}
        with self.assertRaises(ValueError):
            wakfu_solve.solve_build(self.structure, minimums={'ap': 8}, **plain)
        with self.assertRaises(ValueError):
            wakfu_solve.solve_build(
                self.structure, level=LEVEL, elements=('fire',), reach=None, class_id=8,
                preset='damage_melee_single', minimums={'no_such_stat': 1})
