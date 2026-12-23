# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build page doubts the worn items only while the search has not proven the set best."""
import pickle
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata import solution_view
from fashionistapulp.structure import get_structure, set_current_game_version


class AResultProvenBestIsNotPutInDoubtTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        weakest = min((item for item in structure.types[200]['Hat'] if item.stats),
                      key=lambda item: item.level)
        self.solution = SimpleNamespace(items={'Hat': [SimpleNamespace(
            item_added=True, name=weakest.name)]})
        weights = {stat.key: 1 for stat in structure.get_stats_list()}
        self.char = SimpleNamespace(stats_weight=pickle.dumps(weights), level=200)

    def _doubted(self, **facts):
        with mock.patch.object(solution_view, 'pieces_above_the_character_level',
                               return_value=[]):
            check = solution_view._build_check(self.char, self.solution, **facts)
        return check['suggestions']

    def test_a_weak_hat_is_named_after_a_search_with_no_proof(self):
        self.assertEqual(1, len(self._doubted()))

    def test_nothing_is_named_once_the_set_is_proven_best(self):
        self.assertEqual([], self._doubted(proven_best=True))
