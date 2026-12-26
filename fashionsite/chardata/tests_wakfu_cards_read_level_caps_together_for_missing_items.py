import sqlite3
from collections import OrderedDict
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text


class CardLevelTests(TestCase):

    def setUp(self):
        self.conn = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.conn.close)
        self.conn.execute('CREATE TABLE item_level_caps (item INTEGER, cap INTEGER)')
        self.conn.executemany('INSERT INTO item_level_caps VALUES (?, ?)',
                              [(1, 21), (1, 40), (2, 20), (3, 10), (4, None)])
        self.conn.execute('CREATE TABLE effects (container, container_type, %s)'
                          % game_text.EFFECT_COLUMNS)
        self.items = {key: SimpleNamespace(level=level)
                      for key, level in enumerate((5, 28, 8, None, 45), 1)}
        for patch in (mock.patch.object(data, 'connect', return_value=self.conn),
                      mock.patch.object(data, 'index', return_value=SimpleNamespace(by_id=self.items)),
                      mock.patch.object(data, '_stamp', return_value='cards'),
                      mock.patch.object(data, '_effect_lines', OrderedDict()),
                      mock.patch.object(data.wakfu_db, 'OFFICIAL_LEVEL_CAPS', {3: 70}),
                      mock.patch.object(game_text, 'item_lines',
                                        side_effect=lambda source, item, level, effects: [level])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_only_missing_cards_share_one_cap_query_and_warm_cards_read_nothing(self):
        data._effect_lines['cards', 'worn', 1, 'fr'] = (40,)
        seen = []
        self.conn.set_trace_callback(seen.append)
        cold = data.card_lines(list(self.items), 'fr')
        self.assertEqual(1, sum('item_level_caps' in sql for sql in seen))
        self.assertEqual(1, sum('FROM effects' in sql for sql in seen))
        self.assertEqual(2, len(seen))
        caps = next(sql for sql in seen if 'item_level_caps' in sql)
        self.assertIn('IN (2,3,4,5)', caps)
        self.assertEqual(cold, data.card_lines(list(self.items), 'fr'))
        data.connect.assert_called_once()

    def test_the_lines_use_the_same_level_as_each_detail_page(self):
        expected = {key: (data.display_level(self.conn, key, item.level),)
                    for key, item in self.items.items()}
        self.assertEqual({1: (40,), 2: (28,), 3: (70,), 4: (0,), 5: (45,)}, expected)
        self.assertEqual(expected, data.card_lines(list(self.items), 'fr'))
