# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A critical hit the target's critical resistance stops deals nothing at its odds; the normal hit stands in only for a spell that lists no critical one."""

from django.test import SimpleTestCase

from chardata.spell_combo import (_late_landed, best_turn, castable_spells, crit_chance, delayed_by_cast,
                                  final_multiplier, one_cast_damage)
from chardata.targets import monster_target
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
TREEMBLE = 5784
LEVEL = 200
STATS = {'str': 450, 'agi': 480, 'int': 470, 'cha': 460, 'pow': 90, 'dam': 30, 'cridam': 25,
         'ch': 45, 'ap': 11, 'hp': 3900}


class AResistedCriticalTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _fight(self, version):
        set_current_game_version(version)
        stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
        stats.update(STATS)
        target = monster_target(version, TREEMBLE, 1, 'en')
        self.assertGreater(target.crit_flat, 1000)
        return stats, castable_spells('Cra', LEVEL, version), target

    def _normal(self, spell, stats, target):
        return _late_landed(spell, spell.plain_alternatives, stats, False, final_multiplier(stats), target)

    def test_one_cast_is_worth_its_normal_hit_at_the_odds_of_no_critical(self):
        for version in VERSIONS:
            stats, spells, target = self._fight(version)
            checked = 0
            for spell in spells:
                if not spell.crit_rate or spell.buffs or spell.counter or not any(spell.crit_alternatives):
                    continue
                normal, late = self._normal(spell, stats, target)
                if not normal:
                    continue
                checked += 1
                kept = 1 - crit_chance(spell.crit_rate, stats, version)
                now, later = one_cast_damage(stats, spell, game_version=version, caster_level=LEVEL,
                                             target=target)
                with self.subTest(version=version, spell=spell.name):
                    self.assertAlmostEqual((normal - late) * kept, now)
                    self.assertAlmostEqual(late * kept, later)
            self.assertGreater(checked, 10)

    def test_a_recast_takes_back_the_late_hit_the_first_cast_left(self):
        for version in VERSIONS:
            stats, spells, target = self._fight(version)
            growing = [spell for spell in spells if getattr(spell, 'recasts', None) and spell.delayed_plain]
            self.assertTrue(growing)
            for spell in growing:
                late = self._normal(spell, stats, target)[1]
                kept = 1 - crit_chance(spell.crit_rate, stats, version)
                order = best_turn(stats, [spell], 2 * spell.cost, game_version=version, caster_level=LEVEL,
                                  target=target)[1]
                first, second = delayed_by_cast(stats, [spell], order, game_version=version, target=target)
                grown = _late_landed(spell, spell.recasts[0][0], stats, False, final_multiplier(stats),
                                     target)[1]
                with self.subTest(version=version, spell=spell.name):
                    self.assertAlmostEqual(late * kept, first)
                    self.assertAlmostEqual((grown - late) * kept, second)

    def test_a_spell_that_lists_no_critical_hit_keeps_its_normal_one(self):
        stats, spells, target = self._fight('dofus3')
        spell = next(spell for spell in spells if spell.crit_rate and any(spell.crit_alternatives)
                     and not spell.buffs and not spell.late_by_effect
                     and self._normal(spell, stats, target)[0])
        spell.crit_alternatives = []
        self.assertAlmostEqual(self._normal(spell, stats, target)[0], one_cast_damage(
            stats, spell, game_version='dofus3', caster_level=LEVEL, target=target)[0])
