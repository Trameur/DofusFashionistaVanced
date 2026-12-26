# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import copy
import json
import unittest

from chardata import wakfu_build_file, wakfu_search, wakfu_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char
from fashionistapulp import wakfu_solve, wakfu_sublimations


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class ASetFollowsItsSearchTests(ResultPageCase):

    solved = None

    def setUp(self):
        super().setUp()
        search = wakfu_search.Search(self.char)
        if self.solved is None:
            result = wakfu_solve.solve_build(search.structure, seconds=60, **search.arguments)
            type(self).solved = wakfu_solution.from_result(
                search.structure, search.level, search.choices, search.key, result)
        wakfu_search.keep(self.char, self.solved)
        self.char.refresh_from_db()
        self.file = wakfu_build_file.export_build(self.char)
        self.assertTrue(self.file['set']['current'])

    def test_an_iop_raised_to_120_keeps_the_level_110_set_as_outdated(self):
        self.assertEqual(110, self.file['set']['level'])
        self.file['level'] = 120
        read = wakfu_build_file.read(json.dumps(self.file))
        self.assertFalse(read.current)
        copy_char = make_char(self.owner, level=120)
        wakfu_build_file.write(copy_char, read)
        stored = wakfu_solution.read(copy_char)
        self.assertEqual(110, stored.level)
        self.assertNotEqual(wakfu_search.key_now(copy_char), stored.key)

    def test_an_old_file_compares_the_choices_its_set_names(self):
        self.file['set'].pop('search_key', None)
        self.assertTrue(wakfu_build_file.read(json.dumps(self.file)).current)
        for key, value in (('class_id', 9), ('preset', 'tank'), ('elements', ['air']),
                           ('battleground', True)):
            with self.subTest(key=key):
                edited = copy.deepcopy(self.file)
                edited['choices'][key] = value
                read = wakfu_build_file.read(json.dumps(edited))
                self.assertIsNotNone(read.solution)
                self.assertFalse(read.current)

    def test_other_search_choices_are_compared_by_the_same_key_as_the_result_page(self):
        self.assertTrue(wakfu_build_file.read(json.dumps(self.file)).current)
        for key, value in (('minimums', {'ap': 8}), ('movement', 0.25), ('content', 'pvp')):
            with self.subTest(key=key):
                edited = copy.deepcopy(self.file)
                edited['choices'][key] = value
                read = wakfu_build_file.read(json.dumps(edited))
                self.assertIsNotNone(read.solution)
                self.assertFalse(read.current)

    def test_a_set_already_outdated_stays_outdated(self):
        self.file['set']['current'] = False
        self.assertFalse(wakfu_build_file.read(json.dumps(self.file)).current)
