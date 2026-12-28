# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Searches wait in one queue, High and Max run one at a time with a longer limit, and all land where a solve in the request lands."""
import io
import json
import os
import pickle
import shutil
import subprocess
import tempfile
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.db.models import F
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from chardata import fashion_action, long_search
from chardata.anon_projects import SESSION_KEY as ANON_KEY
from chardata.char_blobs import read_char_blob
from chardata.models import Char, LongSearch
from chardata.search_effort import EFFORT_STORAGE_KEY
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    ASKED_VITALITY, _Clock, _ElasticModel, _Memory)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import (
    _SeededModel, _StopMixin, _found_runs)
from fashionistapulp import lpproblem

TIME_LIMIT = lpproblem.TIME_LIMIT_SECONDS


class _LimitModel(_SeededModel):
    """Records the solver limit of each run."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limits = []

    def run(self, retries, seed=None):
        self.limits.append(lpproblem.SOLVER.timeLimit)
        super().run(retries, seed)


class _LongMixin(_StopMixin):

    def setUp(self):
        super().setUp()
        long_search.hold_lease('test-worker')

    def ask(self, char, level='max', client=None):
        """The /fashion/ answer for a device on level, then the start form posted."""
        client = client or self.client
        client.cookies[EFFORT_STORAGE_KEY] = level
        page = client.get('/fashion/%d/' % char.pk)
        if page.status_code != 200:
            return page, None
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page.content.decode('utf-8'))
        return page, client.post('/longsearch/%d/start/' % char.pk, {'level': level})

    def queue(self, char, level='max', client=None):
        with mock.patch('chardata.fashion_action.MEMORY', _Memory(None)):
            _page, posted = self.ask(char, level, client)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        return LongSearch.objects.filter(char=char).latest('id')

    def stop_beating(self):
        long_search.LongSearchLease.objects.update(
            beat=timezone.now() - timedelta(seconds=2 * long_search.DEAD_SECONDS + 1))

    def no_worker(self):
        """No lane beats: the solve runs in the request as before the queue."""
        long_search.LongSearchLease.objects.all().delete()

    def die(self, job):
        """The job's worker stops beating while it runs."""
        LongSearch.objects.filter(pk=job.pk).update(
            beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))

    def other(self, name):
        user = User.objects.create_user(name, '%s@test.local' % name, 'pw-%s-42' % name)
        client = Client()
        client.force_login(user)
        return user, client

    def solve(self, job, pooled, elastic, memory=None):
        memory = memory or _Memory(None)
        job.refresh_from_db()
        with self.solving(pooled, elastic, memory):
            long_search.run(job)
        job.refresh_from_db()
        return memory


class TheQueueRunsOneSearchAtATimeInOrderTests(_LongMixin, TestCase):

    def test_searches_wait_in_the_order_they_came_and_the_page_says_how_many_are_ahead(self):
        first = self.queue(self.build())
        user, client = self.other('second')
        second_char = self.build()
        second_char.owner = user
        second_char.save()
        second = self.queue(second_char, client=client)
        self.assertEqual((0, 1), (long_search.ahead_of(first), long_search.ahead_of(second)))
        self.assertEqual(first.pk, long_search.claim_next().pk)
        state = client.get('/longsearch/%d/state/' % second_char.pk).json()
        self.assertEqual(('queued', 1), (state['state'], state['ahead']))
        LongSearch.objects.filter(pk=first.pk).update(state=LongSearch.FOUND)
        self.assertEqual(second.pk, long_search.claim_next().pk)

    def test_only_one_worker_holds_the_queue_while_it_beats(self):
        self.assertFalse(long_search.hold_lease('one'))
        self.assertTrue(long_search.hold_lease('test-worker'))
        self.stop_beating()
        self.assertTrue(long_search.hold_lease('two'))
        self.assertFalse(long_search.hold_lease('test-worker'))

    def test_the_search_runs_with_the_longer_limit_and_puts_the_usual_one_back(self):
        job = self.queue(self.build(), 'high')
        self.assertEqual(2, job.scale)
        long_search.claim_next()
        clock = _Clock()
        pooled = _LimitModel(clock, 3, 'Optimal', [self.hat.id])
        self.solve(job, pooled, _ElasticModel(clock, [], [self.hat.id]))
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertTrue(pooled.limits)
        self.assertEqual({2 * lpproblem.TIME_LIMIT_SECONDS}, set(pooled.limits))
        self.assertEqual(lpproblem.TIME_LIMIT_SECONDS, lpproblem.SOLVER.timeLimit)


