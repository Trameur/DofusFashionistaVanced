# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A deadlock or lock wait in the sweep that fails dead searches costs the waiting page nothing; other database errors still surface."""
from unittest import mock

from django.db import OperationalError
from django.db.models.query import QuerySet
from django.test import TestCase

from chardata.models import LongSearch
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import _LongMixin

UPDATE = QuerySet.update


def _locked(code):
    def update(queryset, **fields):
        if fields.get('state') == LongSearch.FAILED:
            raise OperationalError(code, 'lock')
        return UPDATE(queryset, **fields)
    return update


class ALockedExpirySweepLeavesThePollAnsweringTests(_LongMixin, TestCase):

    def test_a_deadlocked_sweep_still_answers_the_poll(self):
        char = self.build()
        self.queue(char)
        with mock.patch.object(QuerySet, 'update', _locked(1213)):
            state = self.client.get('/longsearch/%d/state/' % char.pk)
        self.assertEqual(200, state.status_code)
        self.assertEqual(LongSearch.QUEUED, state.json()['state'])

    def test_a_lock_wait_timeout_still_answers_the_poll(self):
        char = self.build()
        self.queue(char)
        with mock.patch.object(QuerySet, 'update', _locked(1205)):
            state = self.client.get('/longsearch/%d/state/' % char.pk)
        self.assertEqual(200, state.status_code)

    def test_another_database_error_in_the_sweep_is_raised(self):
        char = self.build()
        self.queue(char)
        with mock.patch.object(QuerySet, 'update', _locked(2006)):
            with self.assertRaises(OperationalError):
                self.client.get('/longsearch/%d/state/' % char.pk)
