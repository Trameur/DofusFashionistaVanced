# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A dump written in text mode on Windows reads a stored CR LF back as two line breaks."""
import os
import sqlite3
import sys

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data

SCRAPER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'itemscraper')
if SCRAPER not in sys.path:
    sys.path.insert(0, SCRAPER)

import build_wakfu_db  # noqa: E402


class TheWakfuDatabaseStoresOneKindOfLineBreakTests(SimpleTestCase):
    def test_a_text_keeps_its_lines_and_numbers_are_left_alone(self):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.execute('CREATE TABLE one (id INTEGER, words TEXT)')
        conn.executemany('INSERT INTO one VALUES (?, ?)',
                         [(1, 'a\r\nb\r\n\r\nc'), (2, 'a\nb'), (3, None)])
        build_wakfu_db.store_plain_line_breaks(conn)
        self.assertEqual([(1, 'a\nb\n\nc'), (2, 'a\nb'), (3, None)],
                         conn.execute('SELECT * FROM one ORDER BY id').fetchall())

    def test_the_built_database_holds_no_carriage_return(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        conn = data.connect()
        self.addCleanup(conn.close)
        for table, column in (('effects', 'criterion'), ('item_descriptions', 'description'),
                              ('item_criteria', 'criteria'), ('effect_texts', 'text'),
                              ('state_texts', 'description')):
            held = conn.execute('SELECT COUNT(*) FROM %s WHERE INSTR(%s, CHAR(13))'
                                % (table, column)).fetchone()[0]
            self.assertEqual(0, held, table)
