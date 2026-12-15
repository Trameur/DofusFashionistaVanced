# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The closest set a failure page shows and keeps carries the exos its solve placed, on the pieces that hold them, through the session's JSON; an entry without them reads as before."""

import json

from chardata.closest_set import closest_minimal
from chardata.dracorune_fixtures import NOT_ASKED, BetaModelTestCase, SmallModel, piece
from chardata.fashion_action import _closest_found
from chardata.transcendence_fixtures import exo_input, plain_piece


def through_the_session(entry):
    return json.loads(json.dumps({name: value for name, value in entry.items()
                                  if name != 'minimal'}))


class TheClosestSetKeepsTheExosItsSolvePlacedTests(BetaModelTestCase):

    def model_input(self):
        return exo_input({'ap': 1000, 'vit': 1}, NOT_ASKED, ap_exo=True)

    def test_the_closest_set_wears_the_exo_where_the_solve_placed_it(self):
        hat, cloak = piece('Hat', {'ap': 1}), piece('Cloak', {})
        model = SmallModel([hat, cloak])
        solved = self.solve(model, self.model_input())
        self.assertEqual({'cloak': (cloak.id, 'ap')}, solved.placed_exos)
        entry = through_the_session(_closest_found(model, []))
        self.assertEqual(solved.placed_exos,
                         closest_minimal(entry, self.model_input()).placed_exos)

    def test_a_placed_exo_follows_its_ring_to_the_slot_that_holds_it(self):
        first, second = plain_piece('Ring', {}, 0), plain_piece('Ring', {}, 1)
        for items in ([first.id, second.id], [second.id, first.id]):
            with self.subTest(items=items):
                entry = through_the_session({'items': items, 'stats': {},
                                             'placed_exos': [[second.id, 'ap']]})
                minimal = closest_minimal(entry, self.model_input())
                (slot,) = [slot for slot, item_id in minimal.item_per_slot.items()
                           if item_id == second.id]
                self.assertEqual({slot: (second.id, 'ap')}, minimal.placed_exos)

    def test_a_solve_that_placed_none_keeps_an_empty_placement(self):
        entry = through_the_session({'items': [piece('Hat', {}).id], 'stats': {},
                                     'placed_exos': []})
        self.assertEqual({}, closest_minimal(entry, self.model_input()).placed_exos)

    def test_an_entry_without_the_placement_reads_as_before(self):
        for placed in (None, 'unreadable', [['x']]):
            with self.subTest(placed=placed):
                entry = {'items': [piece('Hat', {}).id], 'stats': {}}
                if placed is not None:
                    entry['placed_exos'] = placed
                minimal = closest_minimal(entry, self.model_input())
                self.assertEqual(None if placed in (None, 'unreadable') else {},
                                 minimal.placed_exos)
