# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set that already acts with one piece counts on the sheet, its sources and its score as it does in the search."""

from django.test import SimpleTestCase

from chardata.item_exchange import _set_bonus_score
from chardata.solution_result import stat_sources
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure, set_current_game_version


class ABonusOfASinglePieceOfASetShowsTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus2')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.structure = get_structure('dofus2')
        self.set = next(one for one in self.structure.get_sets_list() if one.bonus_per_num_items.get(1))
        self.key, self.value = next(iter(self.set.bonus_per_num_items[1].items()))
        self.piece = next(item for item in self.structure.get_available_items_list()
                          if item.set == self.set.id)

    def sheet(self):
        input_ = {'options': {}, 'base_stats_by_attr': {}, 'char_level': 200, 'locked_equips': {},
                  'origin': 'generated'}
        return model_result_from_minimal(ModelResultMinimal.from_item_id_list([self.piece.id], input_, {}))

    def test_the_total_holds_the_bonus(self):
        sheet = self.sheet()
        own = sum(value for stat_id, value in self.piece.stats
                  if self.structure.get_stat_by_id(stat_id).key == self.key)
        self.assertEqual(own + self.value, sheet.get_stats_gear()[self.key])
        self.assertEqual([], sheet.sets)

    def test_the_sources_name_the_set(self):
        self.assertIn((self.value, 'set'), [(source['value'], source['kind'])
                                            for source in stat_sources(self.sheet())[self.key]])

    def test_an_exchange_weighs_it(self):
        self.assertEqual(2 * self.value, _set_bonus_score(self.structure, self.set.id, 1, {self.key: 2}))
