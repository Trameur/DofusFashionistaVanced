# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The transcendence rune of a locked piece is worn again by the next solve on that piece, counts in the build's runes, and a stale lock never breaks the model."""

from chardata.dracorune_fixtures import (NOT_ASKED, BetaModelTestCase, SmallModel, element_key,
                                         element_move, piece, stat_value)
from chardata.transcendence_fixtures import beta_rune, plain_piece, trans_input


class ALockedTranscendenceRuneStaysOnItsPieceTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.hat = piece('Hat', {})
        self.cloak = piece('Cloak', {})
        self.model = SmallModel([self.hat, self.cloak])
        self.rune = beta_rune('vit', 1)

    def model_input(self, allowed, locks, locked, weights=None):
        found = trans_input(weights or {'str': 1}, allowed)
        found.locked_equips = dict(locked)
        if locks is not None:
            found.options['transcendence_locks'] = locks
        return found

    def test_a_rune_the_weights_ignore_is_still_worn_on_the_locked_piece(self):
        result = self.solve(self.model, self.model_input(
            1, {'hat': self.rune['id']}, {'hat': self.hat.id}))
        self.assertEqual({'hat': (self.hat.id, self.rune['id'])}, result.transcendences)
        self.assertEqual(self.rune['bonus'], stat_value(self.model, 'vit'))

    def test_without_the_lock_the_same_rune_is_not_worn(self):
        result = self.solve(self.model, self.model_input(1, None, {'hat': self.hat.id}))
        self.assertNotIn(self.rune['id'], [rune_id for _item, rune_id
                                           in (result.transcendences or {}).values()])

    def test_the_locked_rune_raises_a_limit_of_zero(self):
        for allowed in (NOT_ASKED, 0):
            with self.subTest(allowed=allowed):
                result = self.solve(self.model, self.model_input(
                    allowed, {'hat': self.rune['id']}, {'hat': self.hat.id}))
                self.assertEqual({'hat': (self.hat.id, self.rune['id'])}, result.transcendences)

    def test_the_lock_holds_the_rune_on_its_own_ring_copy(self):
        first, second = plain_piece('Ring', {}, 0), plain_piece('Ring', {}, 1)
        model = SmallModel([first, second])
        result = self.solve(model, self.model_input(
            1, {'ring2': self.rune['id']}, {'ring1': first.id, 'ring2': second.id}))
        self.assertEqual({'ring2': (second.id, self.rune['id'])}, result.transcendences)

    def assert_ignored(self, locks, locked, model=None):
        model = model or self.model
        result = self.solve(model, self.model_input(1, locks, locked))
        self.assertNotIn(self.rune['id'], [rune_id for _item, rune_id
                                           in (result.transcendences or {}).values()])
        self.assertEqual([], [name for name, column in model.problem.pulp_vars.items()
                              if name.startswith('trans_') and column.lowBound])

    def test_an_entry_for_a_slot_that_is_not_locked_is_ignored(self):
        self.assert_ignored({'hat': self.rune['id']}, {})

    def test_an_unreadable_or_unknown_entry_is_ignored(self):
        for locks in ({'hat': None}, {'hat': 'vit'}, {'hat': -1}, {None: self.rune['id']},
                      'hat', []):
            with self.subTest(locks=locks):
                self.assert_ignored(locks, {'hat': self.hat.id})

    def test_a_rune_past_the_weight_cap_of_its_line_is_ignored(self):
        hat = piece('Hat', {'vit': 400})
        self.assert_ignored({'hat': self.rune['id']}, {'hat': hat.id}, SmallModel([hat]))

    def test_a_rune_the_locked_dracorune_blocks_is_ignored(self):
        source, target = element_move()
        hat = piece('Hat', {source: 10})
        rune = beta_rune(target, 1)
        found = self.model_input(1, {'hat': rune['id']}, {'hat': hat.id})
        found.options.update({'dracorunes': 1, 'dracorune_locks': {'hat': element_key(source, target)}})
        model = SmallModel([hat])
        result = self.solve(model, found)
        self.assertEqual({'hat'}, set(result.dracorunes))
        self.assertFalse(result.transcendences)

    def test_a_pool_model_forgets_the_locks_of_the_last_build(self):
        self.solve(self.model, self.model_input(1, {'hat': self.rune['id']}, {'hat': self.hat.id}))
        result = self.solve(self.model, self.model_input(0, None, {'hat': self.hat.id}))
        self.assertFalse(result.transcendences)
