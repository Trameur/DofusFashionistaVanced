"""The Dragoturkeys, Seemyools and Rhineetles of Dofus 2."""
import sqlite3

from django.test import SimpleTestCase

from chardata import tests_a_mount_is_not_the_equipment_of_the_same_id as same_id
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

FAMILIES = ('Dragoturkey', 'Seemyool', 'Rhineetle')
RIDDEN = 'i.ankama_type = \'mounts\' AND i.ankama_id < 1000'


class TheDofus2CatalogueHoldsItsMountsTests(SimpleTestCase):

    def rows(self, query, version='dofus2'):
        connection = sqlite3.connect('file:%s?mode=ro' % get_items_db_path(version), uri=True)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def test_every_family_is_whole_and_none_is_wild(self):
        counts = {family: self.rows("SELECT COUNT(*) FROM items i WHERE %s AND i.name LIKE '%%%s'"
                                    % (RIDDEN, family))[0][0] for family in FAMILIES}
        self.assertEqual({'Dragoturkey': 68, 'Seemyool': 66, 'Rhineetle': 120}, counts)
        self.assertEqual([], self.rows("SELECT name FROM items WHERE name LIKE 'Wild %' AND ankama_type = 'mounts'"))

    def test_a_mount_is_a_level_60_pet_with_fixed_bonuses_as_on_dofus_3(self):
        query = ("SELECT DISTINCT i.level, t.name, i.item_set, s.min_value, s.max_value FROM items i"
                 " JOIN item_types t ON t.id = i.type JOIN stats_of_item s ON s.item = i.id WHERE %s")
        self.assertEqual([(60, 'Pet', None, None, None)], self.rows(query % RIDDEN))
        self.assertEqual([(60, 'Pet', None, None, None)],
                         self.rows(query % "i.name LIKE '% Dragoturkey' AND i.ankama_type = 'mounts'", 'dofus3'))

    def test_the_bonuses_are_those_of_the_client(self):
        structure = get_structure('dofus2')
        keys = {stat.id: stat.key for stat in structure.get_stats_list()}
        for name, expected in (('Crimson Dragoturkey', {'str': 100, 'vit': 300}),
                               ('Indigo Rhineetle', {'ap': 1, 'cha': 70}),
                               ('Plum Seemyool', {'mp': 1, 'ch': 10}),
                               ('Plum Dragoturkey', {'range': 2, 'vit': 300})):
            with self.subTest(mount=name):
                item = structure.get_item_by_name(name)
                self.assertEqual(expected, {keys[stat]: value for stat, value in item.stats})

    def test_each_mount_is_named_in_the_other_languages(self):
        self.assertEqual([('de', 254), ('es', 254), ('fr', 254), ('pt', 254)], self.rows(
            "SELECT n.language, COUNT(*) FROM item_names n JOIN items i ON i.id = n.item"
            " WHERE %s AND n.name != '' GROUP BY n.language ORDER BY n.language" % RIDDEN))
        self.assertEqual([('Dragodinde Ebène',)], self.rows(
            "SELECT name FROM item_names WHERE item = 1000003 AND language = 'fr'"))

    def test_the_equipment_whose_id_a_mount_reuses_is_still_there(self):
        structure = get_structure('dofus2')
        shared = [ankama_id for ankama_id, in self.rows(
            "SELECT i.ankama_id FROM items i JOIN items e ON e.ankama_id = i.ankama_id AND e.ankama_type = 'equipment'"
            " WHERE %s" % RIDDEN)]
        self.assertEqual(65, len(shared))
        self.assertEqual('Twiggy Sword', structure.get_item_by_ankama_id(44).name)

    def test_nothing_of_that_equipment_is_written_on_the_mount(self):
        for table in ('item_descriptions', 'item_recipes', 'item_criteria', 'min_stat_to_equip', 'max_stat_to_equip',
                      'item_craft_jobs', 'item_drops', 'extra_lines', 'item_flags', 'weapon_ap'):
            with self.subTest(table=table):
                self.assertEqual([(0,)], self.rows('SELECT COUNT(*) FROM %s WHERE item IN (SELECT i.id FROM items i'
                                                   ' WHERE %s)' % (table, RIDDEN)))
        self.assertEqual([], self.rows('SELECT name FROM items i WHERE %s AND skin IS NOT NULL' % RIDDEN))


class ADofus2MountSharingAnIdIsNotTheEquipmentOfThatIdTests(same_id.AMountSharingAnIdIsNotTheEquipmentOfThatIdTests):

    version, shared = 'dofus2', 65
    mount, sword = '44-golden-and-indigo-dragoturkey', '44-twiggy-sword'
