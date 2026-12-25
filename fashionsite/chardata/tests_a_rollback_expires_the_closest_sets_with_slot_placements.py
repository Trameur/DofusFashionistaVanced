# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from chardata import closest_set, long_search


class ClosestSetRollbackTests(TestCase):
    @patch.object(closest_set, 'current_data_version', return_value='items')
    def test_neither_a_session_nor_a_queued_failure_matches_the_old_reader(self, _version):
        char = SimpleNamespace(id=13, game_version='dofus3')
        request = SimpleNamespace(session={})
        asked = SimpleNamespace(cache_key=lambda: 428)
        closest_set.remember_failure(request, char, asked.cache_key(), {
            'state': 'found', 'items': [81], 'stats': {}, 'placed_exos': [[81, 'ap', 'hat']]})
        entry = request.session[closest_set.SESSION_KEY]['13']
        job = SimpleNamespace(failure=json.dumps(entry))
        for source in ('session', 'queue'):
            with self.subTest(source=source):
                if source == 'queue':
                    request.session.clear()
                    long_search.hand_failure_to(request, char, job)
                held = closest_set.read_failure(request, char, asked)
                self.assertEqual([[81, 'ap', 'hat']], held['placed_exos'])
                self.assertNotEqual(str(asked.cache_key()), held['key'])
                self.assertEqual(closest_set.input_mark(char, asked),
                                 [held['key'], held['data_version'], held['rules']])
                held['key'] = str(asked.cache_key())
                del held['rules']
                self.assertIsNone(closest_set.read_failure(request, char, asked))
