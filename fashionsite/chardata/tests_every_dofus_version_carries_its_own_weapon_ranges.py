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
