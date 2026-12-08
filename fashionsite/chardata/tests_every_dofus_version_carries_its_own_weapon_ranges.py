# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 2, Touch and Retro carry each weapon's range from their own game data, so the best turn reach is offered there and Ranged leaves a melee weapon out."""
import json
import os
import sqlite3

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.spell_combo import WeaponCastable, best_turn, castable_spells
from chardata.turn_reach import MELEE_REACH, MIXED, RANGED, reach_offered, within_reach
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ITEMSCRAPER = os.path.join(ROOT, 'itemscraper')

# Twiggy Sword and Twiggy Bow, by each version's own ankama id
SWORD_AND_BOW = {'dofus2': (44, 91), 'touch': (42, 89), 'touchbeta': (42, 89),
                 'retro': (42, 89), 'retrobeta': (42, 89)}
VERSIONS = tuple(SWORD_AND_BOW)
AP = 12


def _load(*parts):
    with open(os.path.join(ITEMSCRAPER, *parts), encoding='utf-8') as handle:
        return json.load(handle)


def _transformed_ranges(version):
    return {record['ankama_id']: tuple(record['range'])
            for record in _load(version, 'transformed_equipment.json') if record.get('range')}


def _game_range(version, ankama_id):
    """The range the version's own source gives, before any transform when the repository carries it."""
    if version == 'dofus2':
        record = next(item for item in _load('dofus2', 'all_equipment_en.json')['items']
                      if item['ankama_id'] == ankama_id)
        return record['range']['min'], record['range']['max']
    if version == 'touch':
        record = _load('touch_raw', 'Items_fr.json')[str(ankama_id)]
        return record['minRange'], record['range']
    return _transformed_ranges(version)[ankama_id]


def _stored_ranges(version):
    from fashionistapulp.fashionista_config import get_items_db_path
    conn = sqlite3.connect(get_items_db_path(version))
    try:
        rows = list(conn.execute('SELECT items.ankama_id, min_value, max_value FROM weapon_range'
                                 ' JOIN items ON items.id = weapon_range.item'))
    finally:
        conn.close()
    stored = {}
    for ankama_id, lowest, farthest in rows:
        stored.setdefault(ankama_id, set()).add((lowest, farthest))
    return stored


def _weapon(version, ankama_id):
    structure = get_structure(version)
    item = next(item for item in structure.get_available_items_list()
                if item.ankama_id == ankama_id
                and structure.get_type_name_by_id(item.type) == 'Weapon')
    return WeaponCastable(ModelResultItem(item))


