# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro piece that takes Range or Pods away shows the malus, on the live version and on its beta."""
import sqlite3
from contextlib import closing

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module
from fashionistapulp.fashionista_config import get_items_db_path

# {ankama id: (stat key, value)}, effects 0x74 and 0x9f of itemstats
MALUSES = {836: ('range', -1), 1085: ('range', -1), 2063: ('range', -1), 2374: ('range', -1),
           2603: ('range', -2), 6438: ('range', -1), 6913: ('range', -2),
           2367: ('pod', -1), 2368: ('pod', -1)}


class RetroRangeAndPodsMalusTests(SimpleTestCase):

    def test_the_scraper_reads_both_effects_as_losses(self):
        effects = itemscraper_module('get_equipments_retro').EFFECT_MAP
        self.assertEqual(('Range', -1), effects[116])
        self.assertEqual(('Pods', -1), effects[159])

    def test_each_piece_carries_its_malus_in_both_databases(self):
        for version in ('retro', 'retrobeta'):
            with closing(sqlite3.connect(get_items_db_path(version))) as conn:
                for ankama_id, (key, value) in MALUSES.items():
                    rows = conn.execute(
                        'SELECT x.value FROM stats_of_item x JOIN items i ON i.id = x.item '
                        'JOIN stats s ON s.id = x.stat WHERE i.ankama_id = ? AND s.key = ?',
                        (ankama_id, key)).fetchall()
                    with self.subTest(version=version, item=ankama_id):
                        self.assertEqual([(value,)], rows)
