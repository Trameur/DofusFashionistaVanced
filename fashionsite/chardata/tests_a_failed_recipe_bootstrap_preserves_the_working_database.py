# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from pathlib import Path
import sqlite3
import tempfile
from unittest import mock

from django.test import TestCase

from chardata.tests_a_recipe_refresh_uses_the_new_equipment_dump import recipes


class RecipeBootstrapTests(TestCase):

    def test_a_broken_dump_leaves_the_old_database_intact(self):
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / 'items.db'
            database.write_bytes(b'previous database')
            dump = Path(work) / 'new.dump'
            dump.write_text('CREATE TABLE items (id INTEGER); broken;', encoding='utf-8')
            with mock.patch.object(recipes, 'get_items_dump_path', return_value=str(dump)), \
                    self.assertRaises(sqlite3.Error):
                recipes._load_db_from_dump(str(database), 'beta')
            self.assertEqual(b'previous database', database.read_bytes())
            self.assertEqual({dump, database}, set(Path(work).iterdir()))
