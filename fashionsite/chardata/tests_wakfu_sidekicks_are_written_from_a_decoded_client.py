# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Invented sidekicks, from the monster and item records to the tables of the database."""
import collections
import os
import sqlite3
import sys

from django.test import SimpleTestCase

SCRAPER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'itemscraper')
if SCRAPER not in sys.path:
    sys.path.insert(0, SCRAPER)

import build_wakfu_db as builder  # noqa: E402
import get_wakfu_client  # noqa: E402
import wakfu_client  # noqa: E402
from fashionistapulp import wakfu_db  # noqa: E402

CODE = {'sidekick_property': 81, 'sidekick_free_property': 82, 'sidekick_item_action': 39,
        'sidekick_slots': [[0, 134, 'desc.equipment.head'], [7, 103, 'desc.equipment.ring']],
        'spell_kinds': {'ACTIVE': 0, 'PASSIVE': 1}, 'elements': {'WATER': 2, 'LIGHT': 6}}
MONSTERS = [
    wakfu_client.MonsterRecord(5, 9, [], [], 1, [81, 82], 1, 245, [('HP', 50, 10.0)],
                               [(40, -1), (41, -1)], [(3, -1)]),
    wakfu_client.MonsterRecord(6, 9, [], [], 1, [81], 1, 245, [], [], []),
    wakfu_client.MonsterRecord(7, 9, [], [], 1, [12], 1, 50, [], [], []),
]
ITEMS = {'900': {'action_rows': [[39, ['5'], []]]}, '901': {'action_rows': [[12, ['6'], []]]},
         '902': {'action_rows': []}}
SPELLS = [{'id': 40, 'kind': 0, 'casts_per_turn': 2, 'casts_per_target': 1, 'cooldown': 3},
          {'id': 41, 'kind': 1, 'casts_per_turn': 0, 'casts_per_target': 0, 'cooldown': 0}]


def by_language(texts):
    return {language: texts for language in ('fr', 'en', 'es', 'pt')}


TEXTS = {'texts': {
    'sidekick_texts': by_language({'companionBackgroundText.5': 'A story'}),
    'sidekick_item_names': by_language({'900': 'A pact'}),
    'sidekick_item_descriptions': by_language({'900': 'Links it'}),
    'slot_names': by_language({'desc.equipment.head': 'Helmet', 'desc.equipment.ring': 'Ring'}),
}}


class WakfuSidekicksAreWrittenFromADecodedClientTests(SimpleTestCase):
    def rows(self):
        return get_wakfu_client.sidekick_rows(MONSTERS, ITEMS, CODE)

    def fill(self):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        wakfu_db.create_tables(conn)
        counts = collections.Counter()
        builder.write_elements(conn, CODE, counts)
        builder.write_sidekicks(conn, {'sidekicks': self.rows(), 'spells': SPELLS}, CODE,
                                TEXTS, counts)
        return conn, counts

    def test_a_sidekick_is_a_monster_with_the_property_and_the_items_that_give_it(self):
        self.assertEqual([(5, True, [900]), (6, False, [])],
                         [(one['id'], one['free'], one['items']) for one in self.rows()])

    def test_the_levels_characteristics_and_spells_reach_their_tables(self):
        conn, _counts = self.fill()
        self.assertEqual([(5, 1, 245, 1), (6, 1, 245, 0)], conn.execute(
            'SELECT id, level_min, level_max, free FROM sidekicks ORDER BY id').fetchall())
        self.assertEqual([(5, 0, 'HP', 50, 10.0)], conn.execute(
            'SELECT * FROM sidekick_characteristics').fetchall())
        self.assertEqual([(40, 0, 2, 1, 3), (41, 1, 0, 0, 0)], conn.execute(
            'SELECT spell, passive, casts_per_turn, casts_per_target, cooldown'
            ' FROM sidekick_spells ORDER BY position').fetchall())

    def test_german_takes_the_english_texts_and_a_sidekick_without_an_item_is_counted(self):
        conn, counts = self.fill()
        self.assertEqual([('A pact', 'Links it')], conn.execute(
            "SELECT name, description FROM sidekick_item_texts WHERE language = 'de'"
        ).fetchall())
        self.assertEqual([('Helmet',), ('Ring',)], conn.execute(
            "SELECT name FROM sidekick_slot_names WHERE language = 'de' ORDER BY slot"
        ).fetchall())
        self.assertEqual((2, 1), (counts['sidekicks'], counts['sidekicks no item gives']))

    def test_the_elements_are_stored_by_the_id_a_text_writes(self):
        conn, _counts = self.fill()
        self.assertEqual([(2, 'water'), (6, 'light')], conn.execute(
            'SELECT id, name FROM client_elements ORDER BY id').fetchall())