class ADeadSearchIsFailedAndCanBeRetriedTests(_LongMixin, TestCase):

    def test_a_running_search_without_a_beat_runs_again_once_then_fails_and_offers_to_try_again(self):
        char = self.build()
        job = self.queue(char)
        long_search.claim_next()
        self.die(job)
        self.assertEqual('queued', self.client.get('/longsearch/%d/state/' % char.pk).json()['state'])
        self.assertEqual(job.pk, long_search.claim_next().pk)
        self.die(job)
        self.assertEqual('failed', self.client.get('/longsearch/%d/state/' % char.pk).json()['state'])
        page = self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')
        self.assertIn('This search stopped before it ended. You can try again.', page)
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page)
        with mock.patch('chardata.fashion_action.MEMORY', _Memory(None)):
            again = self.client.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % char.pk, again.url)
        self.assertEqual(LongSearch.QUEUED, LongSearch.objects.filter(char=char).latest('id').state)

    def test_a_new_worker_runs_once_more_the_search_the_last_one_left_running_then_fails_it(self):
        char = self.build()
        job = self.queue(char)
        long_search.claim_next()
        again = long_search.claim_next()
        self.assertEqual((job.pk, 2), (again.pk, again.tries))
        self.assertIsNone(long_search.claim_next())
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)

    def test_without_a_live_worker_queued_searches_fail_and_new_ones_solve_in_the_request(self):
        char = self.build()
        job = self.queue(char)
        self.stop_beating()
        self.assertEqual('failed', self.client.get('/longsearch/%d/state/' % char.pk).json()['state'])
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])):
            posted = self.client.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/infeasible/%d/' % char.pk, posted.url)
        self.assertEqual([None], pooled.seeds)
        self.assertEqual(1, LongSearch.objects.count())

    def test_a_queued_search_nobody_waits_for_expires(self):
        job = self.queue(self.build())
        LongSearch.objects.filter(pk=job.pk).update(
            seen=timezone.now() - timedelta(seconds=long_search.UNSEEN_SECONDS + 1))
        self.assertIsNone(long_search.claim_next())
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)


class TheResultLandsWhereASolveLandsTests(_LongMixin, TestCase):

    def test_a_set_found_is_stored_on_the_build_and_remembered_like_a_solve(self):
        char = self.build()
        job = self.queue(char)
        long_search.claim_next()
        clock = _Clock()
        memory = self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                            _ElasticModel(clock, [], [self.hat.id]))
        self.assertEqual(LongSearch.FOUND, job.state)
        char.refresh_from_db()
        self.assertIsNotNone(char.minimal_solution)
        self.assertTrue(memory.stored)
        self.assertEqual('Optimal', memory.stored[0][0])
        state = self.client.get('/longsearch/%d/state/' % char.pk).json()
        self.assertEqual('done', state['state'])
        landed = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertEqual('/solution/%d/' % char.pk, landed.url[:len('/solution/%d/' % char.pk)])

    def test_a_guest_build_is_solved_for_its_session(self):
        char = self.build()
        job = self.queue(char)
        Char.objects.filter(pk=char.pk).update(owner=None)
        long_search.claim_next()
        clock = _Clock()
        self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                   _ElasticModel(clock, [], [self.hat.id]))
        self.assertEqual(LongSearch.FOUND, job.state)

    def test_no_set_lands_on_the_failure_page_with_its_closest_set(self):
        char = self.build()
        job = self.queue(char)
        long_search.claim_next()
        clock = _Clock()
        self.solve(job, _LimitModel(clock, 300), _ElasticModel(clock, _found_runs(1),
                                                               [self.hat.id]))
        self.assertEqual(LongSearch.NO_SET, job.state)
        self.assertEqual('found', json.loads(job.failure)['state'])
        landed = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertEqual('/infeasible/%d/' % char.pk, landed.url)
        self.assertEqual('time', self.entry(char)['cause'])
        page = self.page(char)
        self.assertIn('ran out of time after %d seconds' % self.entry(char)['seconds'], page)
        self.assertIn('action="/keepclosest/%d/"' % char.pk, page)


