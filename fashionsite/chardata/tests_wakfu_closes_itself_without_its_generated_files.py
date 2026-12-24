# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A missing, old or cut Wakfu file closes Wakfu at start and leaves the rest of the site alone."""

import contextlib
import io
import os
import sqlite3
import sys
import tempfile
import types
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from chardata.apps import close_wakfu_without_its_data
from fashionistapulp import wakfu_data
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.wakfu_db import create_tables
from fashionsite import preload

MODULE = 'fashionistapulp.wakfu_special_items'
VERSION = '1.2.3'


def _block(**facts):
    names = {name: {1: 1} for name in wakfu_data.BLOCK_NAMES}
    block = types.ModuleType(MODULE)
    block.__dict__.update({**names, 'DATA_VERSION': VERSION, **facts})
    return block


def _make_database(path, left_empty=()):
    with contextlib.closing(sqlite3.connect(path)) as connection:
        create_tables(connection)
        for table in wakfu_data.FILLED_TABLES:
            connection.execute('CREATE TABLE IF NOT EXISTS %s (id INTEGER)' % table)
        for table, columns in wakfu_data._columns(connection).items():
            if table not in left_empty and not table.startswith('sqlite_'):
                connection.execute('INSERT INTO "%s" VALUES (%s)' % (
                    table, ', '.join(["'%s'" % VERSION if table == 'data_version' else '1']
                                     * len(columns))))
        connection.commit()


