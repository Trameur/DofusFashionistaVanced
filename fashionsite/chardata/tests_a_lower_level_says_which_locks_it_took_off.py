# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A level or a class that cannot wear a locked piece takes the lock off, and the answer names the piece."""
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks, slot_fields
from fashionistapulp.structure import get_structure


class LocksTakenOffTests(_Locks):

    def high_piece(self, char, slot):
        low = set()
        while True:
            item = self.wearable(char, slot, skip=low)
            if item.level > 60:
                return item
            low.add(item.id)

    def test_the_answer_names_each_piece_and_its_level(self):
        for version in ('dofus3', 'retro', 'touch'):
            with self.subTest(version=version):
                char = self.create(version)
                hat, amulet = self.high_piece(char, 'hat'), self.high_piece(char, 'amulet')
                kept = self.save(char, slot_fields({'hat': hat.id, 'amulet': amulet.id})).json()['locks']
                self.assertEqual({}, kept['notes'])
                notes = self.save(char, [], level=50).json()['locks']['notes']
                self.assertEqual({'hat', 'amulet'}, set(notes))
                for slot, item in (('hat', hat), ('amulet', amulet)):
                    self.assertFalse(notes[slot]['locked'])
                    self.assertIn(get_structure(version).get_item_name_in_language(item, 'en'), notes[slot]['text'])
                    self.assertIn(str(item.level), notes[slot]['text'])
                self.assertEqual({}, {slot: item for slot, item in self.locks(char).items() if item != ''})
                self.assertEqual({}, self.save(char, [], level=50).json()['locks']['notes'])

    def test_a_slot_filled_again_in_the_same_save_has_no_such_note(self):
        char = self.create('dofus3')
        self.save(char, slot_fields({'hat': self.high_piece(char, 'hat').id}))
        low = next(item for item in get_structure('dofus3').get_unique_items_by_type_and_level('Hat', 40)
                   if not item.removed and not getattr(item, 'classes', ()))
        answer = self.save(char, slot_fields({'hat': low.id}), level=50).json()['locks']
        self.assertEqual(low.id, answer['pieces']['hat']['id'])
        self.assertEqual({}, answer['notes'])