class StandardSearchesGoToTheQueueTests(_LongMixin, TestCase):

    def test_no_cookie_and_standard_queue_a_standard_search_and_solve_nothing_in_the_request(self):
        for level in (None, 'standard', 'flash'):
            with self.subTest(level=level):
                char = self.build()
                if level is not None:
                    self.client.cookies[EFFORT_STORAGE_KEY] = level
                response, pooled, _elastic = self.stop(char)
                self.assertEqual('/longsearch/%d/wait/' % char.pk, response.url)
                self.assertEqual([], pooled.seeds)
                job = LongSearch.objects.get(char=char)
                self.assertEqual(('standard', 1, LongSearch.QUEUED),
                                 (job.level, job.scale, job.state))

    def test_without_a_worker_standard_solves_in_the_request(self):
        self.no_worker()
        char = self.build()
        response, pooled, _elastic = self.stop(char)
        self.assertEqual('/infeasible/%d/' % char.pk, response.url)
        self.assertEqual([None], pooled.seeds)
        self.assertFalse(LongSearch.objects.exists())

    def test_a_remembered_answer_comes_at_once_at_max(self):
        char = self.build()
        # No minimum: a proof needs no closest set, so the memory answers it all
        Char.objects.filter(pk=char.pk).update(minimum_stats=pickle.dumps({}))
        char.refresh_from_db()
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        clock = _Clock()
        with self.solving(_SeededModel(clock), _ElasticModel(clock, _found_runs(1), [self.hat.id]),
                          _Memory('Infeasible')) as borrowed:
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual('/infeasible/%d/' % char.pk, response.url)
        self.assertEqual(0, borrowed.call_count)
        self.assertFalse(LongSearch.objects.exists())


class PollingShowsNothingPrivateTests(_LongMixin, TestCase):

    def test_the_state_carries_progress_only(self):
        char = self.build()
        self.queue(char)
        state = self.client.get('/longsearch/%d/state/' % char.pk)
        self.assertEqual('no-store', state['Cache-Control'])
        self.assertEqual({'state', 'ahead', 'elapsed', 'budget'}, set(state.json()))

    def test_another_visitor_reads_nothing(self):
        char = self.build()
        self.queue(char)
        _user, client = self.other('stranger')
        for path in ('state', 'wait', 'result'):
            with self.subTest(path=path):
                self.assertEqual(403, client.get('/longsearch/%d/%s/' % (char.pk, path)).status_code)
        self.assertIn(Client().get('/longsearch/%d/state/' % char.pk).status_code, (403, 404))

    def test_starting_needs_a_post_with_its_token(self):
        char = self.build()
        self.assertEqual(405, self.client.get('/longsearch/%d/start/' % char.pk).status_code)
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.owner)
        refused = guarded.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual(403, refused.status_code)
        self.assertFalse(LongSearch.objects.exists())


class TheGuardKeepsOneSearchPerVisitorTests(_LongMixin, TestCase):

    def test_a_second_long_search_of_the_same_visitor_runs_as_standard(self):
        self.queue(self.build())
        second = self.build()
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])):
            posted = self.client.post('/longsearch/%d/start/' % second.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % second.pk, posted.url)
        self.assertEqual([], pooled.seeds)
        self.assertEqual(1, LongSearch.objects.get(char=second).scale)

    def test_the_same_build_goes_back_to_its_search(self):
        char = self.build()
        job = self.queue(char)
        with mock.patch('chardata.fashion_action.MEMORY', _Memory(None)):
            again = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, again.url)
        self.assertEqual([job.pk], list(LongSearch.objects.values_list('pk', flat=True)))

    def test_past_the_daily_ceiling_the_search_runs_as_standard(self):
        char = self.build()
        now = timezone.now()
        LongSearch.objects.bulk_create([
            LongSearch(char=char, level='max', scale=4, visitor='user:%s' % self.owner.pk,
                       state=LongSearch.FOUND, created=now, seen=now)
            for _ in range(long_search.DAILY_PER_VISITOR)])
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])):
            posted = self.client.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        self.assertEqual(1, LongSearch.objects.filter(scale=1).count())
        self.assertEqual(long_search.DAILY_PER_VISITOR + 1, LongSearch.objects.count())


