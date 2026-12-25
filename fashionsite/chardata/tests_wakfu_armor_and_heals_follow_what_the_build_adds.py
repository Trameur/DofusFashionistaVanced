"""What a build adds to the armor and the heals of its spells: the tables, the best turn and the
solver read one rule, and the page opens on the distance the set is made for."""

import collections
import os
import types

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data, wakfu_spells_data
from chardata.wakfu_deck import Deck
from chardata.wakfu_spells_view import (ALLY_ARMOR, DAMAGE, HEAL, SELF_ARMOR, Sheet,
                                        _rows_by_spell, best_turn, with_an_answer)
from fashionistapulp import wakfu_turn, wakfu_value

LEVEL = 245
FECA, ENIRIPSA = 1, 7
ALLIES, CASTER = 'Armor for allies', 'Armor for the caster'


def points(**more):
    return collections.Counter(dict({'ap': 12, 'mp': 5, 'wp': 6, 'hp': 5000}, **more))


def asked(goal, reach='melee', elements=()):
    return types.SimpleNamespace(goal=goal, reach=reach, berserk=False, deck_only=False,
                                 movement=None, elements=elements, target='single',
                                 orientation='front')


class WhatABuildAddsToItsArmorAndHealsTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(wakfu_encyclopedia_data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.index = wakfu_spells_data.index('en')
        self.classes = [ident for ident, _name in self.index.classes]

    def turn(self, class_id, goal, reach='melee', **totals):
        return best_turn(asked(goal, reach), points(**totals), class_id, LEVEL, Deck())

    def armor_rows(self, **totals):
        """{(class, spell): [(name, normal, critical)]} of the armor rows of the tables."""
        found = {}
        for class_id in self.classes:
            for ident, (rows, _notes) in _rows_by_spell(
                    class_id, LEVEL, Sheet(points(**totals)), self.index).items():
                kept = [(row['name'], row['normal'], row['critical'])
                        for row in rows if row['element'] == 'armor']
                if kept:
                    found[class_id, ident] = kept
        return found

    def test_the_armor_given_moves_the_turn_for_the_allies_and_not_the_one_for_the_caster(self):
        seen = collections.Counter()
        for class_id in self.classes:
            plain = {goal: self.turn(class_id, goal) for goal in (ALLY_ARMOR, SELF_ARMOR)}
            for given in (-100, 25):
                for goal, share in ((ALLY_ARMOR, 1 + given / 100), (SELF_ARMOR, 1)):
                    found = self.turn(class_id, goal, armor_given_percent=given)
                    self.assertAlmostEqual(
                        plain[goal].turn.damage * share, found.turn.damage, places=6,
                        msg=(class_id, goal, given))
                    for ident, worth in found.worths.items():
                        self.assertAlmostEqual(plain[goal].worths[ident] * share, worth, places=6)
                    seen[goal] += plain[goal].turn.damage > 0
        self.assertTrue(seen[ALLY_ARMOR] and seen[SELF_ARMOR])

    def test_the_armor_received_moves_the_turn_for_the_caster_alone(self):
        for class_id in self.classes:
            for goal, share in ((ALLY_ARMOR, 1), (SELF_ARMOR, 1.3)):
                self.assertAlmostEqual(
                    self.turn(class_id, goal).turn.damage * share,
                    self.turn(class_id, goal, armor_received_percent=30).turn.damage, places=6)

    def test_the_tables_give_each_side_its_own_armor(self):
        plain = self.armor_rows()
        added = self.armor_rows(armor_given_percent=100, armor_received_percent=-100)
        both = 0
        for key, rows in plain.items():
            wanted = []
            for name, normal, critical in rows:
                if name != CASTER:
                    wanted.append((ALLIES, 2 * normal, 2 * critical))
                if name != ALLIES:
                    wanted.append((CASTER, 0, 0))
                both += name not in (ALLIES, CASTER)
            self.assertEqual(wanted, added[key], key)
        self.assertTrue(both)

    def test_an_armor_that_only_may_reach_the_caster_is_shown_for_the_allies(self):
        unsure = [row for class_id in self.classes
                  for spell in wakfu_spells_data.figures(class_id, LEVEL).armor
                  for row in spell.rows
                  if {'allies', 'possibly_caster'} <= set(row.recipients or ())]
        self.assertTrue(unsure)
        for row in unsure:
            shown = [str(name) for name, _figures in
                     Sheet(points(armor_received_percent=30)).armor(row)]
            self.assertEqual([ALLIES], shown)

    def test_a_cast_of_the_turn_is_the_sum_of_the_armor_rows_of_its_table(self):
        totals = {'armor_given_percent': 25}
        compared = 0
        for class_id in self.classes:
            rows = _rows_by_spell(class_id, LEVEL, Sheet(points(**totals), 'melee'), self.index)
            spells = {one.id: one for one in wakfu_spells_data.figures(class_id, LEVEL).armor}
            for ident, worth in self.turn(class_id, ALLY_ARMOR, **totals).worths.items():
                if any(row.conditions - wakfu_turn.DEFAULT_CONDITIONS or row.unless or row.trees
                       for row in spells[ident].rows):
                    continue
                shown = sum(row['normal'] for row in rows[ident][0]
                            if row['element'] == 'armor' and row['name'] != CASTER)
                self.assertAlmostEqual(shown, worth, delta=len(rows[ident][0]))
                compared += 1
        self.assertTrue(compared)

    def test_a_heal_of_the_turn_is_the_mean_of_the_figures_of_its_table(self):
        totals = {'heal_in_percent': 400, 'ranged_dmg': 900, 'dmg_in_percent': 300,
                  'ferocity': 40, 'final_heal_in_percent': 80}
        chance = wakfu_value.critical_chance(40)
        compared = 0
        for class_id in self.classes:
            sheet = Sheet(points(**totals), 'distance',
                          aura=wakfu_spells_data.figures(class_id, LEVEL).aura)
            rows = _rows_by_spell(class_id, LEVEL, sheet, self.index)
            spells = {one.id: one for one in wakfu_spells_data.figures(class_id, LEVEL).heal}
            for ident, worth in self.turn(class_id, HEAL, 'distance', **totals).worths.items():
                spell = spells[ident]
                if not wakfu_turn.reaches(spell, 'distance') or any(
                        row.conditions - wakfu_turn.DEFAULT_CONDITIONS or row.unless or row.trees
                        or row.percent or row.mode == 'instead' for row in spell.rows):
                    continue
                shown = sum(((1 - chance) * row['normal'] + chance * row['critical'])
                            * (row['hits'] or 1)
                            for row in rows[ident][0] if str(row['name']) == 'Healing')
                self.assertAlmostEqual(shown, worth, delta=2 * sum(
                    row.hits for row in spell.rows), msg=(class_id, ident))
                compared += 1
        self.assertTrue(compared)

    def test_the_heals_performed_multiply_the_heals_of_the_tables(self):
        figures = wakfu_spells_data.figures(ENIRIPSA, LEVEL)
        for spell in figures.heal:
            for row in spell.rows:
                if row.percent:
                    continue
                plain, more = (Sheet(points(dmg_in_percent=300, **one), 'distance').heal(
                    spell, row) for one in ({}, {'final_heal_in_percent': 80}))
                for one, other in zip(plain, more):
                    self.assertAlmostEqual(one * 1.8, other, delta=2)

    def test_the_page_opens_on_the_distance_of_the_mastery_of_the_set(self):
        for class_id, goal in ((ENIRIPSA, HEAL), (FECA, ALLY_ARMOR)):
            for mastery, reach in (('ranged_dmg', 'distance'), ('melee_dmg', 'melee')):
                with self.subTest(goal=goal, mastery=mastery):
                    opened = with_an_answer(asked(goal, None), points(**{mastery: 1400}),
                                            class_id, LEVEL, Deck())
                    self.assertEqual((goal, reach), (opened.goal, opened.reach))

    def test_the_page_does_not_open_on_an_armor_the_build_brings_to_nothing(self):
        opened = with_an_answer(asked(ALLY_ARMOR, None, ['earth']), points(armor_given_percent=-100),
                                FECA, LEVEL, Deck())
        self.assertEqual(DAMAGE, opened.goal)
