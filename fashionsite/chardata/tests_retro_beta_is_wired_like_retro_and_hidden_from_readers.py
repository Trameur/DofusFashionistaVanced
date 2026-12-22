# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Retro Beta carries its own data, reads every Retro table through the Retro rules, forbids the Retro rows by default, builds a Retro set, and the readers reach it like any other version."""
import glob
import importlib
import json
import os
import sqlite3

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata.data_versions import indexed_version, is_listed
from chardata.lock_forbid import DEFAULT_EXCLUSION_ANKAMA_IDS, DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION, get_default_exclusions
from chardata.spell_buffs import get_damage_spells_for_version, retro_spell_module
from chardata.targets import TARGET_VERSIONS
from chardata.tests_every_per_version_table_names_every_dofus_version import KEYED_TABLES, SPLIT_TABLES
from chardata.version_compat import CLASSES_NOT_IN_VERSION
from fashionistapulp import fashionista_config
from fashionistapulp.combat.rules import record_version
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.dofus_constants import CHARACTER_CLASSES
from fashionistapulp.game_versions import (GAME_VERSIONS, main_game, prefixed_reader_versions,
                                           reader_dofus_versions, switcher_games, version_keys)
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionsite import urls

KEY = 'retrobeta'
MAIN = 'retro'
HERE = os.path.dirname(os.path.abspath(__file__))
PULP = os.path.dirname(os.path.abspath(fashionista_config.__file__))
SITEMAP_SECTIONS = ('pages', 'items', 'sets', 'resources', 'monsters')
SHARED_WITH_THE_MAIN_GAME = ('combat_rules', 'combat_readings')
OWN_RULES = ('CLASSES_NOT_IN_VERSION', 'DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION', '_FRENCH_VERSION_NAME',
             'VERSION_COLOURS')


def per_key_tables():
    """Every folder of per-version JSON files that holds a Retro file."""
    return sorted(os.path.dirname(path) for pattern in (os.path.join(HERE, '*', MAIN + '.json'),
                                                         os.path.join(PULP, '*', MAIN + '.json'))
                  for path in glob.glob(pattern))


def classes_of(version):
    with open(os.path.join(HERE, 'spell_reference', version + '.json'), encoding='utf-8') as handle:
        return set(json.load(handle))


def table(module_name, attribute):
    return getattr(importlib.import_module(module_name), attribute)


# A tester mount and an unfinished cloak, first in the Retro Beta, in Retro since 1.50
ROWS_SINCE_1_50 = (7810, 20361)
WABBIT_GM_BELT = 6498
WABBIT_GM = 182


class RetroBetaCarriesItsOwnDataTests(SimpleTestCase):

    def test_its_item_database_holds_nearly_the_whole_retro_catalogue(self):
        beta = {item.ankama_id for item in get_structure(KEY).get_available_items_list()}
        retro = {item.ankama_id for item in get_structure(MAIN).get_available_items_list()}
        self.assertGreater(len(beta), 0.95 * len(retro))

    def test_every_per_version_json_table_of_retro_has_a_retro_beta_file(self):
        folders = per_key_tables()
        self.assertGreaterEqual(len(folders), 5)
        for folder in folders:
            name = os.path.basename(folder)
            with self.subTest(table=name):
                if name in SHARED_WITH_THE_MAIN_GAME:
                    self.assertFalse(os.path.exists(os.path.join(folder, KEY + '.json')))
                    continue
                with open(os.path.join(folder, KEY + '.json'), encoding='utf-8') as handle:
                    self.assertTrue(json.load(handle))

    def test_it_reads_the_combat_record_of_its_main_game_and_takes_targets(self):
        self.assertEqual(MAIN, record_version(KEY))
        self.assertIn(MAIN, TARGET_VERSIONS)
        self.assertIn(KEY, TARGET_VERSIONS)

    def test_its_spells_are_its_own_module_and_keep_every_retro_damage_spell(self):
        beta = get_damage_spells_for_version(KEY)
        retro = get_damage_spells_for_version(MAIN)
        self.assertIs(retro_spell_module(KEY).RETRO_DAMAGE_SPELLS, beta)
        self.assertIsNot(retro_spell_module(MAIN), retro_spell_module(KEY))
        self.assertEqual(set(), set(retro) - set(beta))
        self.assertEqual(classes_of(MAIN), classes_of(KEY))

    def test_the_classes_it_lacks_are_the_ones_its_spell_data_lacks(self):
        for version in (MAIN, KEY):
            with self.subTest(version=version):
                self.assertEqual(set(CHARACTER_CLASSES) - classes_of(version),
                                 set(CLASSES_NOT_IN_VERSION[version]))


