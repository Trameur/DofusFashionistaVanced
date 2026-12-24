# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What the texts of states and sublimations need from the renderer, on invented effects."""
import json
import sqlite3

from django.test import SimpleTestCase

from chardata import wakfu_game_text as game_text
from fashionistapulp import wakfu_db


class WakfuStateTextsReadNestedPartsLevelBoundsAndMarkupTests(SimpleTestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        wakfu_db.create_tables(self.conn)
        self.source = game_text.TextSource(self.conn, 'en')

    def effect(self, ident, action, params, text=None, bounds=(None, None),
               chance=(100.0, 0.0)):
        self.conn.execute(
            'INSERT INTO effects (id, action, params, display, record_order, min_level,'
            ' max_level, chance, chance_per_level) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?)',
            (ident, action, json.dumps(params), ident) + bounds + chance)
        if text:
            self.conn.execute("INSERT INTO effect_texts (effect, language, text)"
                              " VALUES (?, 'en', ?)", (ident, text))

    def action(self, ident, text):
        self.conn.execute("INSERT INTO action_texts (action, language, text)"
                          " VALUES (?, 'en', ?)", (ident, text))

    def group(self, ident, *members):
        self.conn.executemany(
            'INSERT INTO effect_groups (group_id, position, effect) VALUES (?, ?, ?)',
            [(ident, place, one) for place, one in enumerate(members)])

    def shown(self, ident, level=1):
        return game_text.render_effect(self.source, game_text._effect(self.conn, ident), level)

    def test_a_part_of_a_part_is_read_through_its_path(self):
        self.action(20, '[#1] HP')
        self.effect(3, 20, [7, 0])
        self.effect(2, 330, [0, 0], 'inner')
        self.group(2, 3)
        self.effect(1, 330, [0, 0], 'Gains [$1$1ef], then [$1$1#1] more')
        self.group(1, 2)
        self.assertEqual('Gains 7 HP, then 7 more', self.shown(1))

    def test_a_path_whose_first_part_holds_no_part_starts_at_the_effect_itself(self):
        self.action(20, '[#1] HP')
        self.effect(2, 20, [7, 0])
        self.effect(3, 20, [9, 0])
        self.effect(1, 330, [0, 0], '[$1$2#1] and [$1#1]')
        self.group(1, 2, 3)
        self.assertEqual('9 and 7', self.shown(1))

    def test_an_effect_shows_only_between_its_levels(self):
        self.action(20, '[#1] HP')
        self.effect(1, 20, [0, 5], bounds=(2, 4))
        self.assertEqual([None, '10 HP', '20 HP', None],
                         [self.shown(1, level) for level in (1, 2, 4, 5)])

    def test_a_text_that_names_its_chance_shows_it_rounded_at_the_level(self):
        self.effect(1, 330, [0, 0], '[pr]% chance to win', chance=(0.0, 0.2))
        self.assertEqual(['0% chance to win', '1% chance to win', '20% chance to win'],
                         [self.shown(1, level) for level in (2, 3, 100)])

    def test_a_text_can_name_the_chance_of_one_of_its_parts(self):
        self.effect(2, 330, [0, 0], 'inner', chance=(35.0, 0.0))
        self.effect(1, 330, [0, 0], '[$1pr]% chance to win')
        self.group(1, 2)
        self.assertEqual('35% chance to win', self.shown(1))

    def test_a_chance_below_100_that_the_text_leaves_out_ends_the_line(self):
        self.action(20, '[#1] HP')
        self.effect(1, 20, [7, 0], chance=(35.0, 0.0))
        self.effect(2, 20, [7, 0])
        self.assertEqual(['7 HP (35%)', '7 HP'], [self.shown(1), self.shown(2)])

    def test_a_property_the_tables_do_not_name_shows_its_own_text_or_nothing(self):
        self.action(446, '[#1]')
        self.effect(1, 446, [12, 0])
        self.effect(2, 446, [12, 0], 'Cannot be moved')
        self.assertIsNone(self.shown(1))
        self.assertEqual('Cannot be moved', self.shown(2))

    def test_a_calculation_keeps_the_decimals_its_text_asks_for(self):
        self.assertEqual('2.6 AP', game_text._arithmetic('|1d5.1/2| AP'))
        self.assertEqual('3 AP', game_text._arithmetic('|5.1/2| AP'))

    def test_an_element_is_one_private_character_only_when_the_source_keeps_it(self):
        self.effect(1, 20, [5, 0], 'Damage [el2]: [#1]')
        effects = [game_text._effect(self.conn, 1)]
        kept = game_text.TextSource(self.conn, 'en', keep_elements=True)
        self.assertEqual(['Damage %s: 5' % chr(game_text.ELEMENT_MARK + 2)],
                         [line.text for line in game_text.effect_lines(kept, effects, 1)])
        (dropped,) = game_text.effect_lines(self.source, effects, 1)
        self.assertNotIn(chr(game_text.ELEMENT_MARK + 2), dropped.text)

    def test_markup_and_entities_leave_only_their_text(self):
        self.effect(1, 330, [0, 0], '<b>Heavy</b> &amp; <text color="fff">slow</text>')
        lines = game_text.effect_lines(
            self.source, [game_text._effect(self.conn, 1)], 1)
        self.assertEqual(['Heavy & slow'], [line.text for line in lines])

    def test_the_names_of_the_states_a_line_writes_are_recorded(self):
        self.action(304, '[#1]')
        self.conn.execute("INSERT INTO state_texts (state, language, name)"
                          " VALUES (50, 'en', 'Rooted')")
        self.effect(1, 304, [50, 0, 1, 0])
        self.assertTrue(self.shown(1).startswith('Rooted'))
        self.assertEqual({50}, self.source.named_states)