class _HookModel(_LimitModel):
    """A limit-recording model that lets the test change the database while the solve runs."""

    def __init__(self, clock, seconds, status, items, during):
        super().__init__(clock, seconds, status, items)
        self.during = during

    def run(self, retries, seed=None):
        self.during()
        super().run(retries, seed)


class _Remembered(object):
    """A solution memory holding one remembered solve, recording what is kept and written over."""

    def __init__(self, remembered):
        self.remembered = remembered
        self.kept = []
        self.put_back = []

    def get(self, model_input):
        return self.remembered

    def put(self, model_input, result_tuple):
        self.put_back.append(result_tuple)

    def keep_better(self, model_input, result_tuple, create):
        self.kept.append(result_tuple)


def _short_set(**facts):
    """A remembered set the usual solve found without proving it."""
    return SimpleNamespace(**dict({'proven': False, 'search': {'objective': 10, 'limit': 90}},
                                  **facts))


class AnEditDuringTheSearchIsNeverRevertedTests(_LongMixin, TestCase):

    def run_with(self, char, during):
        job = self.queue(char)
        long_search.claim_next()
        clock = _Clock()
        self.solve(job, _HookModel(clock, 3, 'Optimal', [self.hat.id], during),
                   _ElasticModel(clock, [], [self.hat.id]))
        char.refresh_from_db()
        return job

    def test_a_rename_during_the_search_survives_and_the_set_is_stored(self):
        char = self.build()
        before = bytes(char.minimal_solution or b'')
        job = self.run_with(char, lambda: Char.objects.filter(pk=char.pk).update(
            char_name='Renamed meanwhile'))
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual('Renamed meanwhile', char.char_name)
        self.assertNotEqual(before, bytes(char.minimal_solution or b''))

    def test_new_minimums_during_the_search_are_kept_and_its_set_is_dropped(self):
        char = self.build()
        before = bytes(char.minimal_solution or b'')
        changed = dict(read_char_blob(char.minimum_stats, {}, 'minimum_stats', char),
                       Vitality=ASKED_VITALITY + 1)
        job = self.run_with(char, lambda: Char.objects.filter(pk=char.pk).update(
            minimum_stats=pickle.dumps(changed)))
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.assertEqual(ASKED_VITALITY + 1, read_char_blob(char.minimum_stats, {}, 'minimum_stats',
                                                            char)['Vitality'])
        self.assertEqual(before, bytes(char.minimal_solution or b''))
        page = self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')
        self.assertIn('Your build changed during this search, so its result was dropped.', page)
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page)
        self.assertEqual('changed', self.client.get('/longsearch/%d/state/' % char.pk).json()['state'])

    def test_a_build_deleted_or_claimed_during_the_search_stays_so(self):
        for change in ({'deleted': True}, {'owner': 'claimer'}):
            with self.subTest(change=sorted(change)):
                LongSearch.objects.all().delete()
                char = self.build()
                if 'owner' in change:
                    change = {'owner': self.other('claimer-%d' % char.pk)[0]}
                job = self.run_with(char, lambda: Char.objects.filter(pk=char.pk).update(**change))
                self.assertEqual(LongSearch.CHANGED, job.state)
                for field, value in change.items():
                    self.assertEqual(value, getattr(char, field))

    def test_a_search_failed_while_it_ran_stores_nothing(self):
        char = self.build()
        before = bytes(char.minimal_solution or b'')
        job = self.run_with(char, lambda: LongSearch.objects.filter(char=char).update(
            state=LongSearch.FAILED))
        self.assertEqual(LongSearch.FAILED, job.state)
        self.assertEqual(before, bytes(char.minimal_solution or b''))

    def test_a_build_unpublished_during_a_solve_in_the_request_stays_unpublished(self):
        self.no_worker()
        char = self.build()
        Char.objects.filter(pk=char.pk).update(link_shared=True, auto_publish=True)
        clock = _Clock()
        pooled = _HookModel(clock, 3, 'Optimal', [self.hat.id],
                            lambda: Char.objects.filter(pk=char.pk).update(link_shared=False,
                                                                           auto_publish=False))
        with self.solving(pooled, _ElasticModel(clock, [], [self.hat.id])):
            self.client.get('/fashion/%d/' % char.pk)
        char.refresh_from_db()
        self.assertEqual((False, False), (char.link_shared, char.auto_publish))
        self.assertTrue(char.minimal_solution)

    def test_a_build_left_to_publish_itself_is_published_when_first_dressed(self):
        self.no_worker()
        char = self.build()
        Char.objects.filter(pk=char.pk).update(link_shared=False, auto_publish=True)
        clock = _Clock()
        with self.solving(_LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                          _ElasticModel(clock, [], [self.hat.id])):
            self.client.get('/fashion/%d/' % char.pk)
        char.refresh_from_db()
        self.assertTrue(char.link_shared)

    def test_a_build_deleted_during_a_solve_in_the_request_is_not_found(self):
        self.no_worker()
        char = self.build()
        clock = _Clock()
        pooled = _HookModel(clock, 3, 'Optimal', [self.hat.id],
                            lambda: Char.objects.filter(pk=char.pk).delete())
        with self.solving(pooled, _ElasticModel(clock, [], [self.hat.id])):
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(404, response.status_code)
        self.assertFalse(Char.objects.filter(pk=char.pk).exists())

    def test_a_solve_in_the_request_writes_its_set_and_leaves_a_rename_made_meanwhile(self):
        self.no_worker()
        char = self.build()
        clock = _Clock()
        pooled = _HookModel(clock, 3, 'Optimal', [self.hat.id],
                            lambda: Char.objects.filter(pk=char.pk).update(char_name='Meanwhile'))
        with self.solving(pooled, _ElasticModel(clock, [], [self.hat.id])):
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertTrue(response.url.startswith('/solution/%d/' % char.pk))
        char.refresh_from_db()
        self.assertEqual('Meanwhile', char.char_name)


