import pickle

from django.test import TestCase

from chardata.models import Char
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    _HookModel, _LongMixin)
from fashionistapulp.modelresult import ModelResultMinimal


class DeletionDuringASolveTests(_LongMixin, TestCase):

    def test_the_result_is_refused_and_the_deleted_row_keeps_its_exact_solution(self):
        self.no_worker()
        char = self.build()
        before = pickle.dumps(ModelResultMinimal({'hat': self.hat.id}, {'origin': 'generated'}, {}))
        Char.objects.filter(pk=char.pk).update(minimal_solution=before)
        clock = _Clock()
        model = _HookModel(clock, 3, 'Optimal', [self.hat.id],
                           lambda: Char.objects.filter(pk=char.pk).update(deleted=True))
        with self.solving(model, _ElasticModel(clock, [], [self.hat.id])):
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(404, response.status_code)
        char.refresh_from_db()
        self.assertTrue(char.deleted)
        self.assertEqual(before, bytes(char.minimal_solution))
