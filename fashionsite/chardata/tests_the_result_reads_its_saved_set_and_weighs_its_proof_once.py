# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import pickle
import re
from html import unescape
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from chardata import proof
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text, shared_build_path
from chardata.tests_a_search_stopped_on_time_can_go_on import GAP, PROVEN, _FlowMixin, _outcome


class TheResultReadsItsSavedSetAndWeighsItsProofOnceTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def read_once(self, char, path):
        with mock.patch.object(pickle, 'loads', wraps=pickle.loads) as loads, \
                mock.patch.object(proof, 'settings_key', wraps=proof.settings_key) as weigh:
            page = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, page.status_code)
        self.assertEqual(1, sum(args[0] == char.minimal_solution for args, _ in loads.call_args_list if args))
        self.assertEqual(1, weigh.call_count)
        return page

    def test_owner_and_visitors_read_the_same_proof_even_on_a_cold_gallery(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        char.link_shared = True
        char.save(update_fields=['link_shared'])
        cache.clear()
        owner = self.read_once(char, '/dofus2/solution/%d/' % char.pk)
        expected = _build_share_text(owner.wsgi_request, char, get_solution(char))
        self.assertIn(PROVEN, expected)
        self.client.logout()
        cache.clear()
        for page in (owner, self.read_once(char, shared_build_path(char)),
                     self.read_once(char, shared_build_path(char))):
            self.assertEqual(expected, page.context['share_text'])
            copied = re.search(r'<textarea[^>]*id="build_share_text"[^>]*>(.*?)</textarea>',
                               page.content.decode(), re.S)
            self.assertEqual(expected, unescape(copied.group(1)))
            self.assertEqual(proof.HOLDS, page.context['solver_scope'])
            self.assertEqual(owner.context['stats_total_json'], page.context['stats_total_json'])

    def test_refreshing_the_character_does_not_change_the_saved_points(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        saved = self.minimal(char)
        saved.input['base_stats_by_attr']['Vitality'] = 9999
        solution = get_solution(char, saved)
        self.assertNotEqual(9999, solution.input['base_stats_by_attr']['Vitality'])
        self.assertEqual(9999, saved.input['base_stats_by_attr']['Vitality'])

    def test_the_gap_and_tolerance_disappear_together_when_the_build_changes(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1050.0))
        minimal = self.minimal(char)
        minimal.tolerance = 0.05
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        path = '/dofus2/solution/%d/' % char.pk
        page = self.read_once(char, path)
        self.assertContains(page, GAP % '5.0')
        self.assertIn('Quick search:', page.context['share_text'])
        char.gender = 1 - (char.gender or 0)
        char.save()
        changed = self.read_once(char, path)
        self.assertNotContains(changed, GAP % '5.0')
        self.assertNotIn('Quick search:', changed.context['share_text'])
        self.assertTrue(changed.context['solver_unsaid'])
