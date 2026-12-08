# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A class's range weight counts the far damage the range stat lengthens, and all far damage where the reference does not say."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import class_reach


def _entry(name, reach, modifiable=None):
    entry = {'name': {'en': name}, 'range': [[1, reach]]}
    if modifiable is not None:
        entry['modifiable_range'] = [modifiable]
    return entry


TURNS = {'str': (None, {6: [('Fixed', 300.0), ('Boosted', 100.0), ('Close', 100.0)]})}


class RangeCountsOnlyDamageTheRangeStatLengthensTests(SimpleTestCase):

    def shares(self, entries):
        with mock.patch.object(class_reach, 'get_spell_reference', return_value={'Nobody': entries}), \
                mock.patch.object(class_reach, 'element_turns', return_value=TURNS), \
                mock.patch.object(class_reach, 'gear_line', return_value=None):
            return class_reach.reach_shares('dofus3', 'Nobody')

    def test_a_fixed_range_far_spell_adds_no_range_weight(self):
        shares = self.shares([_entry('Fixed', 6, False), _entry('Boosted', 6, True), _entry('Close', 1, False)])
        self.assertEqual({'meleeness': 0.2, 'range_importance': 0.2}, shares)

    def test_a_reference_without_the_flag_counts_every_far_spell(self):
        shares = self.shares([_entry('Fixed', 6), _entry('Boosted', 6), _entry('Close', 1)])
        self.assertEqual({'meleeness': 0.2, 'range_importance': 0.8}, shares)
