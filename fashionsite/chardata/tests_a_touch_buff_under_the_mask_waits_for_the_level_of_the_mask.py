# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Furia, Boliche and Capering count their boost only from the level the Psychopath mask is learned at."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import best_turn, castable_spells, without_rows_of_unknown_states

VERSIONS = ('touch', 'touchbeta')
MASK_LEVEL = 85
FURIA, BOLICHE, CAPER = 6115, 6097, 6105
LEARNED = {FURIA: 67, BOLICHE: 73, CAPER: 79}
STATS = dict.fromkeys(('str', 'int', 'cha', 'agi', 'pow', 'heals', 'perspedam', 'perweadam', 'neutdam', 'earthdam',
                       'firedam', 'waterdam', 'airdam', 'pshdam', 'cridam', 'ch', 'dam'), 0)


def _elements(spell):
    return [str(element) for element in spell.effects.elements]


class TheBoostWaitsForTheMaskTests(SimpleTestCase):

    def _spells(self, version, level):
        return {castable.spell_id: castable.spell for castable in castable_spells('Masqueraider', level, version)}

    def test_the_cast_carries_its_boost_only_from_the_level_of_the_mask(self):
        for version in VERSIONS:
            for spell_id, learned in LEARNED.items():
                for level in (learned, MASK_LEVEL - 1, MASK_LEVEL, 200):
                    with self.subTest(version=version, spell=spell_id, level=level):
                        spell = self._spells(version, level)[spell_id]
                        boosts = [name for name in _elements(spell) if name.startswith('buff_')]
                        self.assertEqual(int(level >= MASK_LEVEL), len(boosts))
                        self.assertEqual(level >= MASK_LEVEL, bool(spell.assumed_states))
                        self.assertEqual(len(spell.effects.elements), len(spell.effects.non_crit_ranges))

    def test_two_furias_hit_twice_the_same_below_the_mask_and_more_from_it(self):
        for version in VERSIONS:
            for level in (LEARNED[FURIA], MASK_LEVEL - 1, MASK_LEVEL):
                with self.subTest(version=version, level=level):
                    furia = [castable for castable in castable_spells('Masqueraider', level, version)
                             if castable.spell_id == FURIA]
                    stats = dict(STATS, str=300, hp=1000)
                    cost = furia[0].cost
                    once, _ = best_turn(stats, furia, cost, game_version=version, caster_level=level)
                    twice, order = best_turn(stats, furia, 2 * cost, game_version=version, caster_level=level)
                    self.assertEqual(2, len(order))
                    if level < MASK_LEVEL:
                        self.assertAlmostEqual(2 * once, twice, places=3)
                    else:
                        self.assertGreater(twice, 2 * once)

    def test_the_shared_table_is_left_as_it_was(self):
        for version in VERSIONS:
            for spell in get_damage_spells_for_version(version)['Masqueraider']:
                if spell.spell_id not in LEARNED:
                    continue
                with self.subTest(version=version, spell=spell.spell_id):
                    before = _elements(spell)
                    self.assertLess(len(_elements(without_rows_of_unknown_states(spell, MASK_LEVEL - 1))), len(before))
                    self.assertEqual(before, _elements(spell))
                    self.assertIs(spell, without_rows_of_unknown_states(spell, MASK_LEVEL))
