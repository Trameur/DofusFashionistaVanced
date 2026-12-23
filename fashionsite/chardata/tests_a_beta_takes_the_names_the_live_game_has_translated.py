# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A name a beta still ships in French in every language takes the live translation of the same id, and no other name moves."""
import os
import sqlite3
from contextlib import closing

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module
from fashionistapulp.fashionista_config import get_items_db_path

SCHEMA = ('CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT, ankama_id INTEGER);'
          'CREATE TABLE sets (id INTEGER PRIMARY KEY, name TEXT, ankama_id INTEGER);'
          'CREATE TABLE item_names (item INTEGER, language TEXT, name TEXT);'
          'CREATE TABLE set_names (item_set INTEGER, language TEXT, name TEXT);'
          'CREATE TABLE item_recipe_ingredient_names '
          '(ingredient_ankama_id INTEGER, ingredient_subtype TEXT, language TEXT, name TEXT);')
LANGUAGES = ('en', 'es', 'pt', 'de')


def _database(items):
    """An open database of {ankama id: {language: name}}, on row ids of its own."""
    conn = sqlite3.connect(':memory:')
    conn.executescript(SCHEMA)
    for row, (ankama_id, names) in enumerate(items, len(items)):
        conn.execute('INSERT INTO items VALUES (?, ?, ?)', (row, names['en'], ankama_id))
        conn.executemany('INSERT INTO item_names VALUES (?, ?, ?)',
                         [(row, language, name) for language, name in names.items() if language != 'en'])
        conn.executemany('INSERT INTO item_recipe_ingredient_names VALUES (?, ?, ?, ?)',
                         [(ankama_id, 'resources', language, name) for language, name in names.items()])
    return conn


class ABetaTakesTheTranslatedNamesTests(SimpleTestCase):

    def setUp(self):
        self.module = itemscraper_module('store_live_names')

    def names(self, conn, ankama_id):
        row, english = conn.execute('SELECT id, name FROM items WHERE ankama_id = ?', (ankama_id,)).fetchone()
        return dict(conn.execute('SELECT language, name FROM item_names WHERE item = ?', (row,)), en=english)

    def test_only_a_french_name_the_live_game_translates_is_replaced(self):
        cape = {'fr': 'Cape noire', 'en': 'Black Cape', 'es': 'Capa negra', 'pt': 'Capa preta', 'de': 'Umhang'}
        french = dict.fromkeys(cape, 'Cape noire')
        renamed = dict.fromkeys(cape, 'Cape grise')
        own = dict(cape, en='Dark Cape')
        with closing(_database([(1, french), (2, renamed), (3, own), (4, french)])) as beta, \
                closing(_database([(9, cape), (1, cape), (2, cape), (3, cape)])) as live:
            written = self.module.store_live_names(beta, live)
            self.assertEqual({'items': 4, 'sets': 0, 'ingredients': 4}, written)
            self.assertEqual(cape, self.names(beta, 1))
            self.assertEqual(renamed, self.names(beta, 2))
            self.assertEqual(own, self.names(beta, 3))
            self.assertEqual(french, self.names(beta, 4))
            self.assertEqual({'items': 0, 'sets': 0, 'ingredients': 0}, self.module.store_live_names(beta, live))

    def test_a_pet_with_bonus_variants_takes_its_name_too(self):
        pet = {'fr': 'Miaou', 'en': 'Bow Meow', 'es': 'Miaumiau', 'pt': 'Miau', 'de': 'Miez'}
        with closing(_database([(1, dict.fromkeys(pet, 'Miaou'))])) as beta, closing(_database([(1, pet)])) as live:
            for conn in (beta, live):
                conn.execute('INSERT INTO items VALUES (?, ?, 1)',
                             (self.module.VARIANT_ID_BASE, 'Bow Meow (+80 Vitality)'))
            self.assertEqual(4, self.module.store_live_names(beta, live)['items'])
            self.assertEqual(pet, self.names(beta, 1))

    def test_no_name_of_a_beta_is_left_in_french_while_its_live_game_translates_it(self):
        for beta_key, live_key in (('retrobeta', 'retro'), ('touchbeta', 'touch')):
            with self.subTest(beta=beta_key), \
                    closing(sqlite3.connect(get_items_db_path(beta_key))) as beta, \
                    closing(sqlite3.connect(get_items_db_path(live_key))) as live:
                for _label, names, column, owner in self.module.OWNED:
                    self.assertEqual([], self.module.translated_since(
                        self.module._owned_names(beta, names, column, owner),
                        self.module._owned_names(live, names, column, owner)))

    def test_the_retro_pipeline_names_the_beta_after_its_database_is_loaded(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(root, 'update_data_retro.py'), encoding='utf-8') as handle:
            text = handle.read()
        self.assertLess(text.index('"items/load-db"'), text.index('"names/live"'))
        self.assertLess(text.index('"recipes/store"'), text.index('"names/live"'))
        self.assertLess(text.index('"names/live"'), text.index('"pets/store"'))
