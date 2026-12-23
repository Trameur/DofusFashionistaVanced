# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The fed pets of Retro carry the caps of Ankama's item file, under the numbers saved builds hold."""
import contextlib
import io
import itertools
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from chardata.guides_content import GUIDES, get_guide
from chardata.tests import itemscraper_module
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.item_ids import reserved_item_ids
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import (
    GELANO_DEPLOYED_IDS, GELANO_IDS, PET_VARIANT_ID_BASE, get_current_game_version, get_structure, set_current_game_version)

BONUSES = Path(__file__).resolve().parents[2] / 'itemscraper' / 'retro_pet_bonuses.json'
VERSIONS = ('retro', 'retrobeta')
RELEASES = {'retro': 'main', 'retrobeta': 'beta'}
WABBIT_WISDOM = 10000073
# (id, pet, stat key, cap) of variants builds were saved with before the client was read
SAVED = ((10000000, 'Air Bwak', 'vit', 80), (10000001, 'Air Bwak', 'agi', 80), (10000072, 'Volatile Croum', 'agi', 80),
         (WABBIT_WISDOM, 'Wabbit', 'wis', 26), (10000074, 'Wabbit', 'str', 80), (10000086, 'Yellow Piwin', 'agi', 80))


def _variants(version):
    base = PET_VARIANT_ID_BASE[version]
    items = get_structure(version).get_available_items_list()
    return sorted((item for item in items if base <= item.id < min(GELANO_IDS.values())),
                  key=lambda item: item.id)


class ARetroPetReachesTheCapTheClientGivesTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())

    def test_the_variants_are_numbered_in_the_order_of_the_file(self):
        with BONUSES.open(encoding='utf-8') as handle:
            listed = [(name, stat, cap) for name, caps in json.load(handle).items() for stat, cap in caps]
        for version in VERSIONS:
            with self.subTest(version=version):
                structure = get_structure(version)
                numbered = [(item.id, item.name.rsplit(' (', 1)[0], structure.get_stat_by_id(item.stats[0][0]).name,
                             item.stats[0][1]) for item in _variants(version)]
                known = {name for _id, name, _stat, _cap in numbered}
                numbers = [row[0] for row in numbered]
                free = (number for number in itertools.count(PET_VARIANT_ID_BASE[version])
                        if number not in reserved_item_ids(version))
                self.assertEqual(list(itertools.islice(free, len(numbers))), numbers)
                order = list(dict.fromkeys(row[1:] for row in numbered))
                self.assertEqual([row for row in dict.fromkeys(listed) if row[0] in known], order)

    def test_the_numbers_saved_builds_hold_name_the_same_pet_and_stat(self):
        for version in VERSIONS:
            structure = get_structure(version)
            for number, pet, key, cap in SAVED:
                with self.subTest(version=version, number=number):
                    item = structure.get_item_by_id(number)
                    self.assertEqual(pet, item.name.rsplit(' (', 1)[0])
                    self.assertEqual([(structure.get_stat_by_key(key).id, cap)], list(item.stats))

    def test_a_saved_build_keeps_its_wabbit_and_counts_26_wisdom(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                set_current_game_version(version)
                input_ = {'options': {}, 'origin': 'generated', 'char_level': 200, 'base_stats_by_attr': {},
                          'locked_equips': {}}
                result = model_result_from_minimal(ModelResultMinimal({'pet': WABBIT_WISDOM}, input_, {}))
                self.assertEqual([WABBIT_WISDOM], [item.id for item in result.item_list if item.item_added])
                self.assertEqual(26, result.get_stats_gear()['wis'])

    def test_a_pet_the_fan_sites_left_empty_has_its_bonus(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                structure = get_structure(version)
                atooin = {(structure.get_stat_by_id(item.stats[0][0]).key, item.stats[0][1])
                          for item in _variants(version) if item.name.startswith('Atooin (')}
                self.assertEqual({('heals', 10), ('dam', 10)}, atooin)


def _rows(connection, query):
    return sorted(connection.execute(query).fetchall(), key=repr)


class NoPieceTakesTheIdOfAnotherTests(SimpleTestCase):

    def test_no_stored_item_has_a_retired_id_on_any_version(self):
        for version in GELANO_DEPLOYED_IDS:
            with self.subTest(version=version), contextlib.closing(
                    sqlite3.connect(get_items_db_path(version))) as connection:
                stored = {number for (number,) in connection.execute('SELECT id FROM items')}
                retired = {number for (number,) in connection.execute('SELECT old_id FROM legacy_item_ids')}
                self.assertEqual(set(), stored & (retired | reserved_item_ids(version)))

    def test_a_build_with_the_old_gelano_still_wears_it(self):
        for version, retired in GELANO_DEPLOYED_IDS.items():
            for number, name in retired.items():
                with self.subTest(version=version, number=number):
                    self.assertEqual(name, get_structure(version).get_item_by_id(number).name)

    def test_the_updates_refuse_to_save_an_item_under_a_retired_id(self):
        store = itemscraper_module('store_item_obtainment')
        with tempfile.TemporaryDirectory() as folder:
            database, dump = Path(folder, 'items.db'), Path(folder, 'items.dump')
            for version, retired in GELANO_DEPLOYED_IDS.items():
                with self.subTest(version=version), mock.patch.object(
                        store, '_get_items_dump_path', return_value=str(dump)):
                    with contextlib.closing(sqlite3.connect(database)) as connection:
                        connection.execute('DROP TABLE IF EXISTS items')
                        connection.execute('CREATE TABLE items (id INTEGER PRIMARY KEY)')
                        connection.execute('INSERT INTO items VALUES (?)', (min(retired),))
                        connection.commit()
                    with self.assertRaisesRegex(RuntimeError, str(min(retired))):
                        store._save_db_to_dump(str(database), version)
                    self.assertFalse(dump.exists())


class TheStoreStepGivesAVariantAllItsPetHasTests(SimpleTestCase):

    def test_running_it_alone_gives_back_the_stored_rows(self):
        store = itemscraper_module('store_retro_pet_bonuses')
        tables = ('items', 'stats_of_item', 'item_names') + store.SHARED_TABLES
        for version, release in RELEASES.items():
            with self.subTest(version=version), tempfile.TemporaryDirectory() as folder:
                copy = str(Path(folder, 'items.db'))
                shutil.copy(get_items_db_path(version), copy)
                with contextlib.closing(sqlite3.connect(copy)) as connection:
                    before = {table: _rows(connection, 'SELECT * FROM %s' % table) for table in tables}
                    for table in store.SHARED_TABLES:
                        connection.execute('DELETE FROM %s WHERE item >= ?' % table, (store.VARIANT_ID_BASE,))
                    connection.commit()
                with mock.patch.multiple(store, get_items_db_path=lambda _version: copy,
                                         _open_items_db=lambda _version: sqlite3.connect(copy),
                                         _save_db_to_dump=mock.Mock()), contextlib.redirect_stdout(io.StringIO()):
                    store.main(release)
                with contextlib.closing(sqlite3.connect(copy)) as connection:
                    for table in tables:
                        self.assertEqual(before[table], _rows(connection, 'SELECT * FROM %s' % table), table)

    def test_every_variant_has_the_text_of_its_pet_and_some_its_drops(self):
        for version in VERSIONS:
            with self.subTest(version=version), contextlib.closing(
                    sqlite3.connect(get_items_db_path(version))) as connection:
                described = {number for (number,) in connection.execute('SELECT item FROM item_descriptions')}
                dropped = {number for (number,) in connection.execute('SELECT item FROM item_drops')}
                numbers = {item.id for item in _variants(version)}
                self.assertEqual(set(), numbers - described)
                atooin = {item.id for item in _variants(version) if item.name.startswith('Atooin (')}
                self.assertEqual(atooin, atooin & dropped)


class TheRetroPetGuideCountsTheVariantsTests(SimpleTestCase):

    def test_the_number_is_the_catalogues(self):
        self.assertIn('pets-mounts-and-shields', GUIDES)
        for version in VERSIONS:
            count = str(len(_variants(version)))
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                with self.subTest(version=version, language=language):
                    body = get_guide('pets-mounts-and-shields', language, version)['body']
                    self.assertIn(' %s' % count, body)
                    self.assertNotIn('[[', body)