class HighAndMaxReallySearchLongerTests(_LongMixin, TestCase):

    def answered(self, char, scale, remembered):
        with mock.patch('chardata.fashion_action.MEMORY', _Remembered(remembered)):
            return long_search.answered_at_once(long_search._stand_in(char), char, scale)

    def test_a_set_the_usual_solve_found_unproven_is_searched_again_at_high_and_max(self):
        char = self.build()
        for level in ('high', 'max'):
            with self.subTest(level=level):
                self.client.cookies[EFFORT_STORAGE_KEY] = level
                with mock.patch('chardata.fashion_action.MEMORY',
                                _Remembered(('Optimal', None, _short_set()))):
                    page = self.client.get('/fashion/%d/' % char.pk)
                self.assertEqual(200, page.status_code)
                self.assertIn('action="/longsearch/%d/start/"' % char.pk,
                              page.content.decode('utf-8'))
        self.assertFalse(LongSearch.objects.exists())

    def test_a_proof_or_a_set_searched_as_long_answers_at_once(self):
        char = self.build()
        cases = ((('Optimal', None, _short_set(proven=True)), 4),
                 (('Optimal', None, _short_set(unbeaten_seconds=2 * TIME_LIMIT)), 2),
                 (('Optimal', None, _short_set(search={'objective': 10, 'limit': 4 * TIME_LIMIT})),
                  4))
        for remembered, scale in cases:
            with self.subTest(scale=scale, remembered=remembered[0]):
                self.assertTrue(self.answered(char, scale, remembered))
        self.assertFalse(self.answered(
            char, 4, ('Optimal', None, _short_set(unbeaten_seconds=2 * TIME_LIMIT))))
        self.assertFalse(self.answered(char, 2, None))

    def test_the_job_solves_again_past_a_short_set_and_keeps_the_better(self):
        char = self.build()
        self.queue(char, 'high')
        job = long_search.claim_next()
        clock = _Clock()
        pooled = _LimitModel(clock, 3, 'Optimal', [self.hat.id])
        memory = _Remembered(('Optimal', None, _short_set()))
        with self.solving(pooled, _ElasticModel(clock, [], [self.hat.id]), memory):
            long_search.run(job)
        job.refresh_from_db()
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual({2 * TIME_LIMIT}, set(pooled.limits))
        self.assertTrue(memory.kept)
        self.assertTrue(memory.kept[0][2].proven)

    def test_a_short_set_a_longer_search_did_not_beat_stands_for_that_search(self):
        remembered = ('Optimal', None, _short_set())
        same = ('Optimal', None, _short_set(time_limit=2 * TIME_LIMIT,
                                             search={'objective': 10, 'limit': 2 * TIME_LIMIT}))
        memory = _Remembered(remembered)
        with mock.patch('chardata.fashion_action.MEMORY', memory):
            fashion_action._keep_longer(None, remembered, same)
        self.assertEqual([same], memory.kept)
        self.assertEqual(2 * TIME_LIMIT, memory.put_back[0][2].unbeaten_seconds)
        self.assertTrue(fashion_action.settles(memory.put_back[0], 2))
        self.assertFalse(fashion_action.settles(memory.put_back[0], 4))

    def test_standard_takes_any_remembered_set(self):
        self.assertTrue(fashion_action.settles(('Optimal', None, _short_set()), 1))
        self.assertFalse(fashion_action.settles(('Not Solved', None, None), 1))


