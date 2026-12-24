# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a build stored under an id the catalogue has since changed is read under the current one."""
import pickle

from django.test import TestCase

from chardata.lock_forbid import (get_all_exclusions_ids, get_inclusions_dict, get_stat_overrides,
                                  remove_items_from_exclusions)
from chardata.models import Char
from fashionistapulp.structure import get_structure, set_current_game_version


class ARenumberedPieceIsStillThePieceTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.structure = get_structure('dofus3')
        moved = [(old, new) for old, new in self.structure.legacy_item_ids.items()
                 if self.structure.current_item_id(old) == new != old]
        self.assertGreater(len(moved), 1, 'no renumbered piece to read')
        (self.old, self.new), (self.other_old, self.other_new) = moved[:2]
        self.vit = self.structure.get_stat_by_key('vit').id
        self.wis = self.structure.get_stat_by_key('wis').id

    def build(self, **blobs):
        char = Char(char_class='Iop', level=200, game_version='dofus3', name='Old', char_name='Old',
                    link_shared=False)
        for field, value in blobs.items():
            setattr(char, field, pickle.dumps(value))
        char.save()
        return char

    def test_a_lock_is_read_under_the_current_id(self):
        char = self.build(inclusions={'pet': self.old})
        self.assertEqual({'pet': self.new}, get_inclusions_dict(char))

    def test_a_ban_is_read_once_under_the_current_id_and_can_be_lifted(self):
        char = self.build(exclusions=[self.old, self.other_new, self.other_old])
        self.assertEqual([self.new, self.other_new], get_all_exclusions_ids(char))
        remove_items_from_exclusions(char, [self.new])
        self.assertEqual([self.other_new], get_all_exclusions_ids(char))

    def test_rolls_are_read_under_the_current_id_and_the_later_roll_wins(self):
        char = self.build(stat_overrides={self.new: {self.vit: 50},
                                          self.old: {self.vit: 10, self.wis: 4}})
        self.assertEqual({self.new: {self.vit: 50, self.wis: 4}}, get_stat_overrides(char))
