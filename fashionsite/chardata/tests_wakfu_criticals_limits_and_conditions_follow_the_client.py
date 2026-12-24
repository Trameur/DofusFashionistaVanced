import os
import sqlite3
from unittest import mock

from django.test import SimpleTestCase

from chardata import wakfu_game_text, wakfu_solution, wakfu_solution_page
from fashionistapulp import wakfu_sublimations, wakfu_turn
from fashionistapulp.fashionista_config import get_items_db_path


class TheClientsFiguresTests(SimpleTestCase):

    def setUp(self):
        path = get_items_db_path('wakfu')
        if not os.path.exists(path):
            self.skipTest('no items_wakfu.db')
        self.path = path
        self.conn = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
        self.addCleanup(self.conn.close)
        if not self.conn.execute('SELECT COUNT(*) FROM spells').fetchone()[0]:
            self.skipTest('no spell in the tables')

    def test_a_critical_below_the_top_level_is_the_encyclopedias(self):
        book = wakfu_turn.SpellBook(self.path)
        self.addCleanup(book.close)
        for spell, position, level, critical in (
                (6972, 0, 200, 57), (4811, 0, 200, 114), (8652, 0, 230, 192),
                (2061, 1, 200, 75)):
            owner = self.conn.execute(
                'SELECT class FROM spells WHERE id = ?', (spell,)).fetchone()[0]
            row, = [row for one in book.spells(owner, level) if one.id == spell
                    for row in one.rows if row.position == position]
            with self.subTest(spell=spell):
                self.assertEqual((critical, 'encyclopedia'), (row.critical, row.critical_read))

    def test_the_result_page_names_a_spell_as_the_class_pages_do(self):
        page = object.__new__(wakfu_solution_page._Page)
        page.text = lambda table, _key, _ident: {
            'client_spell_texts': 'Lethal Attack', 'spell_names': 'Rascalry'}[table]
        page.picture = lambda *_args: None
        self.assertEqual('Lethal Attack', page.spell(4583)['name'])

    def test_an_achievement_and_a_place_are_named(self):
        source = wakfu_game_text.TextSource(self.conn, 'en')
        if source.label('content.62.1509') is None:
            self.skipTest('the client texts were decoded before the names were read')
        for criteria, text in (
                ('IsAchievementComplete(1509)', 'Have finished: The Meridian Effect'),
                ('GetInstanceId() == 1207 or not IsDay()', 'be in Amakna Mine / Is night')):
            with self.subTest(criteria=criteria):
                line, = wakfu_game_text.condition_lines(source, criteria)
                self.assertEqual((text, ()), tuple(line))


class ASpellWithoutCostKeepsItsCastLimitTests(SimpleTestCase):

    def test_two_huppermage_spells_are_cast_once_a_turn(self):
        block = wakfu_sublimations.load()
        if block is None:
            self.skipTest('generate_wakfu_special_items.py has not been run')
        for spell in (5576, 7809):
            self.assertEqual((1, 0, 0), block.SPELL_CASTS[spell])


class ACorrectedRuleForgetsTheRememberedSetsTests(SimpleTestCase):

    def test_the_memory_name_follows_the_block_of_states(self):
        names = set()
        for stamp in ('one', 'two'):
            with mock.patch.object(wakfu_solution, '_rules_stamp', return_value=stamp):
                names.add(wakfu_solution.WakfuMemory.name('key'))
        self.assertEqual(2, len(names))
