# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece the build bars from Dracorunes or transcendence runes takes none of that kind when worn, the other kind and the other pieces staying free."""

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, element_key,
                                         element_move, piece)
from chardata.transcendence_fixtures import beta_rune, trans_input


class APieceBarredFromAnAdditionNeverTakesItTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.hat = piece('Hat', {self.source: 10})
        self.cloak = piece('Cloak', {self.source: 10})
        self.model = SmallModel([self.hat, self.cloak])

    def draco_input(self, bans):
        found = build_input({self.target: 1}, 2)
        if bans is not None:
            found.options['addition_bans'] = bans
        return found

    def trans_input(self, bans, locks=None):
        found = trans_input({'vit': 1}, 2)
        if bans is not None:
            found.options['addition_bans'] = bans
        if locks:
            found.locked_equips = {'hat': self.hat.id}
            found.options['transcendence_locks'] = locks
        return found

    def test_without_a_bar_both_pieces_take_a_dracorune(self):
        result = self.solve(self.model, self.draco_input(None))
        self.assertEqual({'hat', 'cloak'}, set(result.dracorunes))

    def test_a_piece_barred_from_dracorunes_takes_none(self):
        result = self.solve(self.model, self.draco_input({self.hat.id: ['dracorune']}))
        self.assertEqual({'cloak'}, set(result.dracorunes))

    def test_a_piece_barred_from_transcendence_runes_takes_none(self):
        result = self.solve(self.model, self.trans_input({self.hat.id: ['transcendence']}))
        self.assertEqual({'cloak'}, set(result.transcendences))

    def test_a_bar_on_one_kind_leaves_the_other_kind_free(self):
        result = self.solve(self.model, self.draco_input({self.hat.id: ['transcendence']}))
        self.assertEqual({'hat', 'cloak'}, set(result.dracorunes))
        result = self.solve(self.model, self.trans_input({self.hat.id: ['dracorune']}))
        self.assertEqual({'hat', 'cloak'}, set(result.transcendences))

    def test_a_bar_wins_over_a_rune_locked_on_the_same_piece(self):
        rune = beta_rune('vit', 1)
        result = self.solve(self.model, self.trans_input({self.hat.id: ['transcendence']},
                                                         {'hat': rune['id']}))
        self.assertNotIn('hat', result.transcendences or {})
        found = self.draco_input({self.hat.id: ['dracorune']})
        found.locked_equips = {'hat': self.hat.id}
        found.options['dracorune_locks'] = {'hat': element_key(self.source, self.target)}
        self.assertNotIn('hat', self.solve(self.model, found).dracorunes or {})

    def test_an_unreadable_bar_is_ignored(self):
        for bans in ('hat', [], {str(self.hat.id): ['dracorune']}, {self.hat.id: 'dracorune'},
                     {None: ['dracorune']}):
            with self.subTest(bans=bans):
                result = self.solve(self.model, self.draco_input(bans))
                self.assertEqual({'hat', 'cloak'}, set(result.dracorunes))

    def test_a_pool_model_forgets_the_bars_of_the_last_build(self):
        self.solve(self.model, self.draco_input({self.hat.id: ['dracorune']}))
        result = self.solve(self.model, self.draco_input(None))
        self.assertEqual({'hat', 'cloak'}, set(result.dracorunes))
