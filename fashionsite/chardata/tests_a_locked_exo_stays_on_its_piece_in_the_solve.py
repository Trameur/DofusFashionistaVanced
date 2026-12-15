# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The AP, MP or Range exo locked on a locked piece is placed there and counted by the next solve, one per stat, and a lock the piece cannot take never breaks the model."""

from chardata.dracorune_fixtures import (NOT_ASKED, BetaModelTestCase, SmallModel, piece, stat_id,
                                         stat_value)
from chardata.transcendence_fixtures import beta_rune, exo_input, exo_value, plain_piece


class ALockedExoStaysOnItsPieceTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.hat = piece('Hat', {})
        self.cloak = piece('Cloak', {})
        self.model = SmallModel([self.hat, self.cloak])
        self.locked = {'hat': self.hat.id, 'cloak': self.cloak.id}

    def model_input(self, locks, weights=None, allowed=NOT_ASKED, locked=None, **exos):
        found = exo_input(weights or {'vit': 1}, allowed, **exos)
        found.locked_equips = dict(self.locked if locked is None else locked)
        if locks is not None:
            found.options['exo_locks'] = locks
        return found

    def test_the_locked_exo_is_placed_on_its_piece_with_the_exo_options_off(self):
        result = self.solve(self.model, self.model_input({'hat': 'range'}))
        self.assertEqual({'hat': (self.hat.id, 'range')}, result.placed_exos)
        self.assertEqual(1, exo_value(self.model, 'range'))
        self.assertEqual(1, stat_value(self.model, 'range'))

    def test_the_locked_exo_is_counted_even_when_its_weight_is_negative(self):
        self.solve(self.model, self.model_input({'hat': 'ap'}, {'vit': 1, 'ap': -10}))
        self.assertEqual(1, exo_value(self.model, 'ap'))

    def test_the_locked_exo_takes_the_place_the_solver_would_pick(self):
        result = self.solve(self.model, self.model_input({'cloak': 'ap'}, {'ap': 1000}, ap_exo=True))
        self.assertEqual({'cloak': (self.cloak.id, 'ap')}, result.placed_exos)
        self.assertEqual(1, stat_value(self.model, 'ap'))

    def test_the_locked_exo_holds_on_its_own_ring_copy(self):
        first, second = plain_piece('Ring', {}, 0), plain_piece('Ring', {}, 1)
        model = SmallModel([first, second])
        result = self.solve(model, self.model_input(
            {'ring2': 'mp'}, locked={'ring1': first.id, 'ring2': second.id}))
        self.assertEqual({'ring2': (second.id, 'mp')}, result.placed_exos)

    def test_a_second_lock_on_the_same_stat_is_ignored(self):
        result = self.solve(self.model, self.model_input({'hat': 'ap', 'cloak': 'ap'}))
        self.assertEqual({'cloak': (self.cloak.id, 'ap')}, result.placed_exos)
        self.assertEqual(1, stat_value(self.model, 'ap'))

    def test_the_locked_piece_takes_no_rune_beside_its_exo(self):
        model = SmallModel([self.hat])
        result = self.solve(model, self.model_input({'hat': 'mp'}, {'vit': 1}, 1,
                                                    locked={'hat': self.hat.id}))
        self.assertEqual({'hat': (self.hat.id, 'mp')}, result.placed_exos)
        self.assertFalse(result.transcendences)

    def assert_ignored(self, locks, model=None, locked=None, **exos):
        model = model or self.model
        result = self.solve(model, self.model_input(locks, {'vit': 1, 'ap': -10, 'mp': -10,
                                                            'range': -10}, locked=locked, **exos))
        self.assertFalse(result.placed_exos)
        self.assertEqual([], [name for name, column in model.problem.pulp_vars.items()
                              if name.startswith('exoon_') and column.lowBound])

    def test_an_entry_for_a_slot_that_is_not_locked_is_ignored(self):
        self.assert_ignored({'hat': 'ap'}, locked={})

    def test_an_unreadable_or_unknown_entry_is_ignored(self):
        for locks in ({'hat': None}, {'hat': 'vit'}, {'hat': 1}, {None: 'ap'}, 'hat', [],
                      {'hat': ['ap']}):
            with self.subTest(locks=locks):
                self.assert_ignored(locks)

    def test_a_piece_with_a_line_of_the_stat_ignores_the_lock(self):
        hat = piece('Hat', {'ap': 1})
        self.assert_ignored({'hat': 'ap'}, SmallModel([hat]), {'hat': hat.id})

    def test_a_locked_exo_carrier_of_the_stat_ignores_the_lock(self):
        model = SmallModel([self.hat, self.cloak], stat_overrides={self.cloak.id: {stat_id('ap'): 1}})
        self.assert_ignored({'hat': 'ap'}, model)

    def test_a_locked_rune_on_the_stat_ignores_the_lock(self):
        rune = beta_rune('ap', 4)
        found = self.model_input({'hat': 'ap'}, {'vit': 1}, 1)
        found.options['transcendence_locks'] = {'cloak': rune['id']}
        result = self.solve(self.model, found)
        self.assertEqual({'cloak': (self.cloak.id, rune['id'])}, result.transcendences)
        self.assertFalse(result.placed_exos)

    def test_an_mp_lock_beside_the_gelano_option_is_ignored(self):
        self.assert_ignored({'hat': 'mp'}, mp_exo='gelano')

    def test_a_pool_model_forgets_the_locks_of_the_last_build(self):
        self.solve(self.model, self.model_input({'hat': 'ap'}))
        result = self.solve(self.model, self.model_input(None, {'vit': 1, 'ap': -10}))
        self.assertFalse(result.placed_exos)
