# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An AP, MP or range exo may go on a piece whose own line removes one, which brings that line to 0."""

from chardata.dracorune_fixtures import (NOT_ASKED, BetaModelTestCase, SmallModel, piece, stat_id,
                                         stat_value)
from chardata.piece_additions import fitting_exos
from chardata.transcendence_fixtures import exo_input
from fashionistapulp.modelresult import model_result_from_minimal


class AnExoOnAMalusPieceTests(BetaModelTestCase):

    def test_the_solver_places_it_there_and_the_sheet_shows_zero(self):
        for key in ('ap', 'mp', 'range'):
            with self.subTest(key=key):
                hat = piece('Hat', {key: -1, 'vit': 100})
                model = SmallModel([hat])
                minimal = self.solve(model, exo_input({key: 10, 'vit': 1}, NOT_ASKED,
                                                      **{key + '_exo': True}))
                self.assertEqual({'hat': (hat.id, key)}, minimal.placed_exos)
                self.assertEqual(0, stat_value(model, key))

    def test_a_locked_malus_piece_keeps_its_locked_exo(self):
        hat = piece('Hat', {'range': -1})
        model = SmallModel([hat])
        found = exo_input({'vit': 1}, NOT_ASKED)
        found.locked_equips = {'hat': hat.id}
        found.options['exo_locks'] = {'hat': 'range'}
        self.assertEqual({'hat': (hat.id, 'range')}, self.solve(model, found).placed_exos)

    def test_the_card_offers_the_exo_and_a_saved_build_keeps_it(self):
        from fashionistapulp.structure import get_structure
        structure = get_structure('beta')
        item = structure.get_item_by_ankama_id(14082)
        self.assertEqual(-1, dict(item.stats)[stat_id('range')])
        self.assertIn('range', fitting_exos('beta', item))
        model = SmallModel([item])
        found = exo_input({'range': 1000, 'vit': 1}, NOT_ASKED, range_exo=True)
        found.locked_equips = {'hat': item.id}
        minimal = self.solve(model, found)
        self.assertEqual({'hat': (item.id, 'range')}, minimal.placed_exos)
        result = model_result_from_minimal(minimal)
        self.assertEqual({'hat': (item.id, 'range')}, result.placed_exos)
        self.assertEqual(0, result.get_stats_gear()['range'])

    def test_a_larger_malus_loses_one_point_and_one_exo_serves_the_whole_build(self):
        for lines, total in (((-2,), -1), ((-1, -1), -1), ((-3, 0), -2)):
            with self.subTest(lines=lines):
                pieces = [piece(kind, {'range': line, 'vit': 100})
                          for kind, line in zip(('Hat', 'Belt'), lines)]
                model = SmallModel(pieces)
                found = exo_input({'range': 10, 'vit': 1}, NOT_ASKED, range_exo=True)
                found.locked_equips = dict(zip(('hat', 'belt'), (one.id for one in pieces)))
                minimal = self.solve(model, found)
                self.assertEqual(1, len(minimal.placed_exos))
                self.assertEqual(total, stat_value(model, 'range'))

    def test_without_the_option_or_a_lock_the_malus_stays(self):
        hat = piece('Hat', {'range': -1, 'vit': 100})
        model = SmallModel([hat])
        minimal = self.solve(model, exo_input({'range': 10, 'vit': 1}, NOT_ASKED))
        self.assertFalse(getattr(minimal, 'placed_exos', None))
        self.assertEqual(-1, stat_value(model, 'range'))

    def test_the_piece_holds_the_exo_or_a_transcendence_rune(self):
        hat = piece('Hat', {'range': -1, 'vit': 1})
        for weight, placed in ((1000, 1), (0, 0)):
            with self.subTest(weight=weight):
                model = SmallModel([hat])
                minimal = self.solve(model, exo_input({'range': weight, 'vit': 1}, 1, range_exo=True))
                self.assertEqual((placed, 1 - placed), (len(minimal.placed_exos or {}),
                                                        len(minimal.transcendences or {})))
