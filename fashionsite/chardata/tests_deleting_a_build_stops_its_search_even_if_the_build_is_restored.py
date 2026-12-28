import json
from unittest.mock import patch

from django.http import Http404
from django.test import RequestFactory, TestCase

from chardata import long_search
from chardata.models import LongSearch
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form
from chardata.tests_every_search_runs_in_the_background_and_standard_never_waits_behind_max import (
    _QueueMixin)


class DeletedSearchTests(_QueueMixin, TestCase):
    def delete(self, *chars):
        response = self.client.post('/deleteprojects/', {
            'projects': json.dumps([char.pk for char in chars])})
        self.assertEqual(b'ok', response.content)

    def test_deletion_frees_places_and_the_heartbeat_stops_the_solver_even_after_undo(self):
        first, second, third = [self.build() for _ in range(3)]
        self.standard(first)
        running = long_search.claim_next()
        beat = long_search._Beat('test-worker', running)
        waiting = self.standard(second)
        kept = self.standard(third)
        self.delete(first, second)
        for job in (running, waiting):
            job.refresh_from_db()
            self.assertEqual(LongSearch.CHANGED, job.state)
            self.assertIsNotNone(job.finished)
        self.standard(self.build())
        self.assertRedirects(self.client.post('/restoreprojects/', undo_form(self.client)), '/loadprojects/',
                             fetch_redirect_response=False)
        for char in (first, second):
            char.refresh_from_db()
            self.assertFalse(char.deleted)
            self.assertEqual(LongSearch.CHANGED, long_search.latest(char).state)
        with patch.object(long_search, 'stop_solver') as stop:
            beat.tick()
        stop.assert_called_once_with()
        self.assertTrue(beat.cancelled.is_set())
        kept.refresh_from_db()
        self.assertEqual(LongSearch.QUEUED, kept.state)

    def test_a_request_that_read_the_build_before_deletion_cannot_queue_it_afterwards(self):
        char = self.build()
        request = RequestFactory().post('/')
        request.user = self.owner
        self.delete(char)
        with self.assertRaises(Http404):
            long_search.queue(request, char, 'standard', 1)
        self.assertFalse(LongSearch.objects.filter(char=char).exists())
