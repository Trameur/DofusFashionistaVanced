# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The retire step puts lost items back, hidden: the rebuild check must still see a truncated import."""
import contextlib
import io
import os
import shutil
import sqlite3
import sys
import tempfile
from unittest import mock

from django.test import SimpleTestCase

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'itemscraper'))
import check_rebuild
import keep_db_tables
from fashionistapulp.fashionista_config import get_items_db_path


class TheRebuildCheckSeesTheItemsAnImportLostTests(SimpleTestCase):

    def _check_after_losing(self, version, where):
        """(exit code, output, names lost) of the check once an import lost the items matching where."""
        original = get_items_db_path(version)
        with tempfile.TemporaryDirectory() as work:
            rebuilt = os.path.join(work, 'rebuilt.db')
            shutil.copyfile(original, rebuilt)
            connection = sqlite3.connect(rebuilt)
            try:
                lost = [name for name, in connection.execute(
                    'SELECT name FROM items WHERE COALESCE(removed, 0) = 0 AND %s' % where)]
                connection.execute('DELETE FROM items WHERE %s' % where)
                connection.commit()
            finally:
                connection.close()
            keep_db_tables.keep_retired_items(original, rebuilt)
            output = io.StringIO()
            with mock.patch.object(check_rebuild, 'get_items_db_path', return_value=rebuilt), \
                    mock.patch.object(check_rebuild, 'read_committed',
                                      return_value=check_rebuild.read_db(original)), \
                    contextlib.redirect_stdout(output):
                code = check_rebuild.main(['--only', version])
        return code, output.getvalue(), lost

    def test_a_truncated_import_fails_with_the_number_and_the_first_names(self):
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                code, output, lost = self._check_after_losing(version, 'id % 4 = 0')
                self.assertEqual(1, code, output)
                self.assertRegex(output, r'%d of \d+ items shown before are now hidden or gone' % len(lost))
                self.assertIn(sorted(lost)[0], output)

    def test_an_import_that_drops_a_few_items_passes_and_names_them(self):
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                code, output, lost = self._check_after_losing(
                    version, 'id IN (SELECT id FROM items WHERE COALESCE(removed, 0) = 0 ORDER BY id LIMIT 3)')
                self.assertEqual(0, code, output)
                self.assertIn('3 of ', output)
                for name in lost:
                    self.assertIn(name, output)

    def test_an_import_that_loses_nothing_says_nothing(self):
        code, output, _lost = self._check_after_losing('retro', '0')
        self.assertEqual(0, code, output)
        self.assertNotIn('hidden or gone', output)

    def test_the_dump_and_the_database_flag_the_same_items_removed(self):
        _counts, _items, removed = check_rebuild.read_committed('dofus3')
        if removed is None:
            self.skipTest('the committed dofus3 dump is not readable here')
        self.assertEqual(removed, check_rebuild.read_db(get_items_db_path('dofus3'))[2])