class ARunningSearchHasAHardCapTests(_LongMixin, TestCase):

    def beat(self, job, seconds):
        clock = _Clock()
        beat = long_search._Beat('test-worker', job, clock=clock.monotonic)
        clock.now += seconds
        return beat

    def test_the_cap_is_the_budget_of_the_level_the_time_of_a_closest_set_and_a_margin(self):
        job = self.queue(self.build(), 'max')
        self.assertEqual(4 * fashion_action.GUARD_BUDGET_SECONDS
                         + fashion_action.CLOSEST_RESERVE_SECONDS + long_search.CAP_MARGIN_SECONDS,
                         long_search.cap_seconds(job))

    def test_within_its_cap_a_search_keeps_beating(self):
        self.queue(self.build(), 'max')
        job = long_search.claim_next()
        LongSearch.objects.filter(pk=job.pk).update(beat=timezone.now() - timedelta(seconds=60))
        beat = self.beat(job, long_search.cap_seconds(job) - 1)
        with mock.patch('chardata.long_search.os._exit') as exited:
            self.assertTrue(beat.tick())
        job.refresh_from_db()
        self.assertEqual(LongSearch.RUNNING, job.state)
        self.assertLess(timezone.now() - job.beat, timedelta(seconds=5))
        exited.assert_not_called()

    def test_past_its_cap_the_search_fails_its_solver_stops_and_the_worker_ends(self):
        self.queue(self.build(), 'high')
        job = long_search.claim_next()
        beat = self.beat(job, long_search.cap_seconds(job) + 1)
        with mock.patch('chardata.long_search.os._exit') as exited, \
                mock.patch('chardata.long_search.stop_solver') as stopped:
            self.assertFalse(beat.tick())
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)
        exited.assert_called_once_with(long_search.EXIT_OVERRUN)
        stopped.assert_called_once_with()
        self.assertEqual('', long_search.LongSearchLease.objects.get().holder)
        self.assertTrue(long_search.worker_alive())
        self.assertTrue(long_search.hold_lease('next-worker'))

    def test_an_overrun_of_a_search_already_run_again_leaves_the_new_run(self):
        self.queue(self.build(), 'high')
        job = long_search.claim_next()
        beat = self.beat(job, long_search.cap_seconds(job) + 1)
        LongSearch.objects.filter(pk=job.pk).update(tries=F('tries') + 1)
        with mock.patch('chardata.long_search.os._exit'), \
                mock.patch('chardata.long_search.stop_solver'):
            self.assertFalse(beat.tick())
        job.refresh_from_db()
        self.assertEqual((LongSearch.RUNNING, 2), (job.state, job.tries))


class TheLanesMigrationKeepsTheOlderCodeWorkingTests(_LongMixin, TestCase):

    def test_a_row_written_without_the_lane_columns_takes_their_defaults(self):
        char = self.build()
        now = timezone.now()
        table = connection.ops.quote_name(LongSearch._meta.db_table)
        columns = ('char_id', 'level', 'scale', 'visitor', 'address', 'state', 'created',
                   'seen', 'started', 'beat', 'finished', 'failure')
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO %s (%s) VALUES (%s)' % (
                table, ', '.join(connection.ops.quote_name(c) for c in columns),
                ', '.join(['%s'] * len(columns))),
                [char.pk, 'max', 4, 'v', '', LongSearch.QUEUED, now, now, None, None, None, ''])
        job = LongSearch.objects.get(char=char)
        self.assertEqual((None, 0, 'solve', '', False),
                         (job.lane, job.tries, job.kind, job.args, job.extended))


