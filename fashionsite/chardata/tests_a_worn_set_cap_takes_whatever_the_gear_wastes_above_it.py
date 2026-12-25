# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A worn set that caps MP can waste any number of points: the gear stays wearable and counts the cap."""
from copy import deepcopy

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, bare, build_input, piece,
                                         stat_id, stat_value, structure)
from chardata.solver_guard import pulp_solver_required


@pulp_solver_required
class AWornSetCapTakesWhateverTheGearWastesTests(BetaModelTestCase):

    def test_a_locked_set_far_above_the_cap_is_solved(self):
        mp = stat_id('mp')
        found = structure()
        worn_set, cap = next((one, value) for one in found.get_sets_list()
                             for pieces, stat, value in one.max_caps if pieces == 2 and stat == mp)
        of_the_set = [bare(deepcopy(item), {'vit': 1}) for item in found.get_available_items_list()
                      if item.set == worn_set.id
                      and found.get_type_name_by_id(item.type) in ('Amulet', 'Cloak', 'Belt')][:2]
        worn_set = deepcopy(worn_set)
        worn_set.items = [item.id for item in of_the_set]
        for wasted in (1, 6, 7, 20):
            with self.subTest(wasted=wasted):
                boots = piece('Boots', {'mp': cap + wasted})
                worn = {found.get_type_name_by_id(item.type).lower(): item.id
                        for item in of_the_set + [boots]}
                model = SmallModel(of_the_set + [boots], [worn_set])
                self.solve(model, build_input({'vit': 1, 'mp': 1}, locked=worn))
                self.assertEqual(cap, stat_value(model, 'mp'))
