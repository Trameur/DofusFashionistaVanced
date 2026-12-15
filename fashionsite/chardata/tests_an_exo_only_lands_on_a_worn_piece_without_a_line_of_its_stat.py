# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Where transcendence runes exist, an exo point is only gained on a worn forgeable piece without a line of its stat, and that piece holds no rune."""

from chardata.dracorune_fixtures import (NOT_ASKED, BetaModelTestCase, SmallModel, element_move, piece,
                                         stat_id, stat_value)
from chardata.transcendence_fixtures import exo_input, exo_value, plain_piece

EXO_STATS = ('ap', 'mp', 'range')


class AnExoOnlyLandsOnAWornPieceWithoutALineOfItsStatTests(BetaModelTestCase):

    def exos(self, model):
        return sum(exo_value(model, key) for key in EXO_STATS)

    def test_a_piece_with_an_ap_line_takes_no_ap_exo(self):
        model = SmallModel([piece('Hat', {'ap': 1})])
        minimal = self.solve(model, exo_input({'ap': 1000, 'vit': 1}, NOT_ASKED, ap_exo=True))
        self.assertEqual(1, stat_value(model, 'ap'))
        self.assertEqual(0, exo_value(model, 'ap'))
        self.assertEqual({}, minimal.placed_exos)

    def test_a_ring_worn_twice_with_an_ap_line_takes_no_ap_exo(self):
        model = SmallModel([plain_piece('Ring', {'ap': 1})])
        self.solve(model, exo_input({'ap': 1000, 'vit': 1}, NOT_ASKED, ap_exo=True))
        self.assertEqual(2, stat_value(model, 'ap'))
        self.assertEqual(0, exo_value(model, 'ap'))

    def test_the_ap_exo_goes_on_the_piece_without_an_ap_line(self):
        hat, cloak = piece('Hat', {'ap': 1}), piece('Cloak', {})
        model = SmallModel([hat, cloak])
        minimal = self.solve(model, exo_input({'ap': 1000, 'vit': 1}, NOT_ASKED, ap_exo=True))
        self.assertEqual(2, stat_value(model, 'ap'))
        self.assertEqual({'cloak': (cloak.id, 'ap')}, minimal.placed_exos)

    def test_an_mp_exo_may_go_on_a_piece_with_an_ap_line(self):
        hat = piece('Hat', {'ap': 1})
        model = SmallModel([hat])
        minimal = self.solve(model, exo_input({'mp': 1000, 'vit': 1}, NOT_ASKED, mp_exo=True))
        self.assertEqual(1, stat_value(model, 'mp'))
        self.assertEqual({'hat': (hat.id, 'mp')}, minimal.placed_exos)

    def test_one_piece_holds_one_exo(self):
        model = SmallModel([piece('Belt', {})])
        self.solve(model, exo_input({'ap': 1000, 'mp': 900, 'vit': 1}, NOT_ASKED,
                                    ap_exo=True, mp_exo=True))
        self.assertEqual(1, exo_value(model, 'ap'))
        self.assertEqual(0, exo_value(model, 'mp'))

    def test_the_pieces_left_free_of_runes_must_lack_the_stat(self):
        hat, cloak = piece('Hat', {'ap': 1, 'mp': 1}), piece('Cloak', {'ap': 1, 'mp': 1})
        belt = piece('Belt', {})
        model = SmallModel([hat, cloak, belt])
        minimal = self.solve(model, exo_input({'ap': 1000, 'mp': 1000, 'vit': 1}, 3,
                                              ap_exo=True, mp_exo=True))
        self.assertEqual(1, self.exos(model))
        self.assertEqual(2, len(model.chosen_transcendences()))
        (slot,) = minimal.placed_exos
        self.assertEqual('belt', slot)
        self.assertEqual({'hat', 'cloak'}, set(minimal.transcendences))

    def test_exos_do_not_count_against_the_rune_cap(self):
        model = SmallModel([piece('Hat', {}), piece('Cloak', {}), piece('Belt', {})])
        minimal = self.solve(model, exo_input({'ap': 1000, 'mp': 1000, 'vit': 1}, 1,
                                              ap_exo=True, mp_exo=True))
        self.assertEqual(2, self.exos(model))
        self.assertEqual(1, len(model.chosen_transcendences()))
        self.assertEqual(2, len(minimal.placed_exos))
        self.assertFalse(set(minimal.placed_exos) & set(minimal.transcendences))

    def test_an_exo_carrier_still_counts_and_takes_no_placed_exo(self):
        hat, cloak = piece('Hat', {}), piece('Cloak', {})
        model = SmallModel([hat, cloak], stat_overrides={hat.id: {stat_id('ap'): 1}})
        minimal = self.solve(model, exo_input({'ap': 1000, 'mp': 1000, 'vit': 1}, NOT_ASKED,
                                              ap_exo=True, mp_exo=True))
        self.assertEqual(1, exo_value(model, 'ap'))
        self.assertEqual(1, exo_value(model, 'mp'))
        self.assertEqual({'cloak': (cloak.id, 'mp')}, minimal.placed_exos)

    def test_an_exo_may_share_a_ring_copy_with_its_dracorune(self):
        source, target = element_move()
        ring = plain_piece('Ring', {source: 50})
        model = SmallModel([ring])
        minimal = self.solve(model, exo_input({target: 10, 'int': 5, 'mp': 1000}, 1, 1, mp_exo=True))
        self.assertEqual(1, len(model.chosen_dracorunes()))
        self.assertEqual(1, len(model.chosen_transcendences()))
        self.assertEqual(1, exo_value(model, 'mp'))
        self.assertEqual(set(minimal.dracorunes), set(minimal.placed_exos))
        self.assertFalse(set(minimal.placed_exos) & set(minimal.transcendences))
