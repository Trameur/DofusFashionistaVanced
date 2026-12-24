# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import unittest

from fashionistapulp import wakfu_model, wakfu_runes, wakfu_sublimations
from fashionistapulp.structure import get_structure

ENIRIPSA = 7
LEVEL = 65
HELMET = 134
ABNEGATION = 7879
WEIGHTS = {'heal_in_percent': 1, 'dmg_in_percent': .1, 'final_heal_in_percent': 40}


class ARuneColourOffersOneNoSublimationWantsLowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.structure = get_structure('wakfu')
        heal = cls.structure.get_stat_by_key('heal_in_percent').id
        items = cls.structure.get_available_items_list()
        cls.forbidden = [
            item.id for item in items
            if not 50 <= item.level <= LEVEL or wakfu_runes.sockets_of(item) != 4
            or heal in dict(item.stats)
            or item.type != HELMET and wakfu_sublimations.special_kind(item) != 'epic']

    def build(self, **changes):
        return wakfu_model.WakfuBuild(
            self.structure, LEVEL, WEIGHTS, class_id=ENIRIPSA, runes='optimistic',
            full_set=False, forbidden=self.forbidden, passives='none', **changes)

    def test_a_set_under_abnegation_still_fills_its_blue_sockets(self):
        worn = self.build(sublimations='optimistic').build().solve()
        self.assertIn(ABNEGATION, {row[1] for row in worn.specials.values()})
        blue = [socket for sockets in worn.runes.values() for socket in sockets
                if socket.colour == wakfu_runes.BLUE]
        self.assertTrue(blue)
        self.assertEqual([], [socket for socket in blue if socket.rune is None])

    def test_a_build_without_sublimations_keeps_one_rune_a_colour(self):
        build = self.build(sublimations='none')
        build.build()
        offered = {}
        for position, ident, band in build._rune_columns:
            offered.setdefault((position, band, build._runes[ident].colour), []).append(ident)
        self.assertTrue(offered)
        self.assertEqual({1}, {len(runes) for runes in offered.values()})
