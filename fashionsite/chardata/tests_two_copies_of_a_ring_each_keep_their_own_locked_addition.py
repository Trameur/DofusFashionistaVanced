# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two copies of a ring locked with their own exo, transcendence rune or Dracorune each keep it on their slot after a solve."""

from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure

from chardata.dracorune_fixtures import (NOT_ASKED, BetaModelTestCase, SmallModel, element_key,
                                         element_move, piece, stat_value)
from chardata.transcendence_fixtures import beta_rune, exo_input, exo_value, plain_piece

SOURCE, TARGET = element_move()
DRACORUNE = element_key(SOURCE, TARGET)


class TwoCopiesOfARingEachKeepTheirOwnLockedAdditionTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.ring = plain_piece('Ring', {})
        self.model = SmallModel([self.ring])
        self.life = beta_rune('vit', 1)
        self.blocked = beta_rune(TARGET, 1)

    def solved(self, exos=None, runes=None, dracorunes=None, weights=None, runes_allowed=None,
               slots=('ring1', 'ring2'), **options):
        found = exo_input(weights or {'wis': 1}, NOT_ASKED, runes_allowed, **options)
        found.locked_equips = {slot: self.ring.id for slot in slots}
        for key, locks in (('exo_locks', exos), ('transcendence_locks', runes),
                           ('dracorune_locks', dracorunes)):
            if locks:
                found.options[key] = locks
        minimal = self.solve(self.model, found)
        self.assertEqual([self.ring.id] * 2,
                         [minimal.item_per_slot[slot] for slot in ('ring1', 'ring2')])
        return minimal

    def exo(self, key):
        return (self.ring.id, key)

    def test_each_copy_keeps_its_own_exo(self):
        for first, second in (('ap', 'mp'), ('mp', 'ap'), ('range', 'ap')):
            with self.subTest(ring1=first, ring2=second):
                minimal = self.solved({'ring1': first, 'ring2': second})
                self.assertEqual({'ring1': self.exo(first), 'ring2': self.exo(second)},
                                 minimal.placed_exos)
                self.assertEqual([1, 1], [exo_value(self.model, key) for key in (first, second)])

    def test_two_locks_on_one_stat_still_give_one_point(self):
        minimal = self.solved({'ring1': 'ap', 'ring2': 'ap'})
        self.assertEqual([self.exo('ap')], list(minimal.placed_exos.values()))
        self.assertEqual(1, stat_value(self.model, 'ap'))

    def test_the_exo_the_solver_adds_goes_on_the_other_copy(self):
        for slot, other in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(slot=slot):
                minimal = self.solved({slot: 'mp'}, weights={'ap': 1000, 'vit': 1}, ap_exo=True)
                self.assertEqual({slot: self.exo('mp'), other: self.exo('ap')},
                                 minimal.placed_exos)

    def test_a_lock_on_the_second_copy_alone_stays_there(self):
        self.model = SmallModel([plain_piece('Ring', {'wis': 10})])
        minimal = self.solved({'ring2': 'mp'}, slots=('ring2',))
        self.assertEqual({'ring2': self.exo('mp')}, minimal.placed_exos)

    def test_each_copy_keeps_its_own_transcendence_rune(self):
        other = beta_rune('str', 1)
        for first, second in ((self.life, other), (other, self.life), (self.life, self.life)):
            with self.subTest(ring1=first['id'], ring2=second['id']):
                minimal = self.solved(runes={'ring1': first['id'], 'ring2': second['id']})
                self.assertEqual({'ring1': self.exo(first['id']), 'ring2': self.exo(second['id'])},
                                 minimal.transcendences)

    def test_an_exo_and_a_rune_each_keep_their_copy(self):
        for exo_slot, rune_slot in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(exo=exo_slot):
                minimal = self.solved({exo_slot: 'range'}, {rune_slot: self.life['id']})
                self.assertEqual({exo_slot: self.exo('range')}, minimal.placed_exos)
                self.assertEqual({rune_slot: self.exo(self.life['id'])}, minimal.transcendences)

    def test_two_locked_runes_on_the_ap_give_one(self):
        rune = beta_rune('ap', 4)
        minimal = self.solved(runes={'ring1': rune['id'], 'ring2': rune['id']})
        self.assertEqual([self.exo(rune['id'])], list(minimal.transcendences.values()))
        self.assertEqual(1, stat_value(self.model, 'ap'))

    def with_dracorunes(self):
        self.ring = piece('Ring', {SOURCE: 10})
        self.model = SmallModel([self.ring])

    def test_a_locked_dracorune_blocks_the_rune_of_its_own_copy_only(self):
        self.with_dracorunes()
        for slot, other in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(dracorune=slot):
                minimal = self.solved(runes={other: self.blocked['id']},
                                      dracorunes={slot: DRACORUNE}, runes_allowed=1)
                self.assertEqual({slot: self.exo(DRACORUNE)}, minimal.dracorunes)
                self.assertEqual({other: self.exo(self.blocked['id'])}, minimal.transcendences)
                minimal = self.solved(runes={slot: self.blocked['id']},
                                      dracorunes={slot: DRACORUNE}, runes_allowed=1)
                self.assertEqual({slot: self.exo(DRACORUNE)}, minimal.dracorunes)
                self.assertFalse(minimal.transcendences)

    def test_each_copy_keeps_its_own_dracorune(self):
        self.with_dracorunes()
        keys = [variant.key for variant in self.model.dracorune_candidates[self.ring.id]][:2]
        for first, second in (keys, keys[::-1]):
            with self.subTest(ring1=first, ring2=second):
                minimal = self.solved(dracorunes={'ring1': first, 'ring2': second},
                                      runes_allowed=2)
                self.assertEqual({'ring1': self.exo(first), 'ring2': self.exo(second)},
                                 minimal.dracorunes)

    def test_a_locked_exo_leaves_the_added_rune_the_copy_its_dracorune_allows(self):
        self.with_dracorunes()
        minimal = ModelResultMinimal({'ring1': self.ring.id, 'ring2': self.ring.id}, {}, None)
        for slot, other in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(exo=slot):
                minimal.place_additions([(self.ring.id, DRACORUNE)],
                                        [([self.ring.id], self.blocked['id'], TARGET)],
                                        [([self.ring.id], 'ap')], {'exo_locks': {slot: 'ap'}})
                self.assertEqual({slot: self.exo('ap')}, minimal.placed_exos)
                self.assertEqual({slot: self.exo(DRACORUNE)}, minimal.dracorunes)
                self.assertEqual({other: self.exo(self.blocked['id'])}, minimal.transcendences)

    def test_a_dracorune_the_solver_adds_leaves_the_locked_rune_on_its_copy(self):
        self.with_dracorunes()
        weights = {TARGET: 100, 'vit': 1}
        for slot, other in (('ring1', 'ring2'), ('ring2', 'ring1')):
            with self.subTest(rune=slot):
                minimal = self.solved(runes={slot: self.blocked['id']}, weights=weights,
                                      runes_allowed=1)
                self.assertEqual({slot: self.exo(self.blocked['id'])}, minimal.transcendences)
                self.assertEqual({other: self.exo(DRACORUNE)}, minimal.dracorunes)

    def test_the_sheet_shows_each_locked_addition(self):
        ring = get_structure('beta').get_item_by_id(self.ring.id)
        self.ring, self.model = ring, SmallModel([ring])
        minimal = self.solved({'ring1': 'mp', 'ring2': 'ap'})
        result = model_result_from_minimal(minimal)
        self.assertEqual({'ring1': 'mp', 'ring2': 'ap'},
                         {item.slot: item.assumed_exo for item in result.item_list
                          if item.item_added and item.assumed_exo})
