from django.test import TestCase

from chardata import long_search
from chardata.models import LongSearch
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _StoppedModel, _outcome
from chardata.tests_every_search_runs_in_the_background_and_standard_never_waits_behind_max import (
    STANDARD_LANE)


class QueuedContinuationTests(_FlowMixin, TestCase):

    def test_the_worker_starts_from_the_saved_hat_and_stores_the_better_one(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1010.0))
        self.assertEqual(self.hat, self.minimal(char).item_per_slot['hat'])
        long_search.hold_lease('any')
        long_search.hold_lease('standard', STANDARD_LANE)
        posted = self.client.post('/continuesearch/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        job = long_search.claim_next(STANDARD_LANE)
        self.assertEqual((char.pk, long_search.CONTINUE), (job.char_id, job.kind))
        model = _StoppedModel([_outcome(self.other_hat, 1005.0, 1010.0, start=1000.0)])
        with self.solver(model):
            long_search.run(job)
        self.assertEqual([{'x_%d' % self.hat: 1.0}], model.warm_starts)
        job.refresh_from_db()
        char.refresh_from_db()
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual(self.other_hat, self.minimal(char).item_per_slot['hat'])
        landed = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertEqual('/solution/%d/' % char.pk, landed.url.partition('?')[0])
