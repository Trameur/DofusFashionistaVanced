# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster's critical whose effects neither hit nor kill weighs nothing in its turn, the plain hit only its own odds."""
import sqlite3

from django.test import SimpleTestCase

from chardata import attackers
from chardata.attackers import Row, Spell
from chardata.targets import Target
from chardata.tests import itemscraper_module
from fashionistapulp.combat.rules import load_rules

HIT, HEAL, KILL = 97, 1109, 141
KINDS = {HIT: 'damage', HEAL: None, KILL: None}
STATS = {name: 0 for name in (
    'strength', 'intelligence', 'chance', 'agility', 'percent_damage_bonus', 'damage_bonus',
    'earth_damage_bonus', 'fire_damage_bonus', 'water_damage_bonus', 'air_damage_bonus',
    'neutral_damage_bonus', 'critical_hit_bonus', 'critical_damage_bonus')}
PLAYER = Target(version='dofus3', kind='build', ref=('b', 1), level=200, hp=3000, percent=(0,) * 5,
                flat=(0,) * 5, crit_flat=0, is_player=True)


def _row(effect_id, **extra):
    return dict({'actionId': effect_id, 'diceNum': 40, 'diceSide': 0, 'm_flags': 79}, **extra)


class TheStoredCriticalTests(SimpleTestCase):

    def _spares(self, *critical, chance=20):
        level = {'effects': {'Array': [_row(HIT)]}, 'criticalEffect': {'Array': list(critical)},
                 'criticalHitProbability': chance}
        return itemscraper_module('store_monster_spells').critical_spares(level, KINDS)

    def test_only_a_listed_critical_that_neither_hits_nor_kills_spares_the_target(self):
        for expected, critical in ((True, [_row(HEAL)]), (False, [_row(HEAL), _row(HIT)]),
                                   (False, [_row(KILL)]), (False, []),
                                   (False, [_row(HEAL, forClientOnly=True)])):
            with self.subTest(critical=critical):
                self.assertEqual(expected, self._spares(*critical))

    def test_a_spell_that_never_crits_spares_nothing(self):
        self.assertFalse(self._spares(_row(HEAL), chance=0))


class TheTurnTests(SimpleTestCase):

    def _worth(self, spares):
        plain = Row('damage', 2, 40, 40, None, None, 1.0, 'P1', 0)
        spell = Spell(1, 'Bite', 3, None, 0, 0.2, None, False, [plain], critical_spares=spares)
        return attackers.one_cast(spell, STATS, PLAYER, load_rules('dofus3')).now

    def test_the_plain_hit_weighs_its_own_odds_when_the_critical_spares(self):
        self.assertAlmostEqual(0.8 * 40, self._worth(True))
        self.assertAlmostEqual(40, self._worth(False))

    def _read(self, column):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE monster_spells (monster_ankama_id, position, spell_ankama_id, grade_mapping);
            CREATE TABLE monster_spell_names (spell_ankama_id, language, name);
            CREATE TABLE monster_spell_damage (spell_ankama_id, grade, position, critical, kind, element,
                dice_num, dice_side, target_mask, triggers, delay, random, zone);
            CREATE TABLE monster_spell_levels (spell_ankama_id, grade, ap_cost, range_min, range_max,
                max_per_turn, max_per_target, cast_interval, initial_cooldown, critical_chance,
                states_criterion, relays_damage%s);
            INSERT INTO monster_spells VALUES (1, 0, 10, '1');
            INSERT INTO monster_spell_damage VALUES (10, 1, 0, 0, 'damage', 2, 40, 0, 'A', 'I', 0, 0, 'P1');
            INSERT INTO monster_spell_levels VALUES (10, 1, 3, 1, 1, 0, 0, 0, 0, 20, NULL, 0%s);
        """ % ((', critical_spares', ', 1') if column else ('', '')))
        spells, _held = attackers.read_spells(conn.cursor(), 'dofus3', 1, 1, STATS, 'en')
        return spells[0].critical_spares

    def test_the_stored_mark_reaches_the_turn_and_a_file_without_it_keeps_the_stand_in(self):
        self.assertIs(True, self._read(True))
        self.assertIs(False, self._read(False))
