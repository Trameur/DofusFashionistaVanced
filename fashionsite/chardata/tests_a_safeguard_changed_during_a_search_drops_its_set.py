# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set searched under another safeguard than the build's own now is dropped, in the request as in the worker."""
import pickle

from django.test import TestCase
from django.utils import timezone

from chardata import long_search
from chardata.models import Char, LongSearch
from chardata.options import get_options
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _StoppedModel, _outcome


class ASafeguardChangedDuringASearchDropsItsSetTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def model(self, char, **meanwhile):
        options = dict(get_options(char), **meanwhile)
        return _StoppedModel([_outcome(self.hat, 1000.0, proven=True)] * 4, during=lambda: (
            Char.objects.filter(pk=char.pk).update(options=pickle.dumps(options))))

    def in_the_request(self, char, model):
        with self.solver(model):
            response = self.client.get('/dofus2/fashion/%d/' % char.pk)
        char.refresh_from_db()
        return response.status_code

    def in_the_worker(self, char, model):
        long_search.hold_lease('w')
        now = timezone.now()
        LongSearch.objects.create(char=char, level='standard', scale=1, visitor='x', kind='solve',
                                  created=now, seen=now)
        job = long_search.claim_next()
        with self.solver(model):
            long_search.run(job)
        job.refresh_from_db()
        char.refresh_from_db()
        return job.state

    def test_the_set_is_dropped(self):
        for solve, dropped in ((self.in_the_request, 200), (self.in_the_worker, LongSearch.CHANGED)):
            with self.subTest(solve=solve.__name__):
                char = self.build('damage')
                self.assertEqual(dropped, solve(char, self.model(char, guard_pct=0)))
                self.assertFalse(char.minimal_solution)

    def test_the_same_safeguard_keeps_it(self):
        for solve, kept in ((self.in_the_request, 302), (self.in_the_worker, LongSearch.FOUND)):
            with self.subTest(solve=solve.__name__):
                char = self.build('damage')
                self.assertEqual(kept, solve(char, self.model(char)))
                self.assertTrue(char.minimal_solution)
