# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A replacement that leaves a worn piece without any of its alternatives says so in the list, as the build page does once it is worn."""
import json

from chardata.solution import get_solution
from chardata.tests_the_swap_list_puts_the_refused_pieces_last import _AFullSwapList
from fashionistapulp.structure import get_structure

RING = "Professor Xa's Ring"
HAT = 'Tynril Hat'
TYPES = ('Hat', 'Cloak', 'Boots', 'Belt', 'Weapon', 'Shield', 'Ring')


class ThePickerAndTheBuildPageAgreeTests(_AFullSwapList):

    def lines(self, version, item):
        structure = get_structure(version)
        given = dict(item.stats)
        return tuple(given.get(structure.get_stat_by_key(key).id, 0) for key in ('ap', 'mp'))

    def plain(self, version, kind, wanted):
        return next((item for item in self.catalogue(version, kind, 200, lambda item: (
            not item.set and not item.or_conditions and not item.min_stats_to_equip
            and not item.max_stats_to_equip and self.lines(version, item) == wanted))), None)

    def dressed_at_the_limit(self, version, piece):
        """A build wearing the piece at 11 AP and 6 MP, its amulet giving neither."""
        char = self.build(version, 200, vit=1)
        self.wear(char, piece.id)
        totals = get_solution(char).stats_total
        short = {(1, 0): 11 - totals['ap'], (0, 1): 6 - totals['mp']}
        worn = [piece.id]
        for kind in TYPES:
            if kind == get_structure(version).get_type_name_by_id(piece.type):
                continue
            for gives in short:
                item = self.plain(version, kind, gives) if short[gives] > 0 else None
                if item is not None:
                    worn.append(item.id)
                    short[gives] -= 1
                    break
        self.wear(char, *worn)
        totals = get_solution(char).stats_total
        self.assertEqual((11, 6), (totals['ap'], totals['mp']))
        return char

    def on_the_build_page(self, char, slot, item_id):
        solution = get_solution(char)
        solution.switch_item(get_structure(char.game_version).get_item_by_id(item_id), slot)
        return sorted((one.item_name, one.stat_name) for worn in solution.item_list if worn.item_added
                      for one in solution.get_violations_on_item(worn) if one.condition_type == 'or')

    def test_every_amulet_of_the_list_says_what_the_build_page_would(self):
        for version, name in (('dofus2', RING), ('touch', RING), ('dofus3', HAT), ('beta', HAT)):
            with self.subTest(version=version):
                piece = get_structure(version).get_item_by_name(name)
                char = self.dressed_at_the_limit(version, piece)
                named = 0
                rows = self.whole(char, 'amulet')
                for item_id, _key, _refused, violations in rows:
                    said = sorted((one['item_name'], one['stat_name']) for one in violations
                                  if one['condition_type'] == 'or')
                    self.assertEqual(self.on_the_build_page(char, 'amulet', item_id), said)
                    named += piece.name in [name for name, _text in said]
                self.assertTrue(0 < named < len(rows))
