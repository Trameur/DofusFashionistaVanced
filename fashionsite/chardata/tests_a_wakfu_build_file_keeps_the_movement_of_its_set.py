# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import json

from chardata import wakfu_build_file, wakfu_build_options, wakfu_page_turn, wakfu_search
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import IOP, LEVEL, ResultPageCase, make_char
from fashionistapulp.structure import get_structure


class AWakfuBuildFileKeepsTheMovementOfItsSetTests(ResultPageCase):

    def wear(self, movement):
        wakfu_build_options.change(self.char, movement=movement)
        structure = get_structure('wakfu')
        belt = next(one for one in structure.get_available_items_list()
                    if one.level <= LEVEL and not getattr(one, 'element_spread', None)
                    and not getattr(one, 'criteria', None)
                    and (one.type, 'BELT') in structure.get_type_positions())
        made = wakfu_build_file.solution_of(structure, self.choices(), {
            'level': LEVEL, 'class_id': IOP, 'preset': 'damage_melee_single',
            'elements': ('fire',), 'battleground': False, 'movement': movement,
            'worn': {'BELT': belt.id}, 'levels': {}, 'runes': {},
            'sublimations': {}, 'specials': {}, 'aptitudes': {}, 'passives': (), 'spread': {}})
        self.assertEqual(movement, made.movement)
        made.key = wakfu_search.key_now(self.char)
        set_minimal_solution(self.char, made)
        return made

    def file(self):
        return wakfu_build_file.export_build(self.char)

    def test_the_set_keeps_its_movement_when_the_setup_changed_since(self):
        for before, since in ((None, 0.5), (0.5, None), (0.5, 0.25)):
            with self.subTest(before=before, since=since):
                made = self.wear(before)
                wakfu_build_options.change(self.char, movement=since)
                read = wakfu_build_file.read(json.dumps(self.file()))
                self.assertEqual((before, since), (read.solution.movement, read.choices.movement))
                self.assertFalse(read.current)
                self.assertEqual(made.turn_damage, read.solution.turn_damage)
                self.assertEqual(*(wakfu_page_turn.turn_of_set(one).turn.settings['mp']
                                   for one in (made, read.solution)))
                copied = make_char(self.owner)
                wakfu_build_file.write(copied, read)
                self.assertEqual(before, wakfu_build_file.wakfu_solution.read(copied).movement)

    def test_a_set_of_the_same_movement_stays_current(self):
        self.wear(0.5)
        self.assertTrue(wakfu_build_file.read(json.dumps(self.file())).current)

    def test_an_older_file_takes_the_movement_of_its_choices(self):
        self.wear(0.5)
        older = self.file()
        older['set'].pop('movement', None)
        read = wakfu_build_file.read(json.dumps(older))
        self.assertEqual(0.5, read.solution.movement)
        self.assertTrue(read.current)

    def test_a_movement_that_is_no_share_is_refused(self):
        self.wear(None)
        wrong = self.file()
        wrong['set']['movement'] = 7
        with self.assertRaises(wakfu_build_file.BadField) as refused:
            wakfu_build_file.read(json.dumps(wrong))
        self.assertEqual('set.movement', refused.exception.detail)
