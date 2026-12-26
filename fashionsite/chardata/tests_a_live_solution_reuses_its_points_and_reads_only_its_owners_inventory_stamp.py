from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from chardata import solution_view
from chardata.inventory_changes import note_change
from chardata.models import CharBaseStats, SolutionGeneration
from chardata.solution import get_solution
from chardata.tests_a_build_shows_the_update_it_was_last_changed_on import _Pages, _build
from chardata.tests_the_gallery_shows_the_proof import _pose_le_fait


class LiveSolutionTests(_Pages, TestCase):

    def setUp(self):
        super().setUp()
        self.char = _build(self.owner, 'Citrine')
        CharBaseStats.objects.create(char=self.char, stat='Strength',
                                     total_value=93, scrolled_value=13)
        _pose_le_fait(self.char, True)
        note_change(self.owner, 'dofus3')
        self.path = solution_view.shared_build_path(self.char)

    def test_one_points_query_and_one_exact_inventory_key_serve_a_guest(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.path, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        self.assertEqual(1, sum(CharBaseStats._meta.db_table in q['sql'] for q in queries))
        stamps = [q['sql'] for q in queries if 'inventory-changed:' in q['sql']]
        self.assertEqual(1, len(stamps))
        self.assertIn('inventory-changed:dofus3:%d' % self.owner.pk, stamps[0])
        self.assertNotIn(' LIKE ', stamps[0].upper())

    def test_cold_and_warm_guest_text_matches_the_independent_calculation(self):
        for _ in range(2):
            page = self.client.get(self.path, HTTP_ACCEPT_LANGUAGE='en')
            with translation.override('en'):
                expected = solution_view._build_share_text(
                    page.wsgi_request, self.char, get_solution(self.char))
            self.assertIn('Strength 80', expected)
            self.assertIn('Strength 13', expected)
            self.assertEqual(expected, page.context['share_text'])

    def test_only_the_live_owner_checks_gallery_visibility(self):
        generation = SolutionGeneration.objects.create(
            char=self.char, game_version='dofus3', minimal_solution=self.char.minimal_solution)
        with mock.patch.object(solution_view, 'gallery_refusal_sentence',
                               return_value='Gallery notice') as refusal:
            self.assertNotContains(self.client.get(self.path), 'Gallery notice')
            self.client.force_login(self.owner)
            snapshot = '/solutiongeneration/%d/%d/' % (self.char.pk, generation.pk)
            self.assertNotContains(self.client.get(snapshot), 'Gallery notice')
            refusal.assert_not_called()
            cache.clear()
            self.assertContains(self.client.get('/solution/%d/' % self.char.pk), 'Gallery notice')
            self.assertEqual(1, refusal.call_count)
