# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""The relics and epics the game's data does not limit to one, on the set and on an exchange."""

from chardata import wakfu_solution_page
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces
from fashionistapulp.structure import get_structure

# The Ushbelt is a relic without the client's "only one" property, the two others have it
USHBELT = 33524
NOTE = 'these do not count toward the limit of one'


class TheLimitOfOneTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        self.char.level = 245
        self.char.save()

    def counted(self, kind, position):
        """A piece of this slot that counts toward the limit of its kind."""
        fits = self.structure.get_type_positions()
        return min((item for item in self.structure.get_available_items_list()
                    if (item.type, position) in fits and item.level > 100
                    and wakfu_solution_page.limited_kind(self.structure, item.id) == kind),
                   key=lambda one: one.id)

    def wearing(self, **worn):
        self.stored = make_solution(self.char, item_per_slot={**pieces(200), **worn})
        set_minimal_solution(self.char, self.stored)

    def test_a_relic_the_data_lets_by_is_named_beside_another_relic(self):
        self.wearing(BELT=USHBELT)
        self.assertNotIn(NOTE, self.text())
        self.wearing(BELT=USHBELT, HEAD=self.counted('relic', 'HEAD').id)
        for path in (self.path('solution'), self.path('itemexchange') + '?slot=NECK'):
            with self.subTest(path=path):
                page = self.text(path)
                self.assertIn(NOTE + ' relic: Ushbelt</p>', ' '.join(page.split()))

    def test_an_exchange_that_would_wear_a_second_relic_is_refused_before_any_search(self):
        for kind, reason in (('relic', 'only one relic at a time'),
                             ('epic', 'only one epic at a time')):
            with self.subTest(kind=kind):
                held, wanted = self.counted(kind, 'HEAD'), self.counted(kind, 'NECK')
                self.wearing(HEAD=held.id)
                with self.solving(self.stored) as run:
                    response = self.client.post(self.path('exchange'),
                                                {'slot': 'NECK', 'item_id': wanted.id}, follow=True)
                self.assertEqual(0, run.call_count)
                self.assertIn(reason, response.content.decode('utf-8'))
                self.assertEqual(self.stored.item_per_slot, self.held().item_per_slot)
                page = self.text(self.path('itemexchange') + '?slot=NECK&q=' + wanted.name)
                self.assertIn('Only one %s at a time. Change this one first:' % kind, page)
                self.assertNotIn('value="%d"' % wanted.id, page)

    def test_a_relic_takes_the_place_of_the_relic_of_its_own_slot(self):
        self.wearing(HEAD=self.counted('relic', 'HEAD').id)
        other = max((item for item in self.structure.get_available_items_list()
                     if item.type == self.counted('relic', 'HEAD').type
                     and wakfu_solution_page.limited_kind(self.structure, item.id) == 'relic'),
                    key=lambda one: one.id)
        with self.solving(self.stored) as run:
            self.client.post(self.path('exchange'), {'slot': 'HEAD', 'item_id': other.id})
        self.assertEqual(1, run.call_count)
