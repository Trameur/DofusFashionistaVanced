# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest import mock

from django.test import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import store_item_obtainment as recipes  # noqa: E402


class RecipeRefreshTests(TestCase):
    def test_an_existing_database_cannot_put_yesterdays_items_back_in_the_dump(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                self.refresh(version)

    def refresh(self, version):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            database = work / 'items.db'
            dump = work / 'item_db_dumped.dump'
            schema = 'CREATE TABLE items (id INTEGER PRIMARY KEY, ankama_id INTEGER, ankama_type TEXT, dofustouch INTEGER);'
            with closing(sqlite3.connect(database)) as old:
                old.executescript(schema + "INSERT INTO items VALUES (1, 1, 'equipment', NULL);")
            dump.write_text(schema + "INSERT INTO items VALUES (2, 2, 'equipment', NULL);", encoding='utf-8')
            item = {'ankama_id': 2, 'recipe': [{'item_ankama_id': 3, 'quantity': 4}]}
            (work / 'all_equipment_en.json').write_text(json.dumps([item]), encoding='utf-8')
            with mock.patch.object(recipes, 'get_items_db_path', return_value=str(database)), \
                    mock.patch.object(recipes, 'get_items_dump_path', return_value=str(dump)):
                recipes.main(version, base_dir=directory)
            with closing(sqlite3.connect(':memory:')) as restored:
                restored.executescript(dump.read_text(encoding='utf-8'))
                self.assertEqual([(2,)], list(restored.execute('SELECT id FROM items')))
                self.assertEqual([(2, 3, 4)], list(restored.execute(
                    'SELECT item, ingredient_ankama_id, quantity FROM item_recipes')))
