# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase
from django.utils import timezone

from chardata import long_search
from chardata.models import InventoryItem, LongSearch
from chardata.tests_a_search_older_than_the_solver_rules_is_not_trusted_where_they_bite import (
    _OldSearch,
)
from chardata.tests_a_search_stopped_on_time_can_go_on import _StoppedModel, _outcome


class ContinuedInventoryTests(_OldSearch, TestCase):
    def stopped(self):
        char = self.owning(2)
        self.solve(char, _outcome(self.hat, 100.0, 125.0))
        return self.aged(char, {'ring1': self.ring})

    def remove_copy(self):
        InventoryItem.objects.filter(item_id=self.ring).first().delete()

    def test_the_worker_drops_the_second_ring_and_reports_the_change(self):
        char = self.stopped()
        before = bytes(char.minimal_solution)
        now = timezone.now()
        LongSearch.objects.create(char=char, visitor='ring', kind=long_search.CONTINUE,
                                  level='standard', scale=1, created=now, seen=now)
        long_search.hold_lease('rings')
        job = long_search.claim_next()
        rings = self.twice()

        class TwoRings(_StoppedModel):
            def get_result_minimal(self):
                result = super().get_result_minimal()
                result.item_per_slot.update(rings)
                return result

        model = TwoRings([_outcome(self.hat, 110.0, 120.0, start=100.0)], during=self.remove_copy)
        with self.solver(model):
            long_search.run(job)
        job.refresh_from_db()
        char.refresh_from_db()
        self.assertEqual(1, len(model.inputs))
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.assertEqual(before, bytes(char.minimal_solution))

    def test_an_immediate_continuation_reports_a_dropped_write_too(self):
        char = self.stopped()
        before = bytes(char.minimal_solution)
        _, response = self.search_on(char, _outcome(self.other_hat, 110.0, start=100.0),
                                     during=self.remove_copy)
        self.assertEqual(LongSearch.CHANGED, response.context['state'])
        self.assertEqual(before, bytes(char.minimal_solution))
