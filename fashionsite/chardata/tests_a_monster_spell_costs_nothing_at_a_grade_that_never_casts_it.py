# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster spell shows a dash for AP and range at each grade that cannot cast it."""
import os
import re
import sqlite3

from django.template import Context, Template
from django.test import SimpleTestCase

from chardata.encyclopedia_view import _monster_spells
from chardata.monster_damage import ABSENT

PAGE = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', 'encyclopedia_monster.html')


def _cells(spell):
    with open(PAGE, encoding='utf-8') as handle:
        text = handle.read()
    start = text.index('{% if spell.ap_cost %}')
    block = text[start:text.index('{% if spell.hits %}', start)]
    page = Template(block).render(Context({'spell': spell, 'mt': {'ap_label': 'AP', 'range_label': 'Range'}}))
    return ' '.join(re.sub(r'<[^>]+>', '', page).split())


class NeverCastTests(SimpleTestCase):

    def _spell(self, mapping):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE monster_spells (monster_ankama_id, position, spell_ankama_id, grade_mapping);
            CREATE TABLE monster_spell_names (spell_ankama_id, language, name, description);
            CREATE TABLE monster_spell_levels (spell_ankama_id, grade, ap_cost, range_min, range_max);
            INSERT INTO monster_spell_names VALUES (10, 'en', 'Bite', 'Bites');
            INSERT INTO monster_spell_levels VALUES (10, 1, 3, 1, 5), (10, 2, 4, 1, 6);
        """)
        conn.execute('INSERT INTO monster_spells VALUES (1, 0, 10, ?)', (mapping,))
        return _monster_spells(conn.cursor(), 1, 'en', [1, 2, 3])[0]

    def test_a_grade_that_cannot_cast_the_spell_shows_a_dash(self):
        spell = self._spell('0,1,2')
        self.assertEqual('%s|3|4' % ABSENT, spell['ap_costs'])
        self.assertEqual('%s|1-5|1-6' % ABSENT, spell['ranges'])
        self.assertEqual('%s AP Range %s' % (ABSENT, ABSENT), _cells(spell))

    def test_a_grade_past_the_end_of_the_mapping_cannot_cast_it(self):
        self.assertEqual('3|4|%s' % ABSENT, self._spell('1,2')['ap_costs'])

    def test_every_grade_that_casts_it_shows_its_own_cost(self):
        spell = self._spell('1,1,2')
        self.assertEqual(('3|3|4', '1-5|1-5|1-6'), (spell['ap_costs'], spell['ranges']))
        self.assertEqual('3 AP Range 1-5', _cells(spell))

    def test_a_spell_without_a_mapping_keeps_its_cost(self):
        spell = self._spell('')
        self.assertEqual(('', ''), (spell['ap_costs'], spell['ranges']))
        self.assertEqual('3 AP Range 1-5', _cells(spell))
