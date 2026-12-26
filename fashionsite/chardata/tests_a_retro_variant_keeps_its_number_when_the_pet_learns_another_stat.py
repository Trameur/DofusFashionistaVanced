from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest import mock

from django.test import TestCase

from chardata.tests_a_partial_item_rebuild_keeps_the_tables_it_does_not_write import keep_db_tables


SCHEMA = """
CREATE TABLE sets(id INTEGER PRIMARY KEY);
CREATE TABLE item_types(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE items(id INTEGER PRIMARY KEY, name TEXT, level INTEGER, type INTEGER,
                   item_set INTEGER, ankama_id INTEGER, ankama_type TEXT, removed INTEGER, dofustouch INTEGER);
CREATE TABLE item_names(item INTEGER, language TEXT, name TEXT);
CREATE TABLE stats(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE stats_of_item(item INTEGER, stat INTEGER, value INTEGER);
INSERT INTO item_types VALUES (2, 'Pet');
INSERT INTO items VALUES (42, 'Moon Cub', 1, 2, NULL, 42, 'equipment', 0, 0);
INSERT INTO stats VALUES (1, 'Vitality'), (2, 'Agility'), (3, 'Strength');
"""


class RetroPetNumbersTests(TestCase):
    def test_the_previous_dump_is_still_available_when_the_pet_numbers_are_saved(self):
        from chardata.tests_an_import_from_the_client_asks_no_other_source import AnImportFromTheClientTests
        import update_data_retro as pipeline

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(pipeline, 'export_lang_root', return_value='root'):
            self.root = Path(folder)
            steps = list(AnImportFromTheClientTests.steps(self, pipeline, None, '--skip-images'))
        self.assertLess(steps.index('items/keep-save'), steps.index('items/dump'))
        self.assertLess(steps.index('items/keep-retired'), steps.index('pets/store'))

    def test_a_retired_bonus_stays_hidden_and_gets_its_number_back(self):
        keep = keep_db_tables()
        import store_item_obtainment as files
        import store_retro_pet_bonuses as store

        for version, release in (('retro', 'main'), ('retrobeta', 'beta')):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as folder:
                database = str(Path(folder, 'items.db'))
                snapshot = str(Path(folder, 'before.db'))
                dump = Path(folder, 'old.dump')
                bonuses = Path(folder, 'bonuses.json')
                dump.write_text(SCHEMA + """
                    INSERT INTO items VALUES (10000000, 'First', 1, 2, NULL, 42, 'equipment', 0, 0),
                                             (10000001, 'Second', 1, 2, NULL, 42, 'equipment', 0, 0);
                    INSERT INTO stats_of_item VALUES (10000000, 1, 8), (10000001, 2, 9);
                """, encoding='utf-8')
                if release == 'beta':
                    with closing(sqlite3.connect(database)) as conn:
                        conn.executescript(SCHEMA + 'CREATE TABLE local_only(id INTEGER);')
                with mock.patch.object(keep, 'get_items_db_path', return_value=database), \
                        mock.patch.object(files, 'get_items_dump_path', return_value=str(dump)), \
                        mock.patch.object(files, 'get_items_db_path', return_value=database), \
                        mock.patch.multiple(store, BONUSES_PATH=bonuses, GAME_VERSION=version,
                                            get_items_db_path=files.get_items_db_path):
                    keep.main(['--game-version', version, '--save', snapshot])
                    if release == 'beta':
                        with closing(sqlite3.connect(snapshot)) as conn:
                            self.assertIn('local_only', keep.tables(conn))
                    else:
                        with closing(sqlite3.connect(database)) as conn:
                            conn.executescript(SCHEMA)
                    keep.keep_retired_items(snapshot, database)
                    for entries, expected in (
                            ([['Agility', 12], ['Strength', 6]], [(1, 8, 1), (2, 12, 0), (3, 6, 0)]),
                            ([['Strength', 7]], [(1, 8, 1), (2, 12, 1), (3, 7, 0)]),
                            ([['Strength', 7], ['Vitality', 4]], [(1, 4, 0), (2, 12, 1), (3, 7, 0)])):
                        bonuses.write_text(json.dumps({'Moon Cub': entries}), encoding='utf-8')
                        store.main(release)
                        with closing(sqlite3.connect(database)) as conn:
                            rows = list(conn.execute('SELECT id, stat, value, removed FROM items '
                                                     'JOIN stats_of_item ON item = id ORDER BY id'))
                        self.assertEqual([(10000000 + i, *row) for i, row in enumerate(expected)], rows)
