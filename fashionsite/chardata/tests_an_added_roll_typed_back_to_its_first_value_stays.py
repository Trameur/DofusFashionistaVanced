# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A stat added to a piece keeps its line when its first value is typed again."""

from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import (
    HARNESS, HAT, RANGE, exos, script)


@skipIf(NODE is None, 'node is not installed')
class AnAddedRollTypedBackStaysTests(SimpleTestCase):

    def saved(self, added):
        page = script().replace("name_one: 'Range'}", "name_one: 'Range', isAdded: %s}" % added)
        found = run_node(HARNESS, page, {
            'options': {}, 'caps': {}, 'piece_exos': exos(), 'per_item': False, 'exo_points': None,
            'overrides': {str(HAT): {str(RANGE): -2}}, 'forged': [],
            'item_ids': {'hat': HAT}, 'pieces': {'hat': -2}, 'total': 1,
            'steps': [['hat', '-4'], ['hat', '-2']]})
        return [str(value) for value in found['saved']]

    def test_the_value_of_an_added_line_is_saved(self):
        self.assertEqual(['-4', '-2'], self.saved('true'))

    def test_the_own_value_of_the_piece_needs_no_save(self):
        self.assertEqual(['-4', ''], self.saved('false'))
