# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""High and Max answer from the memory only when every solve of the search is remembered as well as they ask, not its first one alone."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from chardata import fashion_action, long_search, long_search_view
from chardata.min_stats import set_min_stats
from chardata.search_effort import EFFORT_STORAGE_KEY
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import _LongMixin
from fashionistapulp import lpproblem


def _set(proven, seconds=None):
    return ('Optimal', None, SimpleNamespace(proven=proven, unbeaten_seconds=seconds))


class _BySolve:
    """Remembers the set of the plain solve and the one of its priced second solve."""

    def __init__(self, first, second):
        self.first, self.second = first, second

    def get(self, model_input):
        return self.second if getattr(model_input, 'item_terms', None) else self.first


def _two_solves(char, solve_once, model_input, deadline=None, longest=None):
    solve_once(model_input, deadline, longest)
    priced = SimpleNamespace(**vars(model_input))
    priced.item_terms = {1: 1}
    return solve_once(priced, deadline, longest)


class AHighSearchIsAnsweredOnlyWhenEachSolveIsTests(_LongMixin, TestCase):

    @contextmanager
    def remembering(self, first, second):
        with mock.patch('chardata.fashion_action.MEMORY', _BySolve(first, second)), \
                mock.patch('chardata.fashion_action.solves_per_search', return_value=2), \
                mock.patch('chardata.fashion_action.solve_with_weapon_hits', _two_solves), \
                mock.patch('chardata.fashion_action.store_weapon_hits'), \
                mock.patch('chardata.fashion_action._store_set'):
            yield

    def answered(self, char, scale, first, second):
        with self.remembering(first, second):
            return long_search.answered_at_once(long_search._stand_in(char), char, scale)

    def test_a_short_second_solve_is_searched_again(self):
        char = self.build()
        long_enough = 2 * lpproblem.TIME_LIMIT_SECONDS
        for second, scale, expected in ((_set(False), 2, False), (None, 2, False),
                                        (_set(True), 4, True), (_set(False, long_enough), 2, True),
                                        (_set(False, long_enough), 4, False)):
            with self.subTest(second=second, scale=scale):
                self.assertEqual(expected, self.answered(char, scale, _set(True), second))

    def test_a_proof_that_no_set_fits_waits_for_its_closest_set(self):
        char = self.build()
        proof = ('Infeasible', None, None)
        self.assertFalse(self.answered(char, 4, proof, proof))
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        with self.remembering(proof, proof):
            page = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(200, page.status_code)
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page.content.decode('utf-8'))
        set_min_stats(char, {})
        self.assertTrue(self.answered(char, 4, proof, proof))

    def test_the_page_asks_before_the_search_a_short_second_solve_needs(self):
        char = self.build()
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        with self.remembering(_set(True), _set(False)):
            page = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(200, page.status_code)
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page.content.decode('utf-8'))

    def test_the_memory_is_read_at_the_scale_asked(self):
        char = self.build()
        asked = []

        def solve(*_args, **_kwargs):
            asked.append(fashion_action._LOCAL.memory_only)
            raise fashion_action.SearchNeeded()

        request = long_search._stand_in(char)
        with mock.patch('chardata.fashion_action._fashion', solve), \
                mock.patch('chardata.long_search_view.queue_open', return_value=True), \
                mock.patch('chardata.long_search_view._queued'):
            for scale in (1, 4):
                long_search_view._solve_at(request, char, 'max', scale)
        self.assertEqual([1, 4], asked)
