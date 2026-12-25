# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search whose set is on the build ends as found, with its note, when its worker stops before it says so."""
from datetime import timedelta
from unittest import mock

from django.db import OperationalError, connection
from django.db.models.query import QuerySet
from django.test import TestCase
from django.utils import timezone

from chardata import long_search, wakfu_solution_view
from chardata.models import LongSearch
from chardata.solution import set_minimal_solution
from chardata.tests_a_search_stopped_on_time_can_go_on import (
    _FlowMixin, _StoppedModel, _outcome)
from chardata.tests_wakfu_searches_go_through_the_queue_of_every_game import (
    ANY_LANE, STANDARD_LANE, _QueueCase)
from chardata.wakfu_solution_for_tests import make_solution

UPDATE = QuerySet.update


class ARestartAfterTheSetIsStoredTests(_QueueCase):
    def continued(self):
        set_minimal_solution(self.char, make_solution(self.char, settled=False))
        return self.queued(self.client.post(self.path('continuesearch')), long_search.CONTINUE)

    def removed(self):
        return self.queued(self.client.post(self.path('remove'), {'slot': 'HEAD'}),
                           long_search.CHANGE)

    def stopped(self, job, found):
        """The search as its worker holds it when the server stops between the set and the end."""
        held = long_search.claim_next(STANDARD_LANE)
        self.assertEqual(job.pk, held.pk)
        with self.solver(found), mock.patch.object(long_search, '_finish', side_effect=SystemExit), \
                self.assertRaises(SystemExit):
            long_search.run(held)
        self.assertEqual(found.value, self.held().value)
        return held

    def ends_as_found(self, job, landing):
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        job.refresh_from_db()
        self.assertEqual((LongSearch.FOUND, 1), (job.state, job.tries))
        self.assertEqual(self.path('solution') + landing, self.landed())

    def test_a_restart_repeats_no_continued_search_and_keeps_its_note(self):
        job = self.continued()
        self.stopped(job, self.better(settled=False))
        long_search.boot()
        self.ends_as_found(job, '?done=better')

    def test_a_restart_repeats_no_piece_change_and_keeps_its_note(self):
        job = self.removed()
        self.stopped(job, self.better(value=3.0))
        long_search.boot()
        self.ends_as_found(job, '?done=removed&slot=HEAD#slot-HEAD')

    def test_a_worker_told_to_stop_leaves_the_stored_search_found(self):
        job = self.removed()
        held = self.stopped(job, self.better(value=3.0))
        long_search.release('standard', held.pk, STANDARD_LANE, held.tries)
        self.ends_as_found(job, '?done=removed&slot=HEAD#slot-HEAD')

    def test_a_stored_search_without_a_beat_ends_at_its_last_one(self):
        job = self.removed()
        self.stopped(job, self.better(value=3.0))
        last = timezone.now() - timedelta(hours=3)
        LongSearch.objects.filter(pk=job.pk).update(beat=last)
        long_search.expire()
        self.ends_as_found(job, '?done=removed&slot=HEAD#slot-HEAD')
        self.assertEqual(last, job.finished)

    def test_a_set_stored_while_its_worker_is_stopped_is_neither_failed_nor_searched_again(self):
        def dead():
            LongSearch.objects.update(
                beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))
            long_search.expire()

        for tries in (1, long_search.MAX_TRIES):
            for stop in (long_search.boot, dead,
                         lambda: long_search.release('standard', held.pk, STANDARD_LANE)):
                LongSearch.objects.all().delete()
                self.removed()
                LongSearch.objects.update(tries=tries - 1)
                held = long_search.claim_next(STANDARD_LANE)
                marked = []

                def storing(execute, sql, *asked):
                    answer = execute(sql, *asked)
                    if not marked and sql.startswith('UPDATE') and '"state"' in sql:
                        marked.append(None)
                        marked.append(long_search.this_run(held).update(args='{"stored": true}'))
                    return answer

                with self.subTest(tries=tries, stop=stop), connection.execute_wrapper(storing):
                    stop()
                    held.refresh_from_db()
                    self.assertEqual(2, len(marked))
                    self.assertEqual(bool(marked[1]), held.state == LongSearch.FOUND)

    def test_a_search_stopped_before_its_set_runs_again(self):
        job = self.removed()
        long_search.claim_next(STANDARD_LANE)
        long_search.boot()
        self.assertEqual((job.pk, 2), (lambda one: (one.pk, one.tries))(
            long_search.claim_next(STANDARD_LANE)))

    def test_a_lock_wait_after_the_set_is_stored_fails_nothing(self):
        job = self.removed()
        errors = []

        def update(queryset, **fields):
            if errors and queryset.model is LongSearch:
                raise errors.pop()
            return UPDATE(queryset, **fields)

        def after_the_set(_char_id):
            errors.append(OperationalError(1205, 'lock'))

        held = long_search.claim_next(STANDARD_LANE)
        with self.solver(self.better(value=3.0)), mock.patch.object(QuerySet, 'update', update), \
                mock.patch.object(wakfu_solution_view, 'remove_cache_for_char', after_the_set):
            long_search.run(held)
        self.assertEqual([], errors)
        self.ends_as_found(job, '?done=removed&slot=HEAD#slot-HEAD')

    def test_a_deadlock_while_the_set_is_stored_costs_no_result(self):
        job = self.removed()
        errors = [OperationalError(1213, 'deadlock')]

        def update(queryset, **fields):
            if errors and queryset.model is LongSearch and 'args' in fields:
                raise errors.pop()
            return UPDATE(queryset, **fields)

        held = long_search.claim_next(STANDARD_LANE)
        with self.solver(self.better(value=3.0)), mock.patch.object(QuerySet, 'update', update):
            long_search.run(held)
        self.assertEqual(([], 3.0), (errors, self.held().value))
        self.ends_as_found(job, '?done=removed&slot=HEAD#slot-HEAD')

    def test_a_search_lost_at_the_last_moment_stores_nothing(self):
        job = self.removed()
        unchanged = long_search._unchanged

        def lost(*asked):
            answer = unchanged(*asked)
            LongSearch.objects.filter(pk=job.pk).update(tries=2)
            return answer

        held = long_search.claim_next(STANDARD_LANE)
        with self.solver(self.better(value=3.0)), \
                mock.patch.object(long_search, '_unchanged', lost):
            long_search.run(held)
        self.assertEqual(10.0, self.held().value)
        job.refresh_from_db()
        self.assertEqual((LongSearch.RUNNING, 2), (job.state, job.tries))


