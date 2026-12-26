import pickle
import re
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from chardata import shared_builds_view as gallery
from chardata.models import CharBaseStats
from chardata.solution import get_solution
from chardata.tests_a_build_shows_the_update_it_was_last_changed_on import _Pages, _build
from chardata.tests_the_gallery_shows_the_proof import _pose_le_fait


class MissingCardTests(_Pages, TestCase):

    def setUp(self):
        super().setUp()
        self.chars = [_build(self.owner, name) for name in ('Quartz', 'Amber', 'Slate')]
        for index, char in enumerate(self.chars):
            char.allow_points_distribution = index != 1
            if index:
                CharBaseStats.objects.create(char=char, stat='Vitality',
                                             total_value=80 * index, scrolled_value=10)
            _pose_le_fait(char, True)

    def visit(self, path, reads):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        self.assertEqual(reads, sum(CharBaseStats._meta.db_table in q['sql'] for q in queries))
        return response

    def test_gallery_reads_each_saved_set_once_and_batches_points_even_for_proofs(self):
        with mock.patch.object(pickle, 'loads', wraps=pickle.loads) as loads:
            self.visit('/sharedbuilds/', 1)
        blobs = [char.minimal_solution for char in self.chars]
        self.assertEqual(len(blobs), sum(args[0] in blobs for args, _ in loads.call_args_list if args))
        self.visit('/sharedbuilds/', 0)

    def test_cards_keep_the_individual_stats_scores_and_verdicts(self):
        def from_blob(char, minimal=None):
            return get_solution(char)

        with translation.override('en'), mock.patch.object(gallery, 'get_solution', from_blob):
            expected = {char.pk: gallery._open_build(char) for char in self.chars}
        cards = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en').context['builds']
        self.assertEqual(3, len(cards))
        for card in cards:
            for field in ('compact_stats', 'public_score', 'solver_proven', 'preview_items'):
                self.assertEqual(expected[card['char'].pk][field], card[field])

    def test_projects_show_the_same_visibility_with_a_partial_cache(self):
        self.client.force_login(self.owner)
        cold = self.visit('/loadprojects/', 1)
        self.assertContains(cold, 'Quartz')
        with translation.override('en'):
            cache.delete(gallery._get_shared_build_meta_cache_key(self.chars[1]))
        mixed = self.visit('/loadprojects/', 1)
        warm = self.visit('/loadprojects/', 0)
        states = re.compile(rb'<span class="visibility-state big-text">([^<]+)</span>')
        expected = states.findall(cold.content)
        self.assertEqual(3, len(expected))
        for response in (mixed, warm):
            self.assertEqual(expected, states.findall(response.content))
