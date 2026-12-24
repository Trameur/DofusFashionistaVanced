# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Crimson Dofus adds its wearer's level in mastery once wherever a build is read."""

import json
import os
import unittest

from chardata import (wakfu_build_file, wakfu_build_options, wakfu_enchant,
                      wakfu_encyclopedia_data, wakfu_solution, wakfu_solution_page)
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution, pieces
from chardata.wakfu_spells_view import sheet_totals
from fashionistapulp import wakfu_legality, wakfu_sublimations
from fashionistapulp.structure import get_structure

CRIMSON_DOFUS, LEVEL, MASTERY = 33395, 230, 'dmg_in_percent'
ELEMENTS = ('fire', 'water', 'earth', 'air')


@unittest.skipIf(wakfu_sublimations.load() is None
                 or not os.path.exists(wakfu_encyclopedia_data.database_path()),
                 'no Wakfu database or block built; run update_data_wakfu.py')
class AShareOfTheLevelCountsOnceOnEveryPageTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        item = self.structure.get_item_by_id(CRIMSON_DOFUS)
        self.position = next(position for kind, position in self.structure.get_type_positions()
                             if kind == item.type)
        worn = pieces(LEVEL, ('BELT', 'BACK'))
        self.plain, self.dofus = (self.build_of(one) for one in (
            worn, dict(worn, **{self.position: CRIMSON_DOFUS})))

    def build_of(self, worn):
        """A build whose set went through the file import, which counts it from its pieces."""
        char = make_char(self.owner, LEVEL)
        set_minimal_solution(char, make_solution(
            char, item_per_slot=worn, spread=self.spread(worn)))
        reading = wakfu_build_file.read(json.dumps(wakfu_build_file.export_build(char)))
        self.assertEqual(([], []), (reading.problems, reading.warnings))
        set_minimal_solution(char, reading.solution)
        return char

    def spread(self, worn):
        found = []
        for position, ident in worn.items():
            item = self.structure.get_item_by_id(ident)
            for index in wakfu_enchant._spread_indexes(self.structure, item):
                stat, value, count = item.element_spread[index]
                found.append((position, ident, self.structure.get_stat_by_id(stat).key, value,
                              tuple('dmg_%s_percent' % one for one in ELEMENTS[:count])))
        return tuple(found)

    def gains(self, read, key=MASTERY):
        return read(self.dofus).get(key, 0) - read(self.plain).get(key, 0)

    def test_the_sheet_the_fight_the_enchantment_and_the_spells_page_gain_the_level(self):
        def of_set(name):
            return lambda char: getattr(wakfu_solution.read(char), name)

        def enchantment(char):
            snap = wakfu_enchant.stored_result(char)
            return wakfu_enchant.read(self.structure, snap,
                                      wakfu_enchant.solver_choices(snap)).totals

        def spells(char):
            solution = wakfu_solution.read(char)
            return sheet_totals(solution, solution.class_id)

        def rules(char):
            worn = {position: self.structure.get_item_by_id(ident) for position, ident
                    in wakfu_solution.read(char).item_per_slot.items()}
            return wakfu_legality._gear_totals(self.structure, LEVEL, worn.values(), {})

        for name, read in (('sheet', of_set('sheet_totals')), ('fight', of_set('totals')),
                           ('enchantment', enchantment), ('spells page', spells),
                           ('rules', rules)):
            with self.subTest(read=name):
                self.assertEqual(LEVEL, self.gains(read))

    def test_the_result_page_and_the_comparison_gain_the_level_in_each_element(self):
        def shown(char):
            page = wakfu_solution_page.build(self.structure, wakfu_solution.read(char), 'en')
            return {one['key']: one['fight'] for group in page['stat_groups']
                    for one in group['rows']}

        response = self.client.get('/wakfu/compare_sets/%d/%d' % (self.plain.pk, self.dofus.pk))
        self.assertEqual(200, response.status_code)
        compared = {next(cell['key'] for cell in one['cells'] if cell): one['fight_difference']
                    for group in response.context['stat_groups'] for one in group['rows']}
        for element in ELEMENTS:
            key = 'dmg_%s_percent' % element
            with self.subTest(element=element):
                self.assertEqual(LEVEL, self.gains(shown, key))
                self.assertEqual(LEVEL, compared[key])

    def test_the_best_turn_reads_the_level_once(self):
        solution = wakfu_solution.read(self.dofus)
        plain = wakfu_solution.read(self.plain)
        self.assertGreater(solution.turn_damage, plain.turn_damage)
        totals = dict(solution.totals)
        totals[MASTERY] = plain.totals.get(MASTERY, 0) + LEVEL
        choices = wakfu_build_options.read(self.dofus)
        _model, turn = wakfu_build_file._turn(self.structure, LEVEL, choices, totals)
        self.assertAlmostEqual(turn.damage, solution.turn_damage, places=6)
