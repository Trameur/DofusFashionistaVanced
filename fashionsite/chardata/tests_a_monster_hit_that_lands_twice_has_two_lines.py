# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster's page gives a line to each hit a cast lands on one player, even two of the same dice, and one line to hits that never land together."""
import sqlite3
from collections import Counter

from django.test import SimpleTestCase

from chardata import monster_damage
from fashionistapulp.fashionista_config import get_items_db_path

VERSIONS = ('dofus3', 'beta', 'dofus2')
DRYING_OUT, SYRUPY_MUD, LILGREY, DINGOBALL, INTERLUDE, HYRKULEAN_BLOW = 2970, 1079, 1324, 6409, 3857, 9087


def _rows(*rows):
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE monster_spell_damage (spell_ankama_id, grade, position, kind, element, '
                 'dice_num, dice_side, target_mask, triggers, delay, random, zone, critical)')
    for position, (mask, triggers, chance, zone) in enumerate(rows):
        conn.execute('INSERT INTO monster_spell_damage VALUES (1, 1, ?, ?, 2, 5, 8, ?, ?, 0, ?, ?, 0)',
                     (position, 'damage', mask, triggers, chance, zone))
    try:
        return len(monster_damage._rows_by_spell_grade(conn.cursor(), [1])[1, 1])
    finally:
        conn.close()


class ARepeatedHitTests(SimpleTestCase):

    def test_two_hits_on_the_same_player_make_two_lines(self):
        self.assertEqual(2, _rows(('A', 'I', 0, 'P1'), ('A', 'I', 0, 'P1')))
        self.assertEqual(2, _rows(('A', 'I', 0, 'P1'), ('g,A', 'TE', 0, 'P1')))

    def test_hits_that_never_land_together_for_sure_make_one(self):
        for other in (('A', 'I', 0, 'O2'), ('A,E279', 'I', 0, 'P1'), ('A', 'H', 0, 'P1'), ('g', 'I', 0, 'P1')):
            with self.subTest(other=other):
                self.assertEqual(1, _rows(('A', 'I', 0, 'P1'), other))
        self.assertEqual(1, _rows(('A', 'I', 20, 'P1'), ('A', 'I', 20, 'P1')))

    def test_the_games_own_spells(self):
        for version in VERSIONS:
            conn = sqlite3.connect(get_items_db_path(version))
            try:
                rows = monster_damage._rows_by_spell_grade(conn.cursor(), [
                    DRYING_OUT, SYRUPY_MUD, LILGREY, DINGOBALL, INTERLUDE, HYRKULEAN_BLOW])
            finally:
                conn.close()
            found = 0
            for spell, times in ((DRYING_OUT, 2), (SYRUPY_MUD, 2), (LILGREY, 1), (DINGOBALL, 1),
                                 (INTERLUDE, 1), (HYRKULEAN_BLOW, 1)):
                if (spell, 1) not in rows:
                    continue
                found += 1
                with self.subTest(version=version, spell=spell):
                    self.assertEqual(times, max(Counter(rows[spell, 1]).values()))
            self.assertEqual(2 if version == 'dofus2' else 6, found)
