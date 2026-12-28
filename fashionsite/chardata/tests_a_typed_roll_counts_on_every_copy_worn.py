# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll typed on the build page moves the total once per copy of the piece worn."""

from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import (
    HARNESS, HAT, exos, script)


@skipIf(NODE is None, 'node is not installed')
class ATypedRollCountsOnEveryCopyTests(SimpleTestCase):

    def totals(self, item_ids, steps):
        seen = run_node(HARNESS, script(), {
            'options': {}, 'caps': {}, 'piece_exos': exos(), 'per_item': False, 'exo_points': None,
            'overrides': {}, 'forged': [],
            'item_ids': item_ids, 'pieces': {'ring1': -3, 'ring2': -3}, 'total': 1, 'steps': steps})['seen']
        return [seen[0]] + [step['total'] for step in seen[1:]]

    def test_two_copies_move_the_total_twice(self):
        steps = [['ring1', '-5'], ['ring2', '-3']]
        self.assertEqual([1, -3, 1], self.totals({'ring1': HAT, 'ring2': HAT}, steps))

    def test_two_different_rings_move_it_once(self):
        self.assertEqual([1, -1], self.totals({'ring1': HAT, 'ring2': HAT + 1}, [['ring1', '-5']]))