class WakfuClosesItselfWithoutItsGeneratedFilesTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'items_wakfu.db')
        self._use_block(_block())

    def _use_block(self, block):
        patched = mock.patch.dict(sys.modules, {MODULE: block})
        patched.start()
        self.addCleanup(patched.stop)

    def _problems(self):
        return ' / '.join(wakfu_data.problems(self.path))

    def test_complete_files_have_no_problem(self):
        _make_database(self.path)
        self.assertEqual('', self._problems())

    def test_a_missing_database_is_named_and_not_created(self):
        self.assertIn('items_wakfu.db is missing', self._problems())
        self.assertFalse(os.path.exists(self.path))

    def test_an_empty_database_file_is_refused(self):
        open(self.path, 'wb').close()
        self.assertIn('table items is missing', self._problems())

    def test_a_table_without_a_column_the_code_reads_is_refused(self):
        _make_database(self.path)
        with contextlib.closing(sqlite3.connect(self.path)) as connection:
            connection.execute('DROP TABLE abilities')
            connection.execute('CREATE TABLE abilities (id INTEGER)')
            connection.execute('INSERT INTO abilities VALUES (1)')
            connection.commit()
        self.assertIn('table abilities has no column', self._problems())

    def test_a_table_left_empty_is_refused(self):
        _make_database(self.path, left_empty=('items', 'max_level_to_equip'))
        self.assertEqual('table items is empty', self._problems())

    def test_a_cut_database_is_refused(self):
        _make_database(self.path)
        with open(self.path, 'r+b') as handle:
            handle.truncate(os.path.getsize(self.path) // 2)
        self.assertIn('items_wakfu.db', self._problems())

    def test_a_block_that_does_not_import_is_refused(self):
        _make_database(self.path)
        self._use_block(None)
        self.assertIn('wakfu_special_items.py cannot be read', self._problems())
        with mock.patch.object(wakfu_data.importlib, 'import_module', side_effect=SyntaxError):
            self.assertIn('wakfu_special_items.py cannot be read: SyntaxError', self._problems())

    def test_a_block_written_before_the_class_resources_is_refused(self):
        _make_database(self.path)
        older = _block()
        del older.SPELL_COSTS, older.GAUGES
        self._use_block(older)
        self.assertEqual('wakfu_special_items.py has no SPELL_COSTS, GAUGES', self._problems())

    def test_a_block_written_before_the_shares_of_the_level_is_refused(self):
        _make_database(self.path)
        older = _block()
        del older.ITEM_SHARES
        self._use_block(older)
        self.assertEqual('wakfu_special_items.py has no ITEM_SHARES', self._problems())

    def test_a_block_of_another_version_is_refused(self):
        _make_database(self.path)
        self._use_block(_block(DATA_VERSION='1.2.4'))
        self.assertIn('is of version 1.2.4 and items_wakfu.db of 1.2.3', self._problems())

    def test_the_installed_database_has_no_filled_table_the_check_forgets(self):
        path = get_items_db_path('wakfu')
        if wakfu_data.read_database(path)[1]:
            self.skipTest('no complete items_wakfu.db here')
        with contextlib.closing(sqlite3.connect(':memory:')) as connection:
            create_tables(connection)
            known = set(wakfu_data._columns(connection)) | set(wakfu_data.FILLED_TABLES)
        with contextlib.closing(sqlite3.connect(path)) as connection:
            forgotten = {name for name in set(wakfu_data._columns(connection)) - known
                         if not name.startswith('sqlite_') and connection.execute(
                             'SELECT 1 FROM "%s" LIMIT 1' % name).fetchone()}
        self.assertEqual(set(), forgotten)


class TheStartClosesWakfuOnlyForAProblemTests(SimpleTestCase):
    def _start(self, flag, found):
        written = io.StringIO()
        with override_settings(EXPERIMENTS=dict(settings.EXPERIMENTS, WAKFU=flag)), \
                mock.patch('fashionistapulp.wakfu_data.problems', return_value=found) as asked, \
                contextlib.redirect_stderr(written):
            others = {key: value for key, value in settings.EXPERIMENTS.items() if key != 'WAKFU'}
            close_wakfu_without_its_data()
            left = dict(settings.EXPERIMENTS)
        self.assertEqual(others, {key: left[key] for key in others})
        return left['WAKFU'], written.getvalue(), asked.called

    def test_ready_files_leave_the_flag_on(self):
        self.assertEqual((True, '', True), self._start(True, []))

    def test_a_problem_closes_wakfu_and_says_why(self):
        flag, written, _ = self._start(True, ['items_wakfu.db is missing'])
        self.assertFalse(flag)
        self.assertEqual('Wakfu stays closed: items_wakfu.db is missing\n', written)

    def test_a_closed_wakfu_opens_no_file(self):
        self.assertEqual((False, '', False), self._start(False, ['anything']))

    def test_the_command_fails_on_a_problem_and_passes_without_one(self):
        name = 'chardata.management.commands.check_wakfu_data.'
        for found, ends in ((['table items is empty'], 'PROBLEM table items is empty\n'),
                            ([], 'wakfu data ready\n')):
            said = io.StringIO()
            with mock.patch(name + 'problems', return_value=found), \
                    mock.patch(name + 'read_database', return_value=('1.2.3', found)):
                if found:
                    with self.assertRaises(SystemExit) as stopped:
                        call_command('check_wakfu_data', stdout=said)
                    self.assertEqual(1, stopped.exception.code)
                else:
                    call_command('check_wakfu_data', stdout=said)
            self.assertTrue(said.getvalue().endswith(ends), said.getvalue())


class TheMasterReadsTheWakfuItemsOnlyWhileWakfuIsOpenTests(SimpleTestCase):
    def test_the_items_are_read_ahead_only_with_the_flag_on(self):
        for flag, wanted in ((False, []), (True, [mock.call('wakfu')])):
            with override_settings(EXPERIMENTS=dict(settings.EXPERIMENTS, WAKFU=flag)), \
                    mock.patch('fashionistapulp.structure.get_structure') as read:
                preload.warm_wakfu()
            self.assertEqual(wanted, read.mock_calls)

    def test_items_that_cannot_be_read_do_not_stop_the_start(self):
        with override_settings(EXPERIMENTS=dict(settings.EXPERIMENTS, WAKFU=True)), \
                mock.patch('fashionistapulp.structure.get_structure', side_effect=sqlite3.Error), \
                mock.patch.object(preload.logger, 'exception') as said:
            preload.warm_wakfu()
        self.assertTrue(said.called)
