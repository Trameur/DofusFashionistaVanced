# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""The page that lists the pieces a slot of a Wakfu build can take."""

from chardata import wakfu_build_options
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.structure import get_structure

EPIC = 7


class ThePiecesOfASlotTests(ResultPageCase):
    def page(self, query='', slot='HEAD'):
        response = self.client.get(self.path('itemexchange') + '?slot=' + slot + query)
        self.assertEqual(200, response.status_code)
        return response

    def test_only_the_main_weapon_picker_warns_about_the_off_hand(self):
        for slot in ('FIRST_WEAPON', 'SECOND_WEAPON', 'HEAD'):
            with self.subTest(slot=slot):
                page = self.page(slot=slot).content.decode('utf-8')
                self.assertEqual(slot == 'FIRST_WEAPON', 'A two-handed weapon removes your '
                                 'off-hand item. It may return when you switch back.' in page)
                self.assertEqual(slot != 'FIRST_WEAPON', 'The other pieces stay.' in page)

    def test_the_piece_worn_is_shown_with_its_lines_and_cannot_be_picked(self):
        worn = get_structure('wakfu').get_item_by_id(self.stored.item_per_slot['HEAD'])
        response = self.page('&q=zzzz')
        self.assertEqual(worn.id, response.context['worn_piece']['id'])
        self.assertTrue(response.context['worn_piece']['lines'])
        page = response.content.decode('utf-8')
        self.assertIn(worn.name, page)
        self.assertNotIn('name="item_id"', page)

    def test_an_empty_slot_shows_no_piece_worn(self):
        page = self.page(slot='LEGS').content.decode('utf-8')
        self.assertNotIn('Worn now', page)

    def test_the_rarities_the_build_leaves_out_are_named_and_not_offered(self):
        def rarities():
            response = self.page()
            pages = response.context['items_page'].paginator.num_pages
            found = {one['rarity'] for number in range(1, pages + 1)
                     for one in self.page('&page=%d' % number).context['items_page'].object_list}
            return found, response.content.decode('utf-8')
        choices = self.choices()
        found, page = rarities()
        self.assertGreater(len(found), 1)
        dropped = max(found)
        wakfu_build_options.store(self.char, wakfu_build_options.dataclasses.replace(
            choices, rarities_out=tuple(sorted({*choices.rarities_out, dropped}))))
        left, page = rarities()
        self.assertEqual(found - {dropped}, left)
        self.assertIn('Not shown, because your choices leave them out:', page)
