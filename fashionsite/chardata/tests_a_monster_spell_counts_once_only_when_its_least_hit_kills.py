# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster's spell counts once in its turn when its least hit takes all the build's HP, whatever face lands."""

from django.test import SimpleTestCase

from chardata import attackers
from chardata.monster_damage import CRITICAL_ONLY, NORMAL_ONLY
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import (WITH_CHARACTERISTICS, fire_hit, row,
                                                                            spell, target, total, turn)

KRTEK = 2793


class ASpellThatKillsTests(SimpleTestCase):

    def _casts(self, rows, hp, **fields):
        return [(times, cast.kills) for cast, times in turn(spell(rows, cost=3, **fields), on=target(hp=hp)).casts]

    def test_dice_above_the_hp_that_the_resistances_bring_below_it_are_cast_again(self):
        weak = {'percent_damage_bonus': -100, 'damage_bonus': 0}
        played = turn(spell([row(110)], cost=3), on=target(hp=95), stats=weak)
        self.assertLess(played.casts[0][0].now, 95)
        self.assertEqual([(3, False)], [(times, cast.kills) for cast, times in played.casts])
        self.assertAlmostEqual(3 * played.casts[0][0].now, total(played))
        self.assertEqual(1, attackers.turns_to_take(95, played))

    def test_the_least_hit_decides(self):
        self.assertEqual([(1, True)], self._casts([row(110)], 100))
        self.assertGreater(fire_hit(110), 100)

    def test_a_lethal_critical_alone_is_no_kill(self):
        rows = [row(10, critical=NORMAL_ONLY), row(500, critical=CRITICAL_ONLY)]
        self.assertEqual([(3, False)], self._casts(rows, 400, crit=0.05))
        self.assertEqual([(1, True)], self._casts(rows, 400, crit=1.0))

    def test_the_lethal_faces_must_reach_the_same_cell(self):
        rows = [row(184, kind='fixed', critical=NORMAL_ONLY),
                row(184, kind='fixed', critical=CRITICAL_ONLY, zone='O1')]
        build = target(hp=184).replace(percent=(0,) * 5, flat=(0,) * 5, crit_flat=0)
        played = turn(spell(rows, crit=0.5), on=build)
        self.assertEqual([(3, False)], [(times, cast.kills) for cast, times in played.casts])
        self.assertAlmostEqual(276, total(played))

    def test_a_lethal_hit_that_comes_later_is_no_kill(self):
        self.assertEqual([(3, False)], self._casts([row(5), row(500, when=attackers.TURN_BEGIN)], 400))

    def test_krtek_casts_wrong_choice_twice_at_a_build_its_least_hit_leaves_alive(self):
        for version in WITH_CHARACTERISTICS:
            build = target(hp=250).replace(version=version, level=20, percent=(10,) * 5, flat=(5,) * 5,
                                           crit_flat=0)
            played = attackers.monster_turn(version, KRTEK, 1, build)
            with self.subTest(version=version):
                self.assertEqual([('Wrong Choice', 2, False)], [
                    (cast.spell.name, times, cast.kills) for cast, times in played.casts])
