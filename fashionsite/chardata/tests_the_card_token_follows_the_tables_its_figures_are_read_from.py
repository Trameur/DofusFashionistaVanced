# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The stamp in a card's token reads the tables shipped beside the code as it reads the code, so a table changed alone draws the card again."""
import hashlib
import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from chardata import build_card


def _digest(roots):
    digest = hashlib.sha1()
    build_card.stamp_files(digest, roots)
    return digest.hexdigest()


def _write(folder, name, text):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), 'w', encoding='utf-8') as handle:
        handle.write(text)


class TheStampReadsTheTablesTests(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        _write(self.root, 'code.py', 'x = 1\n')
        _write(os.path.join(self.root, 'tables'), 'dofus3.json', '{"hit": "35-40"}\n')
        self.roots = [(self.root, build_card.CODE_AND_TABLES)]

    def test_a_table_changed_alone_changes_the_stamp(self):
        before = _digest(self.roots)
        _write(os.path.join(self.root, 'tables'), 'dofus3.json', '{"hit": "36-41"}\n')
        self.assertNotEqual(before, _digest(self.roots))

    def test_a_new_table_changes_the_stamp(self):
        before = _digest(self.roots)
        _write(os.path.join(self.root, 'tables'), 'beta.json', '{}\n')
        self.assertNotEqual(before, _digest(self.roots))

    def test_a_test_a_note_or_a_compiled_file_changes_nothing(self):
        before = _digest(self.roots)
        _write(self.root, 'tests_of_the_code.py', 'y = 2\n')
        _write(self.root, 'notes.txt', 'read me\n')
        _write(os.path.join(self.root, '__pycache__'), 'code.json', '{}\n')
        self.assertEqual(before, _digest(self.roots))

    def test_the_code_stamp_follows_the_tables_of_its_roots(self):
        build_card.code_stamp.cache_clear()
        self.addCleanup(build_card.code_stamp.cache_clear)
        with mock.patch.object(build_card, 'stamped_roots', return_value=self.roots):
            before = build_card.code_stamp()
            _write(os.path.join(self.root, 'tables'), 'dofus3.json', '{"hit": "36-41"}\n')
            build_card.code_stamp.cache_clear()
            self.assertNotEqual(before, build_card.code_stamp())


class TheTablesOfTheTurnAreUnderTheStampTests(SimpleTestCase):

    def _stamped(self, path):
        path = os.path.normcase(os.path.abspath(path))
        return any(path.endswith(suffixes) and os.path.commonpath([path, os.path.normcase(os.path.abspath(root))])
                   == os.path.normcase(os.path.abspath(root))
                   for root, suffixes in build_card.stamped_roots())

    def test_every_table_the_turn_opens_is_read_by_the_stamp(self):
        from chardata import spell_modifiers, spell_reference
        from fashionistapulp import given_spells, item_effects
        opened = []
        real = open

        def spy(path, *args, **kwargs):
            if isinstance(path, str) and path.endswith('.json'):
                opened.append(path)
            return real(path, *args, **kwargs)

        given_spells._CACHE.pop('dofus3', None)
        spell_modifiers._CACHE.pop('dofus3', None)
        with mock.patch('builtins.open', spy):
            given_spells.given_spell_table('dofus3')
            spell_modifiers.spell_modifier_table('dofus3')
        opened.append(os.path.join(given_spells._DIRECTORY, 'dofus3.json'))
        for module in (item_effects, spell_reference):
            folder = os.path.dirname(os.path.abspath(module.__file__))
            self.assertTrue(self._stamped(os.path.join(folder, 'any', 'table.json')), module.__name__)
        self.assertGreaterEqual(len(opened), 3)
        for path in opened:
            self.assertTrue(self._stamped(path), path)
        self.assertFalse(self._stamped(os.path.join(tempfile.gettempdir(), 'elsewhere.json')))
