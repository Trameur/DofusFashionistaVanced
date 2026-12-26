# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from unittest import TestCase

SCRAPERS = Path(__file__).resolve().parents[2] / 'itemscraper'


def hat(**fields):
    return dict({'ankama_id': 123, 'ankama_type': 'equipment', 'name_en': 'Hat',
                 'level': 10, 'w_type': 'Hat', 'stats': []}, **fields)


class DumpFixture:
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.dump = self.work / 'item_db_dumped.dump'

    def build(self, pieces, sets=(), fails=False):
        for name, rows in (('equipment', pieces), ('sets', sets)):
            path = self.work / ('transformed_%s.json' % name)
            path.write_text(json.dumps(rows), encoding='utf-8')
        result = subprocess.run(
            [sys.executable, '-I', 'get_equipments3.py', '--input-dir', str(self.work),
             '--dump-output', str(self.dump)], cwd=SCRAPERS, capture_output=True, text=True, timeout=60)
        if fails:
            self.assertNotEqual(0, result.returncode)
            return result.stdout + result.stderr
        self.assertEqual(0, result.returncode, result.stderr)
        database = sqlite3.connect(':memory:')
        self.addCleanup(database.close)
        database.executescript(self.dump.read_text(encoding='utf-8'))
        return database


class OnlyACompleteEquipmentDumpReplacesThePreviousOneTests(DumpFixture, TestCase):
    def test_absent_translations_are_omitted_from_both_name_tables(self):
        group = {'ankama_id': 4, 'name_en': 'Set', 'name_pt': None, 'equipment_ids': [123]}
        db = self.build([hat(name_pt=None, name_fr="A's hat")], [group])
        self.assertEqual([(123, 'fr', "A's hat")], list(db.execute('SELECT * FROM item_names')))
        self.assertEqual([], list(db.execute('SELECT * FROM set_names')))

    def test_bad_names_and_invalid_sql_leave_the_last_dump_intact(self):
        self.build([hat()])
        previous = self.dump.read_bytes()
        files = set(self.work.iterdir())
        for piece, sets in [(hat(name_en=None), []), (hat(), [{'ankama_id': 4, 'name_en': ' '}]),
                            (hat(level='invalid'), [])]:
            with self.subTest(piece=piece, sets=sets):
                self.build([piece], sets, fails=True)
                self.assertEqual(previous, self.dump.read_bytes())
                self.assertEqual(files, set(self.work.iterdir()))
