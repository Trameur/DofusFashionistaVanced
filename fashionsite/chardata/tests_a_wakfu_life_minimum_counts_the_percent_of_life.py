# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A life minimum counts every percent of life of the build: a search never says that no set
exists when the percent reaches it, and never returns a set the percent takes under it."""

from chardata import wakfu_build_options as options
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)
from fashionistapulp import (wakfu_closest, wakfu_criteria, wakfu_defense, wakfu_legality,
                             wakfu_solve)
from fashionistapulp.structure import get_structure

PERCENT = wakfu_defense.LIFE_PERCENT
ONE_PER_POSITION = {110: (1, 1, 'normal', ())}
SIXTY_MORE = {1: state(lines=[('A', PERCENT, 60, 0, ())], cap=1)}
THIRTY_LESS = {1: state(lines=[('A', PERCENT, -30, 0, ()), ('A', 'ferocity', 50, 0, ())],
                        cap=1)}
STEPS = {1: state(lines=[('A', PERCENT, 0, 7, ())], cap=3),
         2: state(lines=[('A', PERCENT, -9, 0, ()), ('A', 'hp', 300, 0, ())], cap=1)}
TWO_PER_POSITION = {110: (1, 1, 'normal', ()), 120: (2, 1, 'normal', ())}


class TheLifeMinimumOfTheModelTests(SublimationModelCase):
    def asked(self, life):
        """The minimum of the model for this maximum life."""
        base = wakfu_criteria.base_values(self.structure, ALPHA).get('hp', (0, 0))[0]
        return {'hp': life - wakfu_defense.raw_life(LEVEL, {}) + base}

    def best_raw_life(self):
        _build, worn = self.sublimate({'hp': 1}, sublimations=None)
        return wakfu_defense.raw_life(LEVEL, worn.totals)

    def solved(self, life, weights=None):
        build, worn = self.sublimate(weights or {'ferocity': 1}, minimums=self.asked(life))
        if worn is not None:
            self.assertGreaterEqual(wakfu_defense.life(LEVEL, worn.totals), life)
            self.assertEqual([], self.rules_broken(worn, minimums=self.asked(life)))
            self.assert_objective_is_read_back(build, worn)
        return worn

    def test_a_life_only_the_percent_reaches_is_found_to_the_last_point(self):
        self.invent(SIXTY_MORE, ONE_PER_POSITION)
        most = self.best_raw_life() * 160 // 100
        self.assertEqual(most, wakfu_defense.life(LEVEL, self.solved(most).totals))
        self.assertIsNone(self.solved(most + 1))

    def test_a_percent_under_zero_is_taken_off_before_the_minimum_is_read(self):
        self.invent(THIRTY_LESS, ONE_PER_POSITION)
        raw = self.best_raw_life()
        self.assertEqual(-30, self.solved(raw * 70 // 100).totals[PERCENT])
        self.assertEqual(0, self.solved(raw).totals.get(PERCENT, 0))
        self.assertIsNone(self.solved(raw + 1))

    def test_a_percent_that_comes_in_steps_reaches_what_maximising_life_reaches(self):
        self.invent(STEPS, TWO_PER_POSITION)
        most = low = self.best_raw_life()
        high = 2 * low
        while low < high:
            life = (low + high + 1) // 2
            worn = self.solved(life)
            if worn is None:
                high = life - 1
            else:
                low = most = wakfu_defense.life(LEVEL, worn.totals)
        self.assertGreaterEqual(most, self.best_raw_life() * 121 // 100)
        self.assertIsNone(self.solved(most + 1))

    def test_the_checker_reads_the_percent_of_the_set(self):
        self.invent(SIXTY_MORE, ONE_PER_POSITION)
        life = self.best_raw_life() * 160 // 100
        worn = self.solved(life)
        self.assertEqual([wakfu_legality.MINIMUM],
                         self.rules_broken(worn, minimums=self.asked(life + 1)))


class TheLifeMinimumOfABuildTests(SublimationModelCase):
    LEVEL = 125

    def solved(self, seconds=90, **minimums):
        structure = get_structure('wakfu')
        choices = options.WakfuChoices(
            class_id=8, preset='damage_melee_single', elements=('fire',), minimums=minimums)
        arguments = options.solve_arguments(structure, self.LEVEL, choices)
        return structure, arguments, wakfu_solve.solve_build(
            structure, seconds=seconds, rounds=1, **arguments)

    def test_a_life_above_the_raw_life_of_any_set_is_reached_with_the_percent(self):
        _structure, _arguments, plain = self.solved()
        raw = wakfu_defense.raw_life(self.LEVEL, plain.totals)
        _structure, _arguments, found = self.solved(hp=2 * int(raw))
        self.assertTrue(found.worn)
        self.assertGreaterEqual(wakfu_defense.life(self.LEVEL, found.totals), 2 * int(raw))
        self.assertLess(wakfu_defense.raw_life(self.LEVEL, found.totals), 2 * int(raw))

    def test_the_closest_life_is_one_a_set_has(self):
        structure, arguments, _found = self.solved(seconds=1)
        base = wakfu_criteria.base_values(structure, 8).get('hp', (0, 0))[0]
        shift = wakfu_defense.raw_life(self.LEVEL, {}) - base
        arguments['minimums'] = {'hp': 10 ** 6 - shift}
        nearest, reason = wakfu_closest.nearest_minimums(structure, seconds=150, **arguments)
        self.assertIsNone(reason)
        self.assertLess(nearest['hp'] + shift, 10 ** 6)
        _structure, _arguments, found = self.solved(hp=nearest['hp'] + shift)
        self.assertTrue(found.worn)
        self.assertGreaterEqual(wakfu_defense.life(self.LEVEL, found.totals),
                                nearest['hp'] + shift)
