import pickle
from unittest.mock import patch

from django.test import TestCase

from chardata import long_search
from chardata.char_blobs import read_char_blob
from chardata.models import Char, LongSearch
from chardata.stats_weights import get_stats_weights
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    _LimitModel, _LongMixin)


class LegacyWeightsTests(_LongMixin, TestCase):
    def test_filling_a_missing_weight_cannot_undo_an_edit_after_the_worker_read_the_build(self):
        char = self.build()
        self.queue(char, 'high')
        weights = get_stats_weights(char, persist=False)
        weights['vit'] = 7
        legacy = dict(weights)
        del legacy['perspedam']
        Char.objects.filter(pk=char.pk).update(stats_weight=pickle.dumps(legacy))
        job = long_search.claim_next()
        solve = long_search._solve

        def edit_then_solve(*args):
            weights['vit'] = 173
            Char.objects.filter(pk=char.pk).update(stats_weight=pickle.dumps(weights))
            return solve(*args)

        clock = _Clock()
        with patch.object(long_search, '_solve', side_effect=edit_then_solve):
            self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                       _ElasticModel(clock, [], [self.hat.id]))
        char.refresh_from_db()
        self.assertEqual(weights, read_char_blob(char.stats_weight, {}, 'stats_weight', char))
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.assertFalse(char.minimal_solution)
