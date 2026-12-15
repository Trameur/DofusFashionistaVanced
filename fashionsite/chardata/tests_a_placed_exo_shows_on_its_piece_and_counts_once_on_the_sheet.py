# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A saved build shows each exo the solve placed on its piece, counts it once on the sheet, the stat sources and the DofusBook bits, and loses it with its piece."""

import pickle
from types import SimpleNamespace

from chardata import dofusbook_export
from chardata.dofusbook_export_view import _exos
from chardata.dracorune_fixtures import OPTIONS, BetaModelTestCase
from chardata.solution_result import stat_sources
from chardata.transcendence_card_fixtures import card_of, lines_of, minimal_with, piece_in
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure

NOT_SAVED = object()


def pieces_without_ap(type_name, count):
    """The first setless beta pieces of that type with no AP line."""
    found = get_structure('beta')
    return [item for item in sorted(found.get_available_items_list(), key=lambda one: one.id)
            if found.get_type_name_by_id(item.type) == type_name and item.set is None
            and not item.removed and not lines_of(item).get('ap')][:count]


class APlacedExoShowsOnItsPieceAndCountsOnceOnTheSheetTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.cloak, self.other_cloak = pieces_without_ap('Cloak', 2)
        (self.hat,) = pieces_without_ap('Hat', 1)
        self.pieces = {'cloak': self.cloak.id, 'hat': self.hat.id}
        self.placed = {'cloak': (self.cloak.id, 'ap')}

    def result(self, placed):
        minimal = minimal_with(self.pieces, options=dict(OPTIONS, ap_exo=True))
        if placed is not NOT_SAVED:
            minimal.placed_exos = placed
        return model_result_from_minimal(pickle.loads(pickle.dumps(minimal)))

    def exo_lines(self, result):
        return [line['value'] for line in stat_sources(result).get('ap', [])
                if line['kind'] == 'exo']

    def test_the_piece_carries_the_exo_and_the_sheet_counts_one_point(self):
        result = self.result(self.placed)
        self.assertEqual('ap', piece_in(result, 'cloak').assumed_exo)
        self.assertIsNone(piece_in(result, 'hat').assumed_exo)
        self.assertEqual(1, result.get_stats_gear()['ap'])
        self.assertEqual([1], self.exo_lines(result))

    def test_the_card_of_the_piece_shows_the_exo(self):
        result = self.result(self.placed)
        self.assertIn('>Exo AP<', card_of(result, 'cloak')[1])
        self.assertNotIn('>Exo AP<', card_of(result, 'hat')[1])

    def test_a_solve_that_placed_no_exo_counts_no_point(self):
        result = self.result({})
        self.assertEqual(0, result.get_stats_gear()['ap'])
        self.assertEqual([], self.exo_lines(result))

    def test_a_build_saved_before_the_placement_keeps_its_option_point(self):
        result = self.result(NOT_SAVED)
        self.assertEqual(1, result.get_stats_gear()['ap'])
        self.assertIsNone(piece_in(result, 'cloak').assumed_exo)
        self.assertIsNone(result.placed_exos)

    def test_the_exo_leaves_with_its_piece(self):
        result = self.result({'cloak': (self.other_cloak.id, 'ap')})
        self.assertIsNone(piece_in(result, 'cloak').assumed_exo)
        self.assertEqual(0, result.get_stats_gear()['ap'])

    def test_the_dofusbook_bits_are_those_of_the_placed_exos(self):
        char = SimpleNamespace()
        self.assertEqual(dofusbook_export.EXO_AP, _exos(char, self.result(self.placed)))
        self.assertEqual(0, _exos(char, self.result({})))

    def test_the_minimal_rebuilt_from_the_page_keeps_the_placement(self):
        self.assertEqual(self.placed,
                         ModelResultMinimal.from_model_result(self.result(self.placed)).placed_exos)
        self.assertIsNone(ModelResultMinimal.from_model_result(self.result(NOT_SAVED)).placed_exos)
