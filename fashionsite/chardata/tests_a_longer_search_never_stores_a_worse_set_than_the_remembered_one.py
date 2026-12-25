# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""High and Max store the remembered set when the longer search ends on a worse one, or on none."""
from django.test import TestCase

from chardata import long_search
from chardata.char_blobs import read_char_blob
from chardata.fashion_action import _model_input
from chardata.models import LongSearch
from chardata.stats_weights import get_stats_weights
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    TIME_LIMIT, _LongMixin, _Remembered)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import _SeededModel
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure


class _StoppedModel(_SeededModel):
    """Stops on time with its own set, worth objective."""

    def __init__(self, clock, objective, status, items):
        super().__init__(clock, 3, status, items)
        self.objective = objective

    def solution_is_proven(self):
        return False

    def get_search_state(self):
        return {'values': {}, 'objective': self.objective, 'bound': 900}


class ALongerSearchNeverStoresAWorseSetThanTheRememberedOneTests(_LongMixin, TestCase):

    def setUp(self):
        super().setUp()
        hats = get_structure(self.version).get_unique_items_by_type_and_level('Hat', 200)
        self.found = next(item.id for item in hats if item.id != self.hat.id)

    def hat_after(self, objective, status, items):
        """The hat stored once High searched past a remembered set worth 100."""
        char = self.build()
        self.queue(char, 'high')
        job = long_search.claim_next()
        pooled = _StoppedModel(_Clock(), objective, status, items)
        model_input = _model_input(long_search._stand_in(char), char, get_stats_weights(char))
        remembered = ModelResultMinimal.from_item_id_list(
            [self.hat.id], model_input.get_old_input(), pooled.get_stats())
        remembered.proven = False
        remembered.search = {'objective': 100, 'limit': TIME_LIMIT}
        with self.solving(pooled, _ElasticModel(pooled.clock, [], [self.hat.id]),
                          _Remembered(('Optimal', pooled.get_stats(), remembered))):
            long_search.run(job)
        job.refresh_from_db()
        self.assertEqual(LongSearch.FOUND, job.state)
        char.refresh_from_db()
        return read_char_blob(char.minimal_solution, None, 'minimal_solution').item_per_slot['hat']

    def test_a_worse_set_leaves_the_remembered_one(self):
        self.assertEqual(self.hat.id, self.hat_after(90, 'Optimal', [self.found]))

    def test_a_better_set_replaces_the_remembered_one(self):
        self.assertEqual(self.found, self.hat_after(110, 'Optimal', [self.found]))

    def test_no_set_leaves_the_remembered_one(self):
        self.assertEqual(self.hat.id, self.hat_after(None, 'Not Solved', []))
