# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A list ordered by name puts an accented first letter beside its plain letter, not after Z."""
import sqlite3
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata import recipe_util, resource_ban
from fashionistapulp.fashion_util import strip_accents
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

NAMES = ('Zinco', 'Âmbar', 'Ulna', 'Écaille', 'Casca')
ORDERED = ['Âmbar', 'Casca', 'Écaille', 'Ulna', 'Zinco']


def an_item_with_enough_ingredients():
    conn = sqlite3.connect(get_items_db_path('dofus3'))
    try:
        return conn.execute('SELECT item FROM item_recipes GROUP BY item'
                            ' HAVING COUNT(DISTINCT ingredient_ankama_id) = ? LIMIT 1',
                            (len(NAMES),)).fetchone()[0]
    finally:
        conn.close()


class RecipeOrderTests(SimpleTestCase):

    def test_the_ingredients_of_a_build(self):
        with mock.patch.object(recipe_util, '_ingredient_name', side_effect=NAMES):
            rows = recipe_util.aggregate_ingredients([(an_item_with_enough_ingredients(), 1)], 'pt')
        self.assertEqual(ORDERED, [row['name'] for row in rows['ingredients']])

    def test_the_resources_of_the_workshop(self):
        def lookups(cursor, rows, *args):
            return {(row[1], row[2]): name for row, name in zip(rows, NAMES)}, {}

        with mock.patch.object(recipe_util, '_recipe_lookups', side_effect=lookups):
            found = recipe_util.workshop_breakdown([(an_item_with_enough_ingredients(), 1)], 'pt')
        self.assertEqual(ORDERED, [row['name'] for row in found['resources']])

    def test_the_banned_resources(self):
        keys = ['%d:resources' % number for number in range(1, len(NAMES) + 1)]
        with mock.patch.multiple(resource_ban, banned_resource_keys=lambda char: keys,
                                 _forbidden_per_resource=lambda *args: dict.fromkeys(keys, set()),
                                 _resource_labels=lambda *args: dict(zip(keys, NAMES))):
            rows = resource_ban.ban_state(SimpleNamespace(level=200), get_structure('dofus3'), 'pt', ())[0]
        self.assertEqual(ORDERED, [row['name'] for row in rows])


class EncyclopediaOrderTests(TestCase):

    def test_the_sets_and_the_monsters(self):
        for address, listed in (('/fr/encyclopedia/sets/?sort=name', 'sets_page'),
                                ('/fr/encyclopedia/monsters/?sort=name&q=e', 'monsters_page')):
            with self.subTest(address=address):
                page = self.client.get(address, HTTP_ACCEPT_LANGUAGE='fr')
                self.assertEqual(200, page.status_code)
                names = [entry['name'] for entry in page.context[listed].paginator.object_list]
                plain = [strip_accents(name).lower().strip() for name in names]
                self.assertNotEqual(sorted(names, key=str.lower), sorted(names, key=lambda name: strip_accents(name).lower()))
                self.assertEqual(sorted(plain), plain)