class RetroBetaReadsTheRetroTablesTests(SimpleTestCase):

    def test_its_rules_follow_the_retro_main_game(self):
        self.assertEqual(MAIN, main_game(KEY))
        self.assertEqual(GAME_VERSIONS[MAIN].family, GAME_VERSIONS[KEY].family)

    def test_every_keyed_table_gives_it_the_retro_entry(self):
        for module_name, attribute in KEYED_TABLES:
            if attribute in OWN_RULES:
                continue
            found = table(module_name, attribute)
            with self.subTest(table='%s.%s' % (module_name, attribute)):
                if isinstance(found, dict):
                    self.assertIs(found[MAIN], found[KEY])
                else:
                    self.assertEqual(MAIN in found, KEY in found)

    def test_it_has_no_build_site_of_its_own(self):
        for module_name, hosts, without in SPLIT_TABLES:
            with self.subTest(table=hosts):
                self.assertNotIn(KEY, table(module_name, hosts))
                self.assertIn(KEY, table(module_name, without))


class Retro150RowsAreForbiddenByDefaultTests(SimpleTestCase):

    def rows(self, key):
        connection = sqlite3.connect(get_items_db_path(key))
        self.addCleanup(connection.close)
        return connection

    def test_the_beta_list_is_the_retro_list_and_holds_the_rows_no_list_covers(self):
        self.assertEqual(DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION[MAIN], DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION[KEY])
        for ankama_id in ROWS_SINCE_1_50:
            with self.subTest(ankama_id=ankama_id):
                self.assertIn(ankama_id, DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION[MAIN])
                self.assertNotIn(ankama_id, DEFAULT_EXCLUSION_ANKAMA_IDS)

    def test_the_wabbit_gm_belt_drops_from_its_monster_and_is_not_forbidden(self):
        for key in (MAIN, KEY):
            with self.subTest(version=key):
                drops = self.rows(key).execute(
                    'SELECT d.monster_ankama_id FROM item_drops d JOIN items i ON i.id = d.item '
                    'WHERE i.ankama_id = ?', (WABBIT_GM_BELT,)).fetchall()
                self.assertIn((WABBIT_GM,), drops)
                self.assertNotIn(WABBIT_GM_BELT, DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION[key])

    def test_the_tester_mount_prospecting_is_gone_or_ten_times_any_other(self):
        for key in (MAIN, KEY):
            with self.subTest(version=key):
                rows = self.rows(key).execute(
                    "SELECT i.ankama_id, s.value FROM stats_of_item s JOIN items i ON i.id = s.item "
                    "JOIN stats t ON t.id = s.stat JOIN item_types y ON y.id = i.type "
                    "WHERE t.name = 'Prospecting' AND y.name = 'Pet'").fetchall()
                tester = [value for ankama_id, value in rows if ankama_id in ROWS_SINCE_1_50]
                others = [value for ankama_id, value in rows if ankama_id not in ROWS_SINCE_1_50]
                self.assertLessEqual(len(tester), 1)
                for value in tester:
                    self.assertGreaterEqual(value, 10 * max(others))

    def test_the_unfinished_row_carries_no_stat(self):
        for key in (MAIN, KEY):
            with self.subTest(version=key):
                counts = dict(self.rows(key).execute(
                    'SELECT i.ankama_id, COUNT(s.stat) FROM items i LEFT JOIN stats_of_item s ON s.item = i.id '
                    'WHERE i.ankama_id IN (%s) GROUP BY i.ankama_id' % ','.join('?' * len(ROWS_SINCE_1_50)),
                    ROWS_SINCE_1_50).fetchall())
                self.assertEqual(1, sum(1 for count in counts.values() if count == 0))

    def test_the_rows_stay_in_the_catalogue_and_are_forbidden_by_default(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for key in (MAIN, KEY):
            set_current_game_version(key)
            structure = get_structure(key)
            available = {item.ankama_id for item in structure.get_available_items_list()}
            removed = dict(self.rows(key).execute('SELECT ankama_id, removed FROM items').fetchall())
            default = set(get_default_exclusions(None))
            for ankama_id in ROWS_SINCE_1_50:
                with self.subTest(version=key, ankama_id=ankama_id):
                    self.assertIn(ankama_id, available)
                    self.assertFalse(removed[ankama_id])
                    self.assertIn(structure.get_item_by_ankama_id(ankama_id).id, default)


class RetroBetaStoresNoMovementSentinelTests(SimpleTestCase):

    def grade_rows(self, key):
        connection = sqlite3.connect(get_items_db_path(key))
        self.addCleanup(connection.close)
        return connection.execute('SELECT * FROM monster_grades ORDER BY monster_ankama_id, grade').fetchall()

    def test_a_creature_that_never_moves_is_stored_as_no_value(self):
        rows = self.grade_rows(KEY)
        self.assertTrue(rows)
        self.assertEqual([], [row for row in rows if any(row[index] is not None and row[index] < 0 for index in (4, 5))])

    def test_the_grades_the_beta_lang_does_not_change_are_those_of_main(self):
        main = {row[:2]: row for row in self.grade_rows('retro')}
        beta = {row[:2]: row for row in self.grade_rows(KEY)}
        self.assertTrue(set(beta) <= set(main))
        self.assertEqual([], [key for key in beta if beta[key][4:6] != main[key][4:6]])


class RetroBetaBuildsARetroSetTests(TestCase):

    def test_a_retro_class_gets_a_set(self):
        from chardata.coaching_view import create_build
        from chardata.fashion_action import fashion
        from chardata.solution import get_solution
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(KEY)
        for char_class in ('Iop', 'Cra'):
            with self.subTest(char_class=char_class):
                request = RequestFactory().get('/')
                request.user = User.objects.create_user('retrobeta-' + char_class)
                request.game_version = KEY
                request.LANGUAGE_CODE = 'en'
                request.session = {}
                char = create_build(request, char_class, 50, {'str'}, KEY)
                fashion(request, char.id)
                char.refresh_from_db()
                self.assertEqual(KEY, char.game_version)
                solution = get_solution(char)
                self.assertIsNotNone(solution)
                equipped = [item for item in solution.item_list if item.item_added]
                self.assertGreaterEqual(len(equipped), 3)
                self.assertTrue(all(item.level <= 50 for item in equipped))


class RetroBetaReachesTheReadersTests(TestCase):

    def test_the_reader_lists_name_it_and_the_switcher_keeps_it_in_its_game(self):
        self.assertIn(KEY, version_keys())
        self.assertIn(KEY, reader_dofus_versions())
        self.assertIn(KEY, prefixed_reader_versions())
        self.assertEqual([MAIN], [main for main, members in switcher_games() if KEY in [main] + list(members)])

    def test_it_has_its_own_routes(self):
        self.assertIn((GAME_VERSIONS[KEY].prefix + '/', KEY),
                      [(str(pattern.pattern), pattern.namespace) for pattern in urls._prefixed_version_routes()])

    def test_the_home_page_links_to_it_only_while_it_is_listed(self):
        response = self.client.get('/')
        self.assertEqual(200, response.status_code)
        page = response.content.decode('utf-8')
        self.assertIn('rel="alternate"', page)
        self.assertIn('/%s/' % MAIN, page)
        self.assertEqual(is_listed(KEY), '/%s/' % KEY in page)

    def test_the_sitemap_names_it_only_while_the_live_game_is_behind(self):
        saved = dict(urls._SITEMAP_CACHES)
        saved_items = dict(urls._SITEMAP_ITEM_CACHE)
        urls._SITEMAP_CACHES.clear()
        self.addCleanup(urls._SITEMAP_CACHES.update, saved)
        self.addCleanup(urls._SITEMAP_CACHES.clear)
        self.addCleanup(urls._SITEMAP_ITEM_CACHE.update, saved_items)
        built = {name: dict(urls.SITEMAP_SECTIONS)[name](urls.SITEMAP_BASE) for name in SITEMAP_SECTIONS}
        for name, body in built.items():
            with self.subTest(section=name):
                self.assertIn('/%s/' % MAIN, body)
                self.assertEqual(indexed_version(KEY) == KEY and name in ('pages', 'items'), '/%s/' % KEY in body)
