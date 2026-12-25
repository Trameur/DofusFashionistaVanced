# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A queued search for the closest set keeps the failure it was asked for only while the build is the one that failed."""

import json
import pickle
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from chardata import long_search
from chardata.closest_set import current_input
from chardata.models import Char, LongSearch
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    ASKED_VITALITY, _Clock, _ElasticModel)
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    _LimitModel, _LongMixin)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import _found_runs


class AClosestSearchLeftWaitingAnswersTheBuildAsItIsNowTests(_LongMixin, TestCase):

    def closest_job(self, char):
        """The job the failure page queues for a build proved impossible."""
        clock = _Clock()
        with self.solving(_LimitModel(clock, 3, 'Infeasible'), _ElasticModel(clock, [], [])), \
                mock.patch('chardata.fashion_action._closest_solve', return_value={'state': 'no_time'}):
            self.ask(char, 'standard')
            long_search.run(long_search.claim_next())
        self.client.get('/longsearch/%d/result/' % char.pk)
        self.client.post('/closestset/%d/' % char.pk)
        job = LongSearch.objects.filter(char=char).latest('id')
        self.assertEqual('closest', job.kind)
        return job

    def ran(self, job, char):
        clock = _Clock()
        long_search.claim_next()
        self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                   _ElasticModel(clock, _found_runs(1), [self.hat.id]))
        char.refresh_from_db()
        return job.state

    def test_new_minimums_are_solved_and_not_called_impossible(self):
        char = self.build()
        job = self.closest_job(char)
        Char.objects.filter(pk=char.pk).update(
            minimum_stats=pickle.dumps({'Vitality': ASKED_VITALITY - 1}))
        self.assertEqual(LongSearch.FOUND, self.ran(job, char))
        self.assertTrue(char.minimal_solution)

    def test_the_same_build_keeps_its_failure(self):
        char = self.build()
        job = self.closest_job(char)
        self.assertEqual(LongSearch.NO_SET, self.ran(job, char))
        self.assertEqual('proof', json.loads(job.failure)['cause'])

    def test_a_job_queued_before_the_mark_is_solved_again(self):
        char = self.build()
        now = timezone.now()
        job = LongSearch.objects.create(char=char, level='standard', scale=1, visitor='x', kind='closest',
                                        created=now, seen=now, args=json.dumps({'cause': 'proof'}))
        self.assertEqual(LongSearch.FOUND, self.ran(job, char))

    def test_the_mark_follows_the_settings_and_the_item_data(self):
        from chardata.closest_set import input_mark
        char = self.build()
        asked = current_input(long_search._stand_in(char), char)
        mark = input_mark(char, asked)
        self.assertEqual(mark, input_mark(char, asked))
        with mock.patch('chardata.closest_set.current_data_version', return_value='other'):
            self.assertNotEqual(mark, input_mark(char, asked))
