# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from contextlib import closing
from copy import deepcopy
import sqlite3
import sys
from unittest import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import SCRAPERS, DumpFixture, hat

sys.path.insert(0, str(SCRAPERS))
import update_audit as audit  # noqa: E402


class SavedItemIdTests(DumpFixture, TestCase):
    def test_old_branches_stay_resolvable_and_an_unchanged_rebuild_is_identical(self):
        item = hat(or_branch_count=3)
        self.build([item])
        previous = self.dump.read_bytes()
        self.build([item])
        self.assertEqual(previous, self.dump.read_bytes())
        db = self.build([hat()])
        self.assertEqual({100000123: 123, 200000123: 123},
                         dict(db.execute('SELECT old_id, item FROM legacy_item_ids')))

    def test_only_the_matching_database_supplies_aliases_with_surviving_targets(self):
        self.dump = self.work / 'item_db_dumped_beta.dump'
        for filename, alias in (('items_beta.db', 100000123), ('items.db', 200000123)):
            with closing(sqlite3.connect(self.work / filename)) as old:
                old.execute('CREATE TABLE legacy_item_ids(old_id INTEGER PRIMARY KEY, item INTEGER)')
                old.executemany('INSERT INTO legacy_item_ids VALUES(?, ?)', [(alias, 123), (100000456, 456)])
                old.commit()
        db = self.build([hat()])
        self.assertEqual([(100000123, 123)], list(db.execute('SELECT * FROM legacy_item_ids')))

    def test_a_reassigned_alias_or_a_physical_row_using_it_stops_the_rebuild(self):
        self.dump.write_text('CREATE TABLE legacy_item_ids(old_id INTEGER PRIMARY KEY, item INTEGER);'
                             'INSERT INTO legacy_item_ids VALUES(100000023,123);', encoding='utf-8')
        for other in (hat(ankama_id=100000023), hat(ankama_id=23, or_branch_count=2)):
            before = self.dump.read_bytes()
            message = self.build([hat(), other], fails=True)
            self.assertIn('legacy item id 100000023', message)
            self.assertEqual(before, self.dump.read_bytes())

    def test_the_audit_checks_each_mapping_even_with_the_same_number_of_aliases(self):
        before = audit.empty_snapshot('dofus3')
        before['tables'] = dict.fromkeys(('items', 'stats', 'stats_of_item', 'sets', 'weapon_hits', 'weapon_ap'), 1)
        before['items'] = {'123': hat(), '456': hat(ankama_id=456)}
        before['legacy_ids'] = {'100000123': '123'}
        self.assertEqual([], audit.compare(before, before)['errors'])
        for replacement in ({'100000456': '456'}, {'100000123': '456'}):
            after = deepcopy(before)
            after['legacy_ids'] = replacement
            self.assertIn('100000123', str(audit.compare(before, after)['errors']))
