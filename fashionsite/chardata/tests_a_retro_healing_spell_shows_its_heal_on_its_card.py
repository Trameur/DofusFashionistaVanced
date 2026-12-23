# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.defense_turn import defense_rows
from chardata.spell_buffs import get_damage_spells_for_version

VERSIONS = ('retro', 'retrobeta')
# {spell id: (last rank, its critical, each turn or at once)}, from effect 108 of the lang files
HEALS = {121: ((17, 25), (40, 40), False), 124: ((11, 14), (20, 20), False), 130: ((7, 11), (12, 12), False),
         131: ((3, 6), (6, 6), True), 135: ((36, 45), (36, 45), False), 139: ((80, 125), (126, 126), False),
         140: ((401, 500), (851, 851), False), 197: ((16, 16), (16, 16), True), 412: ((36, 75), (76, 80), False)}
# Two heals in one list, and nothing in the lang says who gets which
TWO_HEALS = (25, 59, 102, 119, 192)
DRAWN = (47, 101)


def _cards(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values() for spell in spells}


class ARetroHealingSpellShowsItsHealOnItsCardTests(SimpleTestCase):

    def test_each_spell_with_one_sure_heal_shows_it(self):
        for version in VERSIONS:
            cards = _cards(version)
            self.assertEqual(set(HEALS), {spell_id for spell_id, spell in cards.items()
                                          if any(spell.effects.heals or ())})
            for spell_id, (plain, critical, each_turn) in HEALS.items():
                with self.subTest(version=version, spell=spell_id):
                    spell = cards[spell_id]
                    index = spell.effects.heals.index(True)
                    normal, crit = (ranges[index][-1] for ranges
                                    in (spell.effects.non_crit_ranges, spell.effects.crit_ranges))
                    self.assertEqual(plain, (normal.min_dam, normal.max_dam))
                    self.assertEqual(critical, (crit.min_dam, crit.max_dam))
                    self.assertEqual(each_turn, spell.delayed.get(index) == 'later_turn')

    def test_the_defence_rows_give_the_same_heals(self):
        for version in VERSIONS:
            seen = set()
            for entries in defense_rows(version).values():
                for entry in entries:
                    if entry['spell_id'] not in HEALS:
                        continue
                    seen.add(entry['spell_id'])
                    with self.subTest(version=version, spell=entry['name']):
                        self.assertEqual({HEALS[entry['spell_id']][0]},
                                         {(row['min'], row['max']) for rows in entry['rows'][-1].values()
                                          for row in rows['normal'] if row['kind'] == 'heal'})
            self.assertEqual(set(HEALS), seen)

    def test_a_drawn_heal_or_one_of_two_is_not_shown(self):
        for version in VERSIONS:
            cards = _cards(version)
            for spell_id in TWO_HEALS + DRAWN:
                with self.subTest(version=version, spell=spell_id):
                    self.assertFalse(spell_id in cards and any(cards[spell_id].effects.heals or ()))

    def test_a_healing_word_adds_nothing_to_the_damage_turn(self):
        from chardata.spell_combo import Castable, _average
        for spell_id in (121, 140):
            self.assertEqual(0, _average(Castable(_cards('retro')[spell_id], 5, crit=False).hits))
