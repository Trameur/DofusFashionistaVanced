# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A ring found by a build that keeps its first ring slot empty goes to the second one."""

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece
from chardata.solver_guard import pulp_solver_required
from fashionistapulp.modelresult import ModelResultMinimal


@pulp_solver_required
class ASlotKeptEmptyIsNotFilledTests(BetaModelTestCase):

    def test_the_ring_goes_to_the_slot_left_open(self):
        ring = piece('Ring', {'vit': 10})
        for kept, open_slot in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(kept=kept):
                asked = build_input({'vit': 1})
                asked.empty_slot_types = (kept,)
                result = self.solve(SmallModel([ring, piece('Hat', {'vit': 1})]), asked)
                self.assertEqual((None, ring.id),
                                 (result.item_per_slot.get(kept), result.item_per_slot.get(open_slot)))

    def test_the_stored_input_stays_the_same(self):
        asked = build_input({'vit': 1})
        self.assertNotIn('empty_slots', asked.get_old_input())
        asked.empty_slot_types = ('ring1',)
        ring = piece('Ring', {'vit': 10})
        minimal = ModelResultMinimal.from_item_id_list([ring.id], asked.get_old_input(), {})
        self.assertNotIn('empty_slots', minimal.input)
