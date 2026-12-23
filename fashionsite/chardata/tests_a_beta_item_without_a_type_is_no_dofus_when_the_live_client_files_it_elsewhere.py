# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""dodugo files the untyped items of a client with its equipment: a consumable or a quest item among them is no Dofus."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing, redirect_stdout
from io import StringIO

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module
from fashionistapulp.fashionista_config import get_items_db_path

# Harvloot Chest, Rallying Horn, Unlimited Rallying Horn, Proof of Victory
MISFILED = (27094, 27228, 27229, 29485)
# Hide Effect Test: untyped on the live client too, which files it with the equipment
UNTYPED_EQUIPMENT = 34569


class UntypedItemTests(SimpleTestCase):

    def setUp(self):
        self.module = itemscraper_module('untyped_items')

    def test_only_an_untyped_item_the_live_client_files_elsewhere_is_left_out(self):
        chest = {'ankama_id': 1, 'type': {'name': ''}}
        no_type = {'ankama_id': 2}
        typed = {'ankama_id': 3, 'type': {'name': 'Hat'}}
        unknown = {'ankama_id': 4, 'type': {'name': ''}}
        kept, misfiled = self.module.split_misfiled([chest, no_type, typed, unknown], {1, 2, 3})
        self.assertEqual([typed, unknown], kept)
        self.assertEqual([chest, no_type], misfiled)

    def test_the_ids_come_from_every_page_but_the_equipment(self):
        with tempfile.TemporaryDirectory() as folder:
            for number, page in enumerate(('consumables', 'quest_items', 'resources', 'cosmetics',
                                           'equipment')):
                with open(os.path.join(folder, 'all_%s_en.json' % page), 'w',
                          encoding='utf-8') as handle:
                    json.dump({'items': [{'ankama_id': number}]}, handle)
            self.assertEqual({0, 1, 2, 3}, self.module.live_non_equipment_ids(folder))

    def test_a_page_that_is_not_there_is_named_and_the_others_still_count(self):
        said = StringIO()
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, 'all_resources_en.json'), 'w', encoding='utf-8') as handle:
                json.dump({'items': [{'ankama_id': 7}]}, handle)
            with redirect_stdout(said):
                self.assertEqual({7}, self.module.live_non_equipment_ids(folder))
        for page in ('consumables', 'quest_items', 'cosmetics'):
            self.assertIn('WARNING: all_%s_en.json is missing' % page, said.getvalue())
        self.assertNotIn('resources', said.getvalue())

    def test_the_beta_database_holds_none_of_them(self):
        with closing(sqlite3.connect(get_items_db_path('beta'))) as conn:
            ids = {row[0] for row in conn.execute('SELECT ankama_id FROM items')}
        self.assertFalse(ids.intersection(MISFILED))
        self.assertIn(UNTYPED_EQUIPMENT, ids)
