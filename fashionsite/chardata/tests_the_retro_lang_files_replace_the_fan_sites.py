# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The drops, the monster grades and the pet caps of Retro read in the game's own lang files."""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import get_monsters_retro as drops  # noqa: E402
import scrape_retro_pet_bonuses as pets  # noqa: E402
import store_item_obtainment  # noqa: E402
import store_retro_monster_grades as grades  # noqa: E402

GRADE = {'level': 10, 'lp': 90, 'ap': 6, 'mp': -1, 'ap_dodge': 1, 'mp_dodge': 2, 'earth': 3, 'air': 4, 'fire': 5,
         'water': 6, 'neutral': 7}
GRADE_ROW = (31, 1, 10, 90, 6, None, 1, 2, 3, 4, 5, 6, 7)
KEPT_ROW = (557, 1, 100, 4000, 10, 5, 0, 0, 0, 0, 0, 0, 0)


class TheDropsComeFromTheLangTests(SimpleTestCase):

    def test_a_monster_without_a_table_keeps_its_drops_and_the_others_take_the_lang_ones(self):
        current = {'10': [{'monster_ankama_id': 1, 'names': {}, 'rates': [9.0]}],
                   '20': [{'monster_ankama_id': 2, 'names': {'fr': 'Bouftou'}, 'rates': [3.0]}]}
        lang = {(11, 1): {'t': [50.0], 'sr': 10}, (12, 1): {'t': [0.0]}}
        index, kept = drops.client_drops(current, lang, {1: {'fr': 'Tofu'}})
        self.assertEqual({'11': [{'monster_ankama_id': 1, 'names': {'fr': 'Tofu'}, 'rates': [5.0]}],
                          '20': current['20']}, index)
        self.assertEqual([(20, 2)], kept)


class TheMonsterGradesComeFromTheLangTests(SimpleTestCase):

    def test_a_monster_without_life_points_keeps_its_rows(self):
        lang = {31: {1: GRADE}, 557: {1: dict(GRADE, lp=None)}, 9: {1: GRADE}}
        self.assertEqual(([GRADE_ROW, KEPT_ROW], [557]),
                         grades.client_grade_rows(lang, [KEPT_ROW, (31, 1) + (0,) * 11], {31, 557}))

    def test_a_rebuilt_database_takes_the_missing_monsters_from_the_one_saved_before_it(self):
        with tempfile.TemporaryDirectory() as folder:
            rebuilt, saved = (os.path.join(folder, name) for name in ('rebuilt.db', 'saved.db'))
            with contextlib.closing(sqlite3.connect(rebuilt)) as conn:
                conn.execute('CREATE TABLE monster_names (monster_ankama_id INTEGER)')
                conn.executemany('INSERT INTO monster_names VALUES (?)', [(31,), (557,)])
                conn.commit()
            with contextlib.closing(sqlite3.connect(saved)) as conn:
                conn.execute(grades.GRADES_TABLE)
                conn.execute('INSERT INTO monster_grades VALUES (%s)' % ','.join('?' * 13), KEPT_ROW)
                conn.commit()
            with mock.patch.object(grades, 'DB_PATH', rebuilt), \
                    mock.patch.object(grades, 'read_lang_grades', return_value={31: {1: GRADE}}), \
                    mock.patch.object(store_item_obtainment, '_save_db_to_dump'), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    grades.store_client_grades()
                grades.store_client_grades(saved)
            with contextlib.closing(sqlite3.connect(rebuilt)) as conn:
                self.assertEqual([GRADE_ROW, KEPT_ROW], conn.execute('SELECT * FROM monster_grades').fetchall())


class ThePetCapsComeFromTheLangTests(SimpleTestCase):

    def test_a_pet_filled_for_the_first_time_leaves_the_numbers_of_the_others_alone(self):
        items = {str(number): {'t': pets.PET_TYPE, 'ef': caps} for number, caps in
                 ((1, {'c17': 50}), (2, {'c14': 80, 'c12': 26}), (3, {'c17': 50}), (4, {'c49': 10}), (5, {}))}
        names = {1: 'Bow Meow', 2: 'Wabbit', 3: 'Solar Bear', 4: 'Solar Bear', 5: 'Snow Bow Meow'}
        current = {'Bow Meow': [], 'Snow Bow Meow': [['Prospecting', 40]], 'Solar Bear': [],
                   'Wabbit': [['Wisdom', 27], ['Agility', 80]]}
        result, kept = pets.client_bonuses(items, names, sorted(set(names.values())), current)
        self.assertEqual([('Snow Bow Meow', [['Prospecting', 40]]), ('Solar Bear', []),
                          ('Wabbit', [['Wisdom', 26], ['Agility', 80]]), ('Bow Meow', [['Power', 50]])],
                         list(result.items()))
        self.assertEqual(['Snow Bow Meow', 'Solar Bear'], kept)
