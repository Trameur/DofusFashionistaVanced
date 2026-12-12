# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece swapped in with a Dracorune is worn draconized and saved in the shape a solve saves its runes."""

from chardata.dracorune_fixtures import (OPTIONS, BetaModelTestCase, element_key, element_move,
                                         eligible_items, runes, structure)
from fashionistapulp import dracorune_terms
from fashionistapulp.dofus_constants import STATS_NAMES, slots_for
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal


class ASwappedDracoruneIsStoredAsASolvedOneTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.source, self.target = element_move()
        self.key = element_key(self.source, self.target)
        self.hat = next(item for item in eligible_items('Hat')
                        if dracorune_terms.offers(item, self.key, structure(), runes())
                        and structure().get_item_by_id(item.id) is item)

    def empty_result(self):
        minimal = ModelResultMinimal(
            {slot: None for slot in slots_for('beta')},
            {'options': dict(OPTIONS), 'char_level': 200,
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
        return model_result_from_minimal(minimal)

    def lines(self, result_item):
        return dict(result_item.stats)

    def test_the_swapped_piece_wears_the_move(self):
        worn = self.empty_result().switch_item(self.hat, 'hat', None, dracorune=(self.key, runes()))
        self.assertEqual(self.key, worn.dracorune['key'])
        self.assertNotIn(self.source, self.lines(worn))
        self.assertIn(self.target, self.lines(worn))

    def test_the_saved_runes_are_the_ones_place_dracorunes_writes(self):
        result = self.empty_result()
        result.switch_item(self.hat, 'hat', None, dracorune=(self.key, runes()))
        saved = ModelResultMinimal.from_model_result(result)
        solved = ModelResultMinimal(dict(saved.item_per_slot), {}, None)
        solved.place_dracorunes([(self.hat.id, self.key)])
        self.assertEqual({'hat': (self.hat.id, self.key)}, saved.dracorunes)
        self.assertEqual(solved.dracorunes, saved.dracorunes)

    def test_the_saved_build_reads_back_draconized(self):
        result = self.empty_result()
        result.switch_item(self.hat, 'hat', None, dracorune=(self.key, runes()))
        again = model_result_from_minimal(ModelResultMinimal.from_model_result(result))
        hat = next(item for item in again.item_list if item.slot == 'hat')
        self.assertEqual(self.key, hat.dracorune['key'])
        self.assertEqual(self.lines(hat).get(self.target), result.stats_total.get(self.target))

    def test_a_key_the_lines_refuse_leaves_the_piece_plain(self):
        result = self.empty_result()
        worn = result.switch_item(self.hat, 'hat', None, dracorune=('element:no>such', runes()))
        self.assertIsNone(worn.dracorune)
        self.assertIsNone(ModelResultMinimal.from_model_result(result).dracorunes)

    def test_a_plain_swap_is_the_swap_it_always_was(self):
        plain = self.empty_result()
        worn = plain.switch_item(self.hat, 'hat')
        self.assertIsNone(worn.dracorune)
        self.assertEqual(dict(worn.base_stats), self.lines(worn))
        self.assertIsNone(ModelResultMinimal.from_model_result(plain).dracorunes)
