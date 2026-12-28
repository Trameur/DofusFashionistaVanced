# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The point an exo option gave a saved set stays in its own column once the option is turned off."""

from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import (
    HARNESS, HAT, exos, script)


@skipIf(NODE is None, 'node is not installed')
class TheExoOfASavedSearchTests(SimpleTestCase):

    def test_the_total_keeps_the_point_of_the_saved_option(self):
        harness = HARNESS.replace('run(options.options, options.options,', 'run(options.options, options.now,')
        self.assertNotEqual(HARNESS, harness)
        seen = run_node(harness, script(), {
            'options': {'range_exo': True}, 'now': {'range_exo': False}, 'caps': {}, 'piece_exos': dict(exos(1), on_pieces=False), 'per_item': False, 'exo_points': None,
            'overrides': {}, 'forged': [],
            'item_ids': {'hat': HAT}, 'pieces': {'hat': -3}, 'total': 2, 'steps': [['hat', '-5']]})['seen']
        self.assertEqual([2, 0], [seen[0], seen[1]['total']])
