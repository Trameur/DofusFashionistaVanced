# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest import TestCase, mock
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import build_wakfu_db as builder  # noqa: E402
import get_sets_wakfu as scraper  # noqa: E402


class AWakfuSetKeepsANameWhileItsEnglishPageIsMissingTests(TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dump = self.root / 'dump.json'
        self.cache = self.root / '1' / 'sets.json'
        self.cache.parent.mkdir()

    def test_the_database_uses_the_same_language_order_as_items(self):
        self.dump.write_text(json.dumps({'version': '1', 'equipment': []}), encoding='utf-8')
        self.cache.write_text(json.dumps({'7': {'fr': 'Oak', 'es': 'Tree', 'en': None},
                                          '8': {'en': 'Leaf', 'fr': 'Leaves'},
                                          '9': {}}), encoding='utf-8')
        schema = ['CREATE TABLE stats (id, name, key)',
                  'CREATE TABLE sets (id, name, ankama_id, dofustouch)',
                  'CREATE TABLE set_names (item_set, language, name)']
        with contextlib.closing(sqlite3.connect(':memory:')) as conn, \
                mock.patch.object(builder, 'dofus_schema', return_value=schema), \
                contextlib.redirect_stdout(io.StringIO()):
            counts = builder.build_into(self.dump, self.root / 'absent.db', conn, self.root, None)
            self.assertEqual([(7, 'Oak'), (8, 'Leaf')],
                             conn.execute('SELECT id, name FROM sets ORDER BY id').fetchall())
            self.assertEqual([('es', 'Tree'), ('fr', 'Oak')], conn.execute(
                'SELECT language, name FROM set_names WHERE item_set = 7 ORDER BY language').fetchall())
            self.assertEqual(1, counts['set missing translation, named in fr'])

    def refresh(self, reader):
        with mock.patch.object(scraper, 'opener', return_value=reader), \
                mock.patch.object(scraper.time, 'sleep') as sleep, \
                contextlib.redirect_stdout(io.StringIO()):
            scraper.main(['--dump', str(self.dump), '--out', str(self.root)])
        return sleep

    def test_each_run_tries_only_the_missing_page_once_until_it_has_a_title(self):
        self.dump.write_text(json.dumps({'version': '1', 'equipment': [{'set_id': 7}] * 2}),
                             encoding='utf-8')
        names = {'fr': 'Oak', 'es': 'Tree', 'pt': 'Wood'}
        self.cache.write_text(json.dumps({'7': names}, indent=1, sort_keys=True), encoding='utf-8')
        old = self.cache.read_bytes()
        reader = mock.Mock()
        reader.open.return_value.read.return_value = b'<title></title>'
        self.refresh(reader).assert_called_once_with(scraper.PACE)
        reader.open.assert_called_once_with('https://www.wakfu.com/en/mmorpg/encyclopedia/sets/7',
                                            timeout=45)
        self.assertEqual(old, self.cache.read_bytes())
        reader.open.return_value.read.return_value = b'<title>Branch - Sets</title>'
        self.refresh(reader).assert_called_once_with(scraper.PACE)
        self.assertEqual({'7': dict(names, en='Branch', de='Branch')},
                         json.loads(self.cache.read_text(encoding='utf-8')))
        self.refresh(reader).assert_not_called()
        self.assertEqual(2, reader.open.call_count)

    def test_a_transient_error_does_not_repeat_a_cached_probe(self):
        self.dump.write_text(json.dumps({'version': '1', 'equipment': [{'set_id': 7}]}),
                             encoding='utf-8')
        self.cache.write_text(json.dumps({'7': {'fr': 'Oak'}}), encoding='utf-8')
        old = self.cache.read_bytes()
        reader = mock.Mock()
        reader.open.side_effect = HTTPError('url', 429, 'slow down', {}, None)
        with self.assertRaises(HTTPError):
            self.refresh(reader)
        self.assertEqual(1, reader.open.call_count)
        self.assertEqual(old, self.cache.read_bytes())
