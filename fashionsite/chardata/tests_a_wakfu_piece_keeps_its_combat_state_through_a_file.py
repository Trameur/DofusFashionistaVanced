# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
"""A Wakfu build searched without sublimations nor passives, sent to a file and brought back."""

import json
import unittest

from chardata import wakfu_build_options, wakfu_search, wakfu_solution
from chardata.models import Char
from chardata.wakfu_solution_for_tests import IOP, ResultPageCase
from fashionistapulp import wakfu_solve, wakfu_sublimations
from fashionistapulp.structure import get_structure


def paying_piece(structure):
    """The lowest piece whose combat state moves a total on its own."""
    for item in sorted(structure.get_available_items_list(), key=lambda one: (one.level, one.id)):
        if item.id in wakfu_sublimations.load().GEAR_STATES and wakfu_sublimations.fight_lines(
                [(wakfu_sublimations.GEAR, item.id)], {}, item.level, IOP)[0]:
            return item


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class AWakfuPieceKeepsItsCombatStateTests(ResultPageCase):

    def test_the_state_of_a_piece_counts_as_much_in_the_build_brought_back(self):
        structure = get_structure('wakfu')
        item = paying_piece(structure)
        position = sorted(place for kind, place in structure.get_type_positions()
                          if kind == item.type)[0]
        self.char.level = max(item.level, 1)
        self.char.save()
        choices = wakfu_build_options.WakfuChoices(
            class_id=IOP, preset='damage_melee_single', elements=('fire',),
            locked=((item.id, position),), sublimations=wakfu_build_options.OFF,
            passives=wakfu_sublimations.NONE)
        wakfu_build_options.store(self.char, choices)
        solved = wakfu_solution.from_result(
            structure, self.char.level, choices, wakfu_search.Search(self.char).key,
            wakfu_solve.solve_build(structure, seconds=30, rounds=1, **{
                name: value for name, value in wakfu_build_options.solve_arguments(
                    structure, self.char.level, choices).items() if name != 'rounds'}))
        self.assertNotEqual(solved.totals, solved.sheet_totals)
        self.assertTrue(solved.states)
        wakfu_search.keep(self.char, solved)
        payload = self.client.get('/wakfu/export/fashionista/%d/' % self.char.pk).json()
        response = self.client.post(
            '/wakfu/import/text/', {'text': json.dumps(payload), 'confirm': '1'})
        self.assertEqual(302, response.status_code, response.content[:300])
        copied = wakfu_solution.read(Char.objects.exclude(pk=self.char.pk).get())
        self.assertEqual(solved.item_per_slot, copied.item_per_slot)
        self.assertEqual(solved.states, copied.states)
        self.assertEqual(solved.totals, copied.totals)
        self.assertEqual(solved.life, copied.life)
