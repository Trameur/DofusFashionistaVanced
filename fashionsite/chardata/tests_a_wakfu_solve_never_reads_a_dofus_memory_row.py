# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The rows of the solution memory are shared by every game: a Wakfu search reads its own only."""

import dataclasses
import pickle
from unittest import mock

from chardata import wakfu_build_options, wakfu_search, wakfu_solution, wakfu_solution_page
from chardata.models import SolutionMemory
from chardata.wakfu_solution import CLOSEST, MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution


class AWakfuSolveNeverReadsADofusMemoryRowTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.asked = wakfu_search.Search(self.char)
        self.name = MEMORY.name(self.asked.key)

    def dofus_row(self, stored):
        return SolutionMemory.objects.create(
            input_hash=MEMORY.row_hash(self.name), input=b'dofus input',
            stored=pickle.dumps(stored))

    def test_the_key_holds_the_game_and_the_data_version(self):
        self.assertTrue(self.name.startswith(wakfu_solution.KIND))
        with mock.patch.object(wakfu_build_options, 'KEY', 'another game'):
            self.assertNotEqual(self.asked.key,
                                wakfu_build_options.solve_key(self.asked.arguments))
        with mock.patch.object(wakfu_build_options, 'current_data_version',
                               return_value='another version'):
            self.assertNotEqual(self.asked.key, wakfu_search.Search(self.char).key)

    def test_every_choice_changes_the_key(self):
        base = wakfu_build_options.read(self.char)
        head = self.stored.item_per_slot['HEAD']
        ability = min(self.asked.structure.aptitude_abilities)
        moves = {
            'class_id': 9, 'preset': 'damage_distance_single', 'elements': ('water',),
            'content': 'pvp', 'movement': 0.5, 'battleground': True, 'rarities_out': (0, 3),
            'min_item_level': 50, 'budget': wakfu_build_options.REALISTIC,
            'minimums': {'ap': 11}, 'locked': ((head, 'HEAD'),), 'forbidden': (head,),
            'aptitudes': {ability: 1}, 'pet_level': 1, 'mount_level': 1,
            'item_levels': {head: 1}, 'runes': 'none', 'rune_tier': 1, 'sublimations': 'none',
            'passives': 'none', 'state': {'guild_level': 3}}
        self.assertEqual({field.name for field in dataclasses.fields(base)} - {'proposed'},
                         set(moves))
        keys = {self.asked.key}
        for name, value in moves.items():
            keys.add(wakfu_build_options.solve_key(wakfu_build_options.solve_arguments(
                self.asked.structure, self.char.level,
                dataclasses.replace(base, **{name: value}))))
        keys.add(wakfu_build_options.solve_key(wakfu_build_options.solve_arguments(
            self.asked.structure, self.char.level - 1, base)))
        self.assertEqual(len(moves) + 2, len(keys))

    def test_who_wrote_a_minimum_changes_only_the_key_of_the_closest_set(self):
        typed = dataclasses.replace(wakfu_build_options.read(self.char), minimums={'ap': 13})
        proposed = dataclasses.replace(typed, proposed=('ap',))
        key, other = (wakfu_build_options.solve_key(wakfu_build_options.solve_arguments(
            self.asked.structure, self.char.level, one)) for one in (typed, proposed))
        self.assertEqual(key, other)
        self.assertEqual(key, wakfu_search.closest_key(key, typed))
        self.assertNotEqual(key, wakfu_search.closest_key(key, proposed))

    def test_a_set_of_older_data_is_said_to_be_old_and_solved_again(self):
        MEMORY.keep_better(self.asked.key, self.stored)
        newer = make_solution(self.char, value=4.0, data_version='newer')
        with mock.patch.object(wakfu_build_options, 'current_data_version',
                               return_value='newer'), mock.patch.object(
                wakfu_solution_page, 'current_data_version', return_value='newer'):
            self.assertIn('The game has changed since', self.text())
            with self.solving(newer) as run:
                self.client.get(self.path('fashion'))
            run.assert_called_once()
            self.assertEqual(4.0, self.held().value)
            self.assertNotIn('The game has changed since', self.text())

    def test_a_dofus_row_under_the_same_hash_is_a_miss_and_is_left_alone(self):
        for stored in ({'item_per_slot': {'Hat': 1}}, ('dofus input', self.stored), self.stored):
            with self.subTest(stored=type(stored)):
                SolutionMemory.objects.all().delete()
                row = self.dofus_row(stored)
                self.assertIsNone(MEMORY.get(self.asked.key))
                with self.solving(self.stored) as run:
                    self.assertIs(self.stored, wakfu_search.search(self.asked, 0))
                run.assert_called_once()
                kept = SolutionMemory.objects.get(input_hash=row.input_hash)
                self.assertEqual(b'dofus input', bytes(kept.input))
                self.assertEqual(pickle.dumps(stored), bytes(kept.stored))

    def test_a_new_solver_searches_again_and_leaves_the_saved_set_alone(self):
        MEMORY.keep_better(self.asked.key, self.stored)
        self.assertIsNotNone(MEMORY.get(self.asked.key))
        with mock.patch.object(wakfu_solution, 'SOLVER_REVISION',
                               wakfu_solution.SOLVER_REVISION + 1):
            self.assertIsNone(MEMORY.get(self.asked.key))
            with self.solving(self.stored) as run:
                wakfu_search.search(self.asked, 0)
            run.assert_called_once()
            self.assertEqual(self.stored.item_per_slot, self.held().item_per_slot)
            self.assertNotIn('The game has changed since', self.text())

    def test_a_closest_set_is_never_served_as_a_search_result(self):
        MEMORY.keep_better(self.asked.key, self.stored, CLOSEST)
        self.assertIsNone(MEMORY.get(self.asked.key))
        self.assertIsNotNone(MEMORY.get(self.asked.key, CLOSEST))

    def test_the_memory_keeps_the_better_set_of_the_same_choices(self):
        low, high = (make_solution(self.char, value=value) for value in (1.0, 2.0))
        for one in (low, high, low):
            MEMORY.keep_better(self.asked.key, one)
        self.assertEqual(2.0, MEMORY.get(self.asked.key).value)