class OneBuildHasOneSearchTests(_LongMixin, TestCase):

    def test_a_guest_who_signs_in_goes_back_to_the_search_of_the_build(self):
        char = self.build()
        Char.objects.filter(pk=char.pk).update(owner=None)
        guest = Client()
        session = guest.session
        session[ANON_KEY] = {char.game_version: char.pk}
        session.save()
        guest.cookies[EFFORT_STORAGE_KEY] = 'max'
        job = self.queue(char, client=guest)
        self.assertNotIn(session.session_key, job.visitor)
        Char.objects.filter(pk=char.pk).update(owner=self.owner)
        guest.force_login(self.owner)
        with mock.patch('chardata.fashion_action.MEMORY', _Memory(None)):
            again = guest.get('/fashion/%d/' % char.pk)
            posted = guest.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % char.pk, again.url)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        self.assertEqual([job.pk], list(LongSearch.objects.values_list('pk', flat=True)))

    def test_the_worker_runs_a_build_once_and_drops_its_duplicates(self):
        char = self.build()
        now = timezone.now()
        first, second = [LongSearch.objects.create(char=char, level='max', scale=4,
                                                   visitor='v%d' % index, created=now, seen=now)
                         for index in range(2)]
        self.assertEqual(first.pk, long_search.claim_next().pk)
        self.assertFalse(LongSearch.objects.filter(pk=second.pk).exists())
        self.assertEqual(first.pk, long_search.latest(char).pk)

    def test_past_the_queue_cap_a_new_search_runs_as_standard(self):
        busy = self.build()
        now = timezone.now()
        LongSearch.objects.bulk_create([
            LongSearch(char=busy, level='max', scale=4, visitor='other:%d' % index,
                       created=now, seen=now)
            for index in range(long_search.QUEUE_CAP)])
        char = self.build()
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])):
            posted = self.client.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        self.assertEqual(1, LongSearch.objects.get(char=char).scale)

    def test_the_table_keeps_no_raw_address(self):
        job = self.queue(self.build())
        self.assertNotIn('127.0.0.1', job.address)
        self.assertEqual(64, len(job.address))


class TheWorkerHandsTheQueueOnTests(_LongMixin, TestCase):

    def test_after_its_jobs_the_worker_stops_and_frees_the_lease(self):
        command = 'chardata.management.commands.long_search_worker.'
        with mock.patch(command + 'work_once', return_value=True) as worked, \
                mock.patch(command + 'release') as released:
            call_command('long_search_worker', jobs=3, stdout=io.StringIO())
        self.assertEqual(3, worked.call_count)
        self.assertEqual([worked.call_args[0][0]], [call[0][0] for call in released.call_args_list])

    def test_a_queued_search_survives_a_worker_exit_and_the_next_worker_runs_it(self):
        running = self.queue(self.build())
        _user, client = self.other('waiting')
        waiting_char = self.build()
        Char.objects.filter(pk=waiting_char.pk).update(owner=_user)
        waiting = self.queue(waiting_char, client=client)
        self.assertEqual(running.pk, long_search.claim_next().pk)
        long_search.release('test-worker', running.pk)
        state = client.get('/longsearch/%d/state/' % waiting_char.pk).json()
        self.assertEqual(('queued', 0), (state['state'], state['ahead']))
        self.assertTrue(long_search.hold_lease('next-worker'))
        self.assertEqual(waiting.pk, long_search.claim_next().pk)
        running.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, running.state)

    def test_a_lease_handed_over_and_never_taken_expires_its_queue_as_usual(self):
        waiting = self.queue(self.build())
        long_search.release('test-worker')
        self.stop_beating()
        self.assertEqual('failed', self.client.get(
            '/longsearch/%d/state/' % waiting.char_id).json()['state'])

    def test_boot_queues_again_what_was_running_frees_the_lease_and_drops_old_rows(self):
        job = self.queue(self.build())
        long_search.claim_next()
        old = timezone.now() - timedelta(days=long_search.KEPT_DAYS + 1)
        stale = LongSearch.objects.create(char_id=job.char_id, level='max', scale=4, visitor='v',
                                          state=LongSearch.FOUND, created=old, seen=old)
        call_command('long_search_worker', boot=True)
        job.refresh_from_db()
        self.assertEqual((LongSearch.QUEUED, None), (job.state, job.lane))
        long_search.hold_lease('next-worker')
        long_search.claim_next()
        call_command('long_search_worker', boot=True)
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)
        self.assertEqual('', long_search.LongSearchLease.objects.get().holder)
        self.assertTrue(long_search.worker_alive())
        self.assertTrue(long_search.hold_lease('third-worker'))
        self.assertFalse(LongSearch.objects.filter(pk=stale.pk).exists())