class ARestartOfASearchThatGoesOnFromItsSetTests(_FlowMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.char = self.build()
        long_search.hold_lease('any', ANY_LANE)
        long_search.hold_lease('standard', STANDARD_LANE)

    def claimed(self, lane, kind):
        job = long_search.claim_next(lane)
        self.assertEqual((self.char.pk, kind, 1), (job.char_id, job.kind, job.scale))
        return job

    def run_with(self, job, *outcomes, during=None):
        with self.solver(_StoppedModel(outcomes, during=during)):
            long_search.run(job)

    def continued(self):
        """The Standard search of the stored hat, claimed to go on from it."""
        self.client.get('/fashion/%d/' % self.char.pk)
        self.run_with(self.claimed(STANDARD_LANE, long_search.SOLVE),
                      _outcome(self.hat, 1000.0, 1010.0), _outcome(self.hat, 1000.0, 1010.0))
        self.assertEqual(self.hat, self.worn())
        self.client.post('/continuesearch/%d/' % self.char.pk)
        return self.claimed(STANDARD_LANE, long_search.CONTINUE)

    def worn(self):
        self.char.refresh_from_db()
        return self.minimal(self.char).item_per_slot['hat']

    def ends_as_found(self, job, hat):
        long_search.boot()
        self.assertIsNone(long_search.claim_next(ANY_LANE))
        job.refresh_from_db()
        self.assertEqual((LongSearch.FOUND, 1, hat), (job.state, job.tries, self.worn()))

    def test_a_restart_during_the_extra_time_keeps_the_stored_set(self):
        self.client.get('/fashion/%d/' % self.char.pk, HTTP_USER_AGENT='Mozilla/5.0')
        job = self.claimed(STANDARD_LANE, long_search.SOLVE)

        def restart():
            job.refresh_from_db()
            if job.extended:
                raise SystemExit

        with self.assertRaises(SystemExit):
            self.run_with(job, *[_outcome(self.hat, 1000.0, 1010.0)] * 3, during=restart)
        self.assertTrue(job.extended)
        self.ends_as_found(job, self.hat)

    def test_a_deadlock_that_ends_the_whole_transaction_costs_no_result(self):
        self.client.get('/fashion/%d/' % self.char.pk)
        job = self.claimed(STANDARD_LANE, long_search.SOLVE)
        with mock.patch('chardata.fashion_action.keep_worn_set',
                        side_effect=[OperationalError(1213, 'deadlock'), None]) as kept, \
                mock.patch.object(connection, 'savepoint_rollback', side_effect=[
                    OperationalError(1305, 'SAVEPOINT does not exist'), None]):
            self.run_with(job, *[_outcome(self.hat, 1000.0, 1010.0)] * 2)
        self.assertEqual(2, kept.call_count)
        self.ends_as_found(job, self.hat)

    def test_a_restart_after_a_continued_set_is_stored_does_not_search_it_again(self):
        job = self.continued()
        with mock.patch.object(long_search, '_finish', side_effect=SystemExit), \
                self.assertRaises(SystemExit):
            self.run_with(job, _outcome(self.other_hat, 1005.0, 1010.0, start=1000.0))
        self.ends_as_found(job, self.other_hat)

    def test_a_worker_that_lost_a_continued_search_leaves_the_set_of_the_next_one(self):
        job = self.continued()
        again = []

        def lost():
            LongSearch.objects.update(
                beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))
            again.append(long_search.claim_next(ANY_LANE))

        self.run_with(job, _outcome(self.other_hat, 1005.0, 1010.0, start=1000.0), during=lost)
        self.assertEqual(self.hat, self.worn())
        self.run_with(again[0], _outcome(self.other_hat, 1005.0, 1010.0, start=1000.0))
        self.assertEqual(self.other_hat, self.worn())
        job.refresh_from_db()
        self.assertEqual((LongSearch.FOUND, 2), (job.state, job.tries))

    def test_an_error_after_a_continued_set_is_stored_fails_nothing(self):
        job = self.continued()
        with mock.patch('chardata.fashion_action.remove_cache_for_char', side_effect=OSError):
            self.run_with(job, _outcome(self.other_hat, 1005.0, 1010.0, start=1000.0))
        self.ends_as_found(job, self.other_hat)
