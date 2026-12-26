from datetime import timedelta
from unittest.mock import patch

from django.http import HttpResponse
from django.utils import timezone

from chardata import long_search
from chardata.models import LongSearch, LongSearchLease
from chardata.search_effort import EFFORT_STORAGE_KEY
from chardata.tests_wakfu_searches_go_through_the_queue_of_every_game import _QueueCase
from chardata.wakfu_solution_for_tests import make_char


class RecoverableSearchTests(_QueueCase):
    def setUp(self):
        super().setUp()
        response = self.client.get(self.path('fashion'))
        self.queued(response, long_search.SOLVE)
        self.wait = response['Location']
        old = timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 10)
        LongSearchLease.objects.update(beat=old)
        self.assertFalse(long_search.worker_alive())

    def test_standard_waits_only_for_the_same_build(self):
        other = make_char(self.owner)
        with patch('chardata.fashion_action.solve_now', return_value=HttpResponse()) as solve:
            self.assertEqual(self.wait, self.client.get(self.path('fashion'))['Location'])
            solve.assert_not_called()
            self.client.get(self.path('fashion', other))
            solve.assert_called_once()
            self.assertEqual(other.pk, solve.call_args.args[1])
        self.assertEqual(LongSearch.QUEUED, self.job().state)

    def test_a_fresh_max_request_also_waits_for_the_recoverable_search(self):
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        with patch('chardata.fashion_action.solve_now', return_value=HttpResponse()) as solve:
            response = self.client.post(self.path('searchagain'))
        solve.assert_not_called()
        self.assertEqual(self.wait, response['Location'])
        self.assertEqual(1, LongSearch.objects.count())
