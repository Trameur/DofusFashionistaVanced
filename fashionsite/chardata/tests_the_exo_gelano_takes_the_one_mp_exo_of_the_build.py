# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The MP of the exo Gelano is the one MP exo of a build, worn beside a piece recorded with an MP exo too."""

from copy import deepcopy

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, bare, piece, stat_id, stat_value,
                                         structure)
from chardata.solution_result import stat_sources
from chardata.solver_guard import pulp_solver_required
from chardata.transcendence_fixtures import exo_input
from fashionistapulp.modelresult import model_result_from_minimal


@pulp_solver_required
class TheExoGelanoTakesTheOneMpExoTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.gelano = bare(deepcopy(structure().get_item_by_name('Gelano (#1)')), {'ap': 1, 'mp': 1})
        self.hat = piece('Hat', {'vit': 10})

    def solved(self, weights, mp_exo='gelano'):
        model = SmallModel([self.gelano, self.hat], (), {self.hat.id: {stat_id('mp'): 1}})
        return model, self.solve(model, exo_input(weights, 0, mp_exo=mp_exo))

    def test_the_search_counts_one_mp_for_both(self):
        model, result = self.solved({'mp': 1000, 'ap': 500, 'vit': 1})
        self.assertEqual((self.gelano.id, self.hat.id), (
            result.item_per_slot['ring1'] or result.item_per_slot['ring2'], result.item_per_slot['hat']))
        self.assertEqual(1, stat_value(model, 'mp'))

    def test_the_page_shows_the_same_mp_and_the_same_sources(self):
        _model, result = self.solved({'mp': 1000, 'ap': 500, 'vit': 1})
        page = model_result_from_minimal(result, {self.hat.id: {stat_id('mp'): 1}})
        self.assertEqual(1, page.get_stats_total()['mp'])
        self.assertEqual(1, sum(source['value'] for source in stat_sources(page)['mp']))

    def test_the_recorded_exo_still_counts_without_the_gelano(self):
        model, result = self.solved({'mp': 1000, 'vit': 1}, mp_exo=False)
        self.assertNotIn(self.gelano.id, result.item_per_slot.values())
        self.assertEqual(1, stat_value(model, 'mp'))
