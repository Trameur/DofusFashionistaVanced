# -*- coding: utf-8 -*-
"""A ring locked on one slot and met as its other version still leaves the other ring slot free."""
from django.test import SimpleTestCase

from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure


class ALockedRingMetAsItsOtherVersionLeavesTheOtherSlotFree(SimpleTestCase):

    def setUp(self):
        self.structure = get_structure()
        rings = [item for item in self.structure.get_items_list()
                 if self.structure.get_type_name_by_id(item.type) == 'Ring']
        self.locked, self.met = next(
            (ring.id, other.id) for ring in rings
            for other in self.structure.get_items_by_or_id(ring.id)
            if other is not None and other.id != ring.id)
        self.second = next(ring.id for ring in rings
                           if ring.id not in (self.locked, self.met))

    def test_both_rings_get_a_slot(self):
        result = ModelResultMinimal.from_item_id_list(
            [self.met, self.second], {'locked_equips': {'ring1': self.locked}}, {})

        self.assertEqual(result.item_per_slot.get('ring1'), self.met)
        self.assertEqual(result.item_per_slot.get('ring2'), self.second)
