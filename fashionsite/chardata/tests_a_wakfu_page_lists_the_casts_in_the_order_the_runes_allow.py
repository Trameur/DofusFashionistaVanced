# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The casts a page lists for a Huppermage can be played from the first to the last: the runes
used up on the way give back what the next casts take."""

import collections
import os

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_page_turn
from chardata import wakfu_spells_data as spells_data
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp import wakfu_sublimations, wakfu_turn

HUPPERMAGE, LEVEL = 19, 245
ELEMENTS = ('fire', 'water', 'earth', 'air')


class AWakfuPageListsTheCastsInAnOrderToPlayTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.char = make_char(self.owner, level=LEVEL, class_id=HUPPERMAGE, elements=ELEMENTS,
                              preset='damage_distance_single')

    def shown(self, name, wp, times):
        """[(spell id, casts)] of the turn a page lists for a set of so many WP."""
        totals = {'ap': 14, 'mp': 5, 'wp': wp, 'dmg_in_percent': 1000}
        set_minimal_solution(self.char, make_solution(
            self.char, class_id=HUPPERMAGE, elements=ELEMENTS, preset='damage_distance_single',
            item_per_slot={}, totals=totals, sheet_totals=totals))
        page = self.client.get(self.path(name)).context
        rows = page['turn']['casts'] if name == 'spells' else page['turn']
        index = spells_data.index('en')
        named = {index.spells[ident].name: ident for ident in index.by_breed[HUPPERMAGE]}
        return [(named[row['name']], row[times]) for row in rows]

    def test_every_cast_listed_can_be_paid_after_those_above_it(self):
        spells = wakfu_turn.SpellBook().spells(HUPPERMAGE, LEVEL)
        costs = {spell.id: spell for spell in spells}
        limits = wakfu_sublimations.cast_limits()
        for name, times in (('spells', 'times'), ('solution', 'count')):
            for wp in (2, 3, 6):
                with self.subTest(page=name, wp=wp):
                    gauge = wakfu_turn.class_gauge(spells, {'wp': wp})
                    after = gauge.start, frozenset()
                    rows = self.shown(name, wp, times)
                    casts = [ident for ident, count in rows for _cast in range(count)]
                    solved = wakfu_page_turn.turn_of_set(self.held()).turn
                    self.assertTrue(casts)
                    self.assertEqual(list(solved.casts), casts)
                    for ident in casts:
                        after = gauge.cast(ident, *after, costs[ident].wp)
                        self.assertIsNotNone(after)
                    for key in ('ap', 'mp', 'wp'):
                        self.assertLessEqual(sum(getattr(costs[ident], key) for ident in casts),
                                             solved.settings[key])
                    for ident, count in collections.Counter(casts).items():
                        if limits.get(ident) is not None:
                            self.assertLessEqual(count, limits[ident])

    def test_with_enough_wp_a_spell_has_one_row(self):
        for name, times in (('spells', 'times'), ('solution', 'count')):
            with self.subTest(page=name):
                idents = [ident for ident, _count in self.shown(name, 6, times)]
                self.assertEqual(len(set(idents)), len(idents))
