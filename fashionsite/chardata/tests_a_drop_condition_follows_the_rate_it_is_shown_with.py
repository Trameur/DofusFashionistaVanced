# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""When a monster lists one item twice, the best rate keeps its own condition."""
from pathlib import Path
import tempfile
from unittest import TestCase

from chardata.tests_a_drop_rate_reads_every_grade_the_client_lists import _dataset


def _drop(rate, condition=''):
    return {'objectId': 34890, 'criterions': condition, 'percentDropsForGrades': {'Array': [rate]}}


class DropConditionTests(TestCase):

    def shown(self, *drops):
        with tempfile.TemporaryDirectory() as folder:
            entry, = _dataset(Path(folder), list(drops))['34890']
        return max(entry['rates']), entry['conditions']

    def both_orders(self, one, other):
        self.assertEqual(self.shown(one, other), self.shown(other, one))
        return self.shown(one, other)

    def test_the_best_rate_keeps_its_condition_beside_a_free_lower_rate(self):
        self.assertEqual((20, 'Qo=1'), self.both_orders(_drop(5), _drop(20, 'Qo=1')))

    def test_a_free_best_rate_has_no_condition(self):
        self.assertEqual((20, None), self.both_orders(_drop(5, 'Qo=1'), _drop(20)))

    def test_the_condition_of_a_lower_rate_is_left_out(self):
        self.assertEqual((20, 'Qo=2'), self.both_orders(_drop(5, 'Qo=1'), _drop(20, 'Qo=2')))

    def test_equal_rates_need_no_condition_when_one_is_free(self):
        self.assertEqual((20, None), self.both_orders(_drop(20), _drop(20, 'Qo=1')))