class EachVersionCarriesItsOwnWeaponRangesTests(SimpleTestCase):

    def test_a_sword_and_a_bow_carry_the_range_of_their_versions_game_data(self):
        for version, (sword, bow) in SWORD_AND_BOW.items():
            stored = _stored_ranges(version)
            for ankama_id in (sword, bow):
                with self.subTest(version=version, ankama_id=ankama_id):
                    self.assertEqual({tuple(_game_range(version, ankama_id))}, stored[ankama_id])
            with self.subTest(version=version):
                (_low, sword_reach), = stored[sword]
                (_low, bow_reach), = stored[bow]
                self.assertEqual(MELEE_REACH, sword_reach)
                self.assertGreater(bow_reach, MELEE_REACH)

    def test_every_stored_range_is_the_one_of_the_versions_transformed_file(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                expected = {ankama_id: {span}
                            for ankama_id, span in _transformed_ranges(version).items()}
                self.assertTrue(expected)
                self.assertEqual(expected, _stored_ranges(version))

    def test_every_touch_weapon_range_is_the_client_records(self):
        records = _load('touch_raw', 'Items_fr.json')
        for ankama_id, spans in _stored_ranges('touch').items():
            record = records[str(ankama_id)]
            self.assertEqual({(record['minRange'], record['range'])}, spans)

    def test_the_retro_weapon_array_gives_its_range_and_no_range_where_it_has_no_data(self):
        from chardata.tests import itemscraper_module
        decode_weapon_e = itemscraper_module('get_equipments_retro').decode_weapon_e
        self.assertEqual([2, 6], decode_weapon_e([True, False, 50, 30, 6, 2, 4, 5])['range'])
        self.assertNotIn('range', decode_weapon_e([False, False, -1, -1, -1, 1, -1, -1]))


class TheReachIsOfferedOnEveryDofusVersionTests(SimpleTestCase):

    def test_reach_is_offered_on_dofus2_touch_and_retro(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertTrue(reach_offered(version))


class RangedLeavesAMeleeWeaponOutOnEveryVersionTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def _stats(self, version):
        stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
        stats.update({key: value for key, value in (('str', 900), ('agi', 300), ('pow', 100),
                                                     ('dam', 30), ('hp', 4000))
                      if key in stats})
        return stats

    def test_ranged_leaves_the_sword_out_of_the_best_turn_and_keeps_the_bow(self):
        for version, (sword_id, bow_id) in SWORD_AND_BOW.items():
            with self.subTest(version=version):
                set_current_game_version(version)
                sword, bow = _weapon(version, sword_id), _weapon(version, bow_id)
                self.assertEqual(MELEE_REACH, sword.reach)
                self.assertGreater(bow.reach, MELEE_REACH)
                self.assertEqual([bow], within_reach([sword, bow], RANGED))
                stats = self._stats(version)
                _total, mixed = best_turn(stats, [sword], AP, game_version=version,
                                          caster_level=200, reach=MIXED)
                self.assertEqual({sword.name}, {name for name, _damage in mixed})
                _total, ranged = best_turn(stats, [sword], AP, game_version=version,
                                           caster_level=200, reach=RANGED)
                self.assertEqual([], ranged)
                spells = castable_spells('Iop', 200, version)
                _total, order = best_turn(stats, spells + [sword], AP, game_version=version,
                                          caster_level=200, reach=RANGED)
                self.assertNotIn(sword.name, [name for name, _damage in order])


MELEE_FAMILIES = ('sword', 'dagger', 'axe')

# Weapons of those families whose own game data gives another range, found by the
# test below over the whole database. A weapon without a range row is a Retro record
# the game itself leaves empty (min -1, max -1 in the client).
NO_RANGE = (None, None)
RANGE_EXCEPTIONS = {
    'dofus3': {20353: (1, 2), 22368: (1, 2), 31786: (1, 2), 32163: (1, 2),
               34745: (1, 2), 34748: (1, 2)},
    'beta': {20353: (1, 2), 22368: (1, 2), 31786: (1, 2), 32163: (1, 2),
             34745: (1, 2), 34748: (1, 2)},
    'dofus2': {},
    'touch': {10634: (1, 5)},
    'touchbeta': {10634: (1, 5)},
    'retro': {10634: (1, 5), 13039: (1, 4), 8093: NO_RANGE, 3358: NO_RANGE},
    'retrobeta': {10634: (1, 5), 13039: (1, 4), 8093: NO_RANGE, 3358: NO_RANGE},
}
RAW_EQUIPMENT = {'dofus3': ('all_equipment_en.json',), 'beta': ('beta', 'all_equipment_en.json')}
TOUCH_RAW = ('touch_raw', 'Items_fr.json')


def _weapons_by_family(version):
    """{item row: (ankama id, name, family key, {(min, max)})} for every sword, dagger, axe and bow."""
    from fashionistapulp.fashionista_config import get_items_db_path
    conn = sqlite3.connect(get_items_db_path(version))
    try:
        rows = list(conn.execute(
            'SELECT items.id, items.ankama_id, items.name, weapontype.key, min_value, max_value'
            ' FROM weapon_weapontype JOIN weapontype ON weapontype.id = weapon_weapontype.weapontype'
            ' JOIN items ON items.id = weapon_weapontype.item'
            ' LEFT JOIN weapon_range ON weapon_range.item = items.id'
            ' WHERE weapontype.key IN (?, ?, ?, ?)', MELEE_FAMILIES + ('bow',)))
    finally:
        conn.close()
    weapons = {}
    for row_id, ankama_id, name, family, lowest, farthest in rows:
        weapons.setdefault(row_id, (ankama_id, name, family, set()))[3].add((lowest, farthest))
    return weapons


def _breaks_the_family_rule(family, spans):
    if family == 'bow':
        return any(lowest is None or lowest < 2 for lowest, _farthest in spans)
    return spans != {(1, 1)}


class EverySwordDaggerAxeIsMeleeAndEveryBowShootsFromTwoOrMoreTests(SimpleTestCase):

    def test_the_whole_database_of_each_version_keeps_the_family_ranges_but_the_listed_weapons(self):
        for version in RANGE_EXCEPTIONS:
            with self.subTest(version=version):
                weapons = _weapons_by_family(version)
                for family in MELEE_FAMILIES + ('bow',):
                    self.assertTrue(any(entry[2] == family for entry in weapons.values()), family)
                broken = {}
                for ankama_id, name, family, spans in weapons.values():
                    if _breaks_the_family_rule(family, spans):
                        (span,) = spans
                        broken[ankama_id] = span
                self.assertEqual(RANGE_EXCEPTIONS[version], broken)

    def test_each_listed_weapon_has_the_range_of_its_versions_game_data(self):
        records = _load(*TOUCH_RAW)
        touch = {ankama_id: (records[str(ankama_id)]['minRange'], records[str(ankama_id)]['range'])
                 for ankama_id in RANGE_EXCEPTIONS['touch']}
        self.assertEqual(RANGE_EXCEPTIONS['touch'], touch)
        for version, parts in RAW_EQUIPMENT.items():
            with self.subTest(version=version):
                by_id = {item['ankama_id']: item['range'] for item in _load(*parts)['items']
                         if item['ankama_id'] in RANGE_EXCEPTIONS[version]}
                spans = {ankama_id: (by_id[ankama_id]['min'], by_id[ankama_id]['max'])
                         for ankama_id in RANGE_EXCEPTIONS[version]}
                self.assertEqual(RANGE_EXCEPTIONS[version], spans)


class CheckRebuildNoticesAShortWeaponRangeTableTests(SimpleTestCase):

    def _module(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'check_rebuild', os.path.join(ITEMSCRAPER, 'check_rebuild.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_no_version_holds_fewer_weapon_ranges_than_weapon_costs_today(self):
        from fashionistapulp.fashionista_config import get_items_db_path
        module = self._module()
        for version in RANGE_EXCEPTIONS:
            with self.subTest(version=version):
                weapon_costs, weapon_ranges = module.weapon_row_counts(get_items_db_path(version))
                self.assertTrue(weapon_costs)
                self.assertFalse(module.ranges_short(weapon_costs, weapon_ranges))

    def test_a_weapon_range_table_emptied_of_a_twentieth_of_its_rows_is_short(self):
        import shutil
        import tempfile
        from fashionistapulp.fashionista_config import get_items_db_path
        module = self._module()
        handle, path = tempfile.mkstemp(suffix='.db')
        os.close(handle)
        try:
            shutil.copy(get_items_db_path('retro'), path)
            conn = sqlite3.connect(path)
            try:
                conn.execute('DELETE FROM weapon_range WHERE rowid % 20 = 0')
                conn.commit()
            finally:
                conn.close()
            weapon_costs, weapon_ranges = module.weapon_row_counts(path)
        finally:
            os.unlink(path)
        self.assertTrue(module.ranges_short(weapon_costs, weapon_ranges))
