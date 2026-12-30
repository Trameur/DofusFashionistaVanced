# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two equal hits of a monster spell are two lines when both areas hold the aimed cell, one line when they cannot meet."""
import sqlite3

from django.test import SimpleTestCase

from chardata import monster_damage


class AimedHitTests(SimpleTestCase):

    def _lines(self, *zones, chance=0):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.execute('CREATE TABLE monster_spell_damage (spell_ankama_id, grade, position, critical, '
                     'kind, element, dice_num, dice_side, target_mask, triggers, delay, random, zone)')
        conn.executemany("INSERT INTO monster_spell_damage VALUES "
                         "(10, 1, ?, 0, 'damage', 2, 20, 30, 'A', 'I', 0, ?, ?)",
                         [(position, chance, zone) for position, zone in enumerate(zones)])
        return len(monster_damage._rows_by_spell_grade(conn.cursor(), [10])[10, 1])

    def test_areas_that_both_hold_the_aimed_cell_add_up(self):
        self.assertEqual(2, self._lines('P1', 'C2'))
        self.assertEqual(2, self._lines('X1', '+1'))
        self.assertEqual(3, self._lines('P1', 'P1', 'C3'))

    def test_a_ring_around_the_aimed_cell_adds_no_line(self):
        self.assertEqual(1, self._lines('P1', 'O2'))
        self.assertEqual(1, self._lines('C1', 'C3,2'))

    def test_orthogonal_and_diagonal_arms_that_never_meet_stay_one_line(self):
        self.assertEqual(1, self._lines('Q1', '#1'))

    def test_a_draw_stays_one_line(self):
        self.assertEqual(1, self._lines('P1', 'C2', chance=50))
