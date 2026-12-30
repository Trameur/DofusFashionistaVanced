# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turn of a monster names its spells that keep hitting over several turns, and only those."""

import sqlite3
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import attackers, duels
from chardata.targets import Target
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import STATS, row, spell, target, turn
from fashionistapulp.fashionista_config import get_items_db_path

SAID = 'Damage over several turns is counted for one turn only: '


class ARepeatedHitTests(SimpleTestCase):

    def notes(self, *spells):
        monster = Target(version='dofus3', kind='monster', ref=('m', 1, 1), level=1, hp=10,
                         percent=(0,) * 5, flat=(0,) * 5, label='Beast')
        with mock.patch.object(attackers, 'monster_turn', return_value=turn(*spells)), \
                translation.override('en'):
            return duels.monster_turn_on(target(), monster, 'dofus3')['notes']

    def test_only_a_hit_that_repeats_at_a_turn_of_its_own_counts(self):
        for triggers, duration, expected in (('TB', 3, True), ('TE', -1, True), ('TB|TE', 2, True),
                                             ('TB', 1, False), ('TB', 0, False), ('TB', None, False),
                                             ('I', 3, False), ('', 3, False), ('TB|H', 3, False)):
            with self.subTest(triggers=triggers, duration=duration):
                self.assertEqual(expected, attackers.repeats_each_turn(triggers, duration))

    def test_the_note_names_the_spell(self):
        poison = row(20, when=attackers.TURN_BEGIN)._replace(repeats=True)
        self.assertIn(SAID + 'Venom.', self.notes(spell([poison], name='Venom'), spell([row(5)], limit=1)))

    def test_a_poison_of_one_turn_or_out_of_the_zone_says_nothing(self):
        once = row(20, when=attackers.TURN_BEGIN)
        elsewhere = row(1, when=attackers.TURN_BEGIN, zone='O3')._replace(repeats=True)
        for rows in ([once], [row(90), once, elsewhere]):
            with self.subTest(rows=len(rows)):
                self.assertFalse([note for note in self.notes(spell(rows)) if note.startswith(SAID)])

    def test_the_game_files_mark_their_poisons(self):
        with sqlite3.connect(get_items_db_path('dofus3')) as items:
            cursor = items.cursor()
            pairs = cursor.execute(
                "SELECT DISTINCT s.monster_ankama_id, s.spell_ankama_id FROM monster_spells s "
                "JOIN monster_spell_damage d ON d.spell_ankama_id = s.spell_ankama_id "
                "WHERE d.triggers = 'TB' AND d.duration > 1 AND d.grade = 1 "
                "AND s.grade_mapping LIKE '1,%' LIMIT 5").fetchall()
            self.assertTrue(pairs)
            for monster, poison in pairs:
                with self.subTest(monster=monster, spell=poison):
                    spells, _held = attackers.read_spells(cursor, 'dofus3', monster, 1, STATS, 'en')
                    self.assertTrue(any(hit.repeats for found in spells if found.id == poison
                                        for hit in found.rows))