class ATermSignalHandsTheQueueOnTests(_LongMixin, TransactionTestCase):
    """The worker closes its connection around each search: on MySQL that ends the transaction a TestCase runs in."""

    def test_a_term_signal_requeues_the_running_search_and_frees_the_lease(self):
        from chardata.management.commands.long_search_worker import _stop
        job = self.queue(self.build())
        self.stop_beating()
        with mock.patch('chardata.long_search.run', side_effect=lambda job, _free_versions=False: _stop(15, None)), \
                mock.patch('chardata.long_search._Beat.start'), \
                mock.patch('chardata.long_search._Beat.join'), \
                mock.patch('chardata.long_search.stop_solver') as stopped:
            with self.assertRaises(SystemExit):
                call_command('long_search_worker', once=True, stdout=io.StringIO())
        job.refresh_from_db()
        self.assertEqual((LongSearch.QUEUED, 1, None), (job.state, job.tries, job.lane))
        stopped.assert_called_once_with()
        self.assertEqual('', long_search.LongSearchLease.objects.get().holder)
        self.assertTrue(long_search.worker_alive())
        self.assertTrue(long_search.hold_lease('next-worker'))


WAIT_DRIVER = """
var replaced = [], timers = [], calls = 0, answers = %(answers)s;
var attributes = {'data-state': 'queued', 'data-ahead': '0', 'data-budget': '380',
                  'data-state-url': '/state', 'data-result-url': '/result', 'data-build-url': '/build'};
var box = {getAttribute: function(name) { return attributes[name]; }};
var document = {readyState: 'complete', getElementById: function() { return box; },
                querySelector: function() { return null; }};
var window = {location: {replace: function(url) { replaced.push(url); }}};
var setTimeout = function(callback) { timers.push(callback); };
var setInterval = function() {};
var fetch = window.fetch = function() {
    var answer = answers[Math.min(calls, answers.length - 1)];
    calls += 1;
    if (answer === 'down') {
        return Promise.reject(new Error('down'));
    }
    return Promise.resolve({ok: answer === 'queued' || answer === 'done', status: answer,
                            json: function() { return Promise.resolve({state: answer, ahead: 0,
                                                                       elapsed: 0, budget: 380}); }});
};
%(script)s
(async function() {
    for (var turn = 0; turn < 12 && !replaced.length; turn++) {
        await new Promise(function(done) { setImmediate(done); });
        var next = timers.shift();
        if (next) {
            next();
        }
    }
    await new Promise(function(done) { setImmediate(done); });
    console.log(JSON.stringify({replaced: replaced, calls: calls}));
})();
"""


class TheWaitingPageStopsOnAFailingPollTests(_LongMixin, TestCase):

    def follow(self, answers):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        char = self.build()
        self.queue(char)
        page = self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')
        start = page.index('(function() {', page.index('id="long-search"'))
        script = page[start:page.index('</script>', start)]
        self.assertNotIn('jQuery', script)
        program = WAIT_DRIVER % {'answers': json.dumps(answers), 'script': script}
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(program)
            name = handle.name
        try:
            done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_three_failed_polls_send_the_player_back_to_the_build(self):
        for answer in ('down', 403, 404):
            with self.subTest(answer=answer):
                LongSearch.objects.all().delete()
                self.assertEqual({'replaced': ['/build'], 'calls': 3}, self.follow([answer]))

    def test_a_miss_then_a_good_poll_keeps_waiting_and_lands_on_the_result(self):
        self.assertEqual({'replaced': ['/result'], 'calls': 4},
                         self.follow(['down', 'down', 'queued', 'done']))
