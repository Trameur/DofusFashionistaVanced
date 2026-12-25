# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro ring already on the other hand keeps its warning in the swap list, beside the totals the build would have."""
from chardata.item_exchange import _get_difference, check_if_violates
from chardata.min_stats import set_min_stats
from chardata.solution import get_solution
from chardata.tests_the_swap_list_puts_the_refused_pieces_last import _AFullSwapList
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
from fashionistapulp.structure import get_structure


class ADoubledRetroRingShowsItsRealTotalsTests(_AFullSwapList):

    def test_the_difference_and_the_minimum_read_the_pair(self):
        char = self.build('retro', 60, vit=1)
        structure = get_structure('retro')
        weak, strong = (structure.get_item_by_name(name) for name in ('Mer Ring', 'Soft Treering'))
        vitality = structure.get_stat_by_key('vit').id
        lost = dict(strong.stats)[vitality] - dict(weak.stats)[vitality]
        self.assertGreater(lost, 0)
        self.wear(char, weak.id, strong.id)
        solution = get_solution(char)
        slot = next(one.slot for one in solution.item_list if one.item_added and one.id == strong.id)
        self.assertEqual('Ring', SLOT_NAME_TO_TYPE[slot])
        set_min_stats(char, {'Vitality': int(solution.stats_total['vit'])})
        self.assertIn('%d Vitality' % -lost, [line.text for line in _get_difference(weak, slot, char)])
        violations = {one.condition_type: one.cant_equip for one in check_if_violates(weak, slot, char)}
        self.assertIs(True, violations.get('repeated'))
        self.assertIn('min_eq', violations)
