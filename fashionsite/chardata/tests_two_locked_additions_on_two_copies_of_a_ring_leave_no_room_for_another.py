# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dracorune locked on one copy of a ring and an exo or a rune locked on the other leave no copy to a rune that Dracorune blocks."""
from fashionistapulp.transcendence_terms import rune_allowed_on

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, element_key, element_move,
                                         piece)
from chardata.solver_guard import pulp_solver_required
from chardata.transcendence_fixtures import beta_rune, exo_input

SOURCE, TARGET = element_move()
DRACORUNE = element_key(SOURCE, TARGET)
SLOTS = (('ring1', 'ring2'), ('ring2', 'ring1'))


@pulp_solver_required
class TwoLockedAdditionsOnTwoCopiesOfARingTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.ring = piece('Ring', {SOURCE: 10})
        self.free = piece('Ring', {SOURCE: 10}, 1)
        self.life = beta_rune('vit', 1)
        self.assertFalse(rune_allowed_on('element', TARGET))
        self.assertTrue(rune_allowed_on('element', 'vit'))

    def solved(self, items, slots, runes, transcendences, weights=None, **locks):
        found = exo_input(weights or {TARGET: 1}, transcendences, runes)
        found.locked_equips = {slot: self.ring.id for slot in slots}
        found.options.update({'%s_locks' % name: lock for name, lock in locks.items()})
        self.model = SmallModel(items)
        return self.solve(self.model, found)

    def assert_counted(self, minimal):
        """Every rune the solver counted is on the set."""
        self.assertEqual(sorted(rune_id for _number, rune_id in self.model.chosen_transcendences()),
                         sorted(rune_id for _item_id, rune_id in (minimal.transcendences or {}).values()))

    def test_both_keep_their_copy_beside_an_exo(self):
        for slot, other in SLOTS:
            with self.subTest(dracorune=slot):
                minimal = self.solved([self.ring], (slot, other), 1, 1, dracorune={slot: DRACORUNE},
                                      exo={other: 'ap'})
                self.assertEqual({slot: (self.ring.id, DRACORUNE)}, minimal.dracorunes)
                self.assertEqual({other: (self.ring.id, 'ap')}, minimal.placed_exos)
                self.assertFalse(minimal.transcendences)
                self.assert_counted(minimal)

    def test_both_keep_their_copy_beside_a_transcendence_rune(self):
        for slot, other in SLOTS:
            with self.subTest(dracorune=slot):
                minimal = self.solved([self.ring], (slot, other), 1, 2, dracorune={slot: DRACORUNE},
                                      transcendence={other: self.life['id']})
                self.assertEqual({slot: (self.ring.id, DRACORUNE)}, minimal.dracorunes)
                self.assertEqual({other: (self.ring.id, self.life['id'])}, minimal.transcendences)
                self.assert_counted(minimal)

    def test_a_rune_the_dracorune_allows_still_goes_beside_it(self):
        for slot, other in SLOTS:
            with self.subTest(dracorune=slot):
                minimal = self.solved([self.ring], (slot, other), 1, 1, {'vit': 1},
                                      dracorune={slot: DRACORUNE}, exo={other: 'ap'})
                self.assertEqual({other: (self.ring.id, 'ap')}, minimal.placed_exos)
                self.assertEqual([slot], list(minimal.transcendences))
                self.assert_counted(minimal)

    def test_both_on_one_copy_leave_the_other_free(self):
        for slot, other in SLOTS:
            for lock, count in (({'exo': {slot: 'ap'}}, 1),
                                ({'transcendence': {slot: self.life['id']}}, 2)):
                with self.subTest(both=slot, lock=sorted(lock)):
                    minimal = self.solved([self.ring], (slot, other), 1, count,
                                          dracorune={slot: DRACORUNE}, **lock)
                    self.assertEqual({slot: (self.ring.id, DRACORUNE)}, minimal.dracorunes)
                    self.assertIn(other, minimal.transcendences)
                    self.assert_counted(minimal)

    def test_a_lone_locked_copy_leaves_the_other_ring_free(self):
        minimal = self.solved([self.ring, self.free], ('ring1',), 1, 2, {TARGET: 1, 'wis': 1},
                              dracorune={'ring1': DRACORUNE}, exo={'ring1': 'ap'})
        self.assertEqual({'ring1': (self.ring.id, 'ap')}, minimal.placed_exos)
        self.assertIn('ring2', minimal.transcendences)
        self.assert_counted(minimal)

    def test_a_free_dracorune_moves_no_locked_addition(self):
        stats = {'neutresper': 6, 'agi': 37}
        self.ring = piece('Ring', stats)
        blocked = beta_rune('agi', 1)
        first = 'resistance:neutral>water'
        weights = {'str': 20, 'agi': 1}
        for slot, other in SLOTS:
            for case, locks in (('rune', {'transcendence': {other: blocked['id']}}),
                                ('exo', {'exo': {slot: 'ap'}})):
                with self.subTest(dracorune=slot, case=case):
                    minimal = self.solved([self.ring], (slot, other), 2, 2, weights,
                                          dracorune={slot: first}, **locks)
                    self.assertEqual((self.ring.id, first), minimal.dracorunes[slot])
                    if case == 'rune':
                        self.assertEqual((self.ring.id, blocked['id']), minimal.transcendences[other])
                    else:
                        self.assertEqual({slot: (self.ring.id, 'ap')}, minimal.placed_exos)
                    self.assert_counted(minimal)
