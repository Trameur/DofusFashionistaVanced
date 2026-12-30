# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu search kept to a folder wears nothing else, and says so when that gives no set."""

import time

from django.contrib.auth import get_user_model
from django.core.cache import cache

from chardata import wakfu_build_options, wakfu_search
from chardata.models import Char, InventoryFolder, InventoryItem
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, pieces
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure


class WakfuInventoryTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.folder = InventoryFolder.objects.create(
            user=self.owner, game_version='wakfu', name='Pandora')

    def own(self, *idents):
        for ident in idents:
            answer = self.client.post('/wakfu/inventory/add/', {
                'folder_id': self.folder.id, 'item_id': ident})
            self.assertTrue(answer.json()['ok'])

    def keep_to(self, folder):
        self.client.post(self.path('piecesource'), {'folder': folder})
        self.char.refresh_from_db()
        return wakfu_search.Search(self.char)

    def test_an_id_dofus_and_wakfu_share_is_read_in_the_game_of_the_page(self):
        dofus, wakfu = get_structure('dofus3'), get_structure('wakfu')
        shared = next(item for item in wakfu.get_available_items_list()
                      if item.id in dofus.items_dict
                      and dofus.items_dict[item.id].name != item.name)
        self.own(shared.id)
        card = self.client.get('/wakfu/inventory/').context['inventory_items'][0]['card']
        self.assertEqual(shared.name, card['name'])
        self.assertIn('/wakfu/encyclopedia/item/', card['url'])
        self.assertEqual([], self.client.get('/inventory/').context['folders'])

    def test_a_wakfu_id_dofus_lacks_is_added_and_a_dofus_id_wakfu_lacks_is_refused(self):
        dofus, wakfu = get_structure('dofus3').items_dict, get_structure('wakfu').items_dict
        self.own(next(ident for ident in wakfu if ident not in dofus))
        refused = self.client.post('/wakfu/inventory/add/', {
            'folder_id': self.folder.id,
            'item_id': next(ident for ident in dofus if ident not in wakfu)})
        self.assertEqual('item', refused.json()['error'])

    def test_the_page_carries_the_sentence_of_a_change_that_was_not_saved(self):
        self.assertIn('data-failed="Could not save"', self.text('/wakfu/inventory/'))

    def test_an_item_is_removed(self):
        self.own(pieces()['HEAD'])
        row = InventoryItem.objects.get()
        self.assertIn('data-wakfu-remove="%d"' % row.id, self.text('/wakfu/inventory/'))
        self.client.post('/wakfu/inventory/remove/', {'id': row.id})
        self.assertFalse(InventoryItem.objects.exists())

    def test_a_life_the_folder_cannot_bring_is_out_of_reach_and_the_closest_set_is_found(self):
        structure = get_structure('wakfu')
        keys = {stat.id: stat.key for stat in structure.get_stats_list()}
        worn = next(item for item in structure.get_available_items_list()
                    if item.level <= self.char.level
                    and 'dmg_fire_percent' in {keys[row[0]] for row in item.stats}
                    and not {'hp', 'hp_percent'} & {keys[row[0]] for row in item.stats}
                    and not getattr(item, 'state_conditions', ())
                    and item.id not in wakfu_sublimations.load().GEAR_STATES)
        self.own(worn.id)
        self.keep_to(self.folder.id)
        wakfu_build_options.change(
            self.char, minimums={'hp': 99999}, aptitudes=wakfu_build_options.APTITUDES_OFF,
            runes=wakfu_build_options.OFF, sublimations=wakfu_build_options.OFF,
            passives=wakfu_sublimations.NONE)
        cache.clear()
        with self.assertRaises(wakfu_search.NoSet) as none:
            wakfu_search.Search(self.char).run(time.monotonic() + 60)
        self.assertEqual(wakfu_search.INFEASIBLE, none.exception.cause)
        found = wakfu_search.closest(wakfu_search.Search(self.char), time.monotonic() + 60)
        self.assertEqual([worn.id], list(found.item_per_slot.values()))

    def test_a_search_kept_to_a_folder_forbids_every_other_piece_but_the_locked(self):
        worn = pieces()
        self.own(worn['HEAD'], worn['BELT'])
        wakfu_build_options.change(self.char, locked=((worn['NECK'], 'NECK'),))
        free = wakfu_search.Search(self.char)
        kept = self.keep_to(self.folder.id)
        everything = {item.id for item in get_structure('wakfu').get_items_list()}
        self.assertEqual({worn['HEAD'], worn['BELT'], worn['NECK']},
                         everything - set(kept.arguments['forbidden']))
        self.assertNotEqual(free.key, kept.key)
        self.assertIn('Only items from Pandora and locked pieces', self.text())
        self.assertEqual(free.key, self.keep_to('').key)

    def test_the_folder_of_somebody_else_falls_back_to_my_empty_inventory(self):
        other = get_user_model().objects.create_user('other', password='x')
        theirs = InventoryFolder.objects.create(user=other, game_version='wakfu', name='Theirs')
        empty = self.keep_to(self.folder.id).key
        self.assertEqual(empty, self.keep_to(theirs.id).key)

    def test_a_copy_of_a_build_kept_to_a_folder_is_free_for_the_one_who_copies(self):
        self.keep_to(self.folder.id)
        self.char.link_shared = True
        self.char.save()
        reader = get_user_model().objects.create_user('reader', password='x')
        self.client.force_login(reader)
        from chardata.encoded_char_id import encode_char_id
        self.client.post('/wakfu/duplicatesomeonesproject/%s/' % encode_char_id(self.char.id))
        copy = Char.objects.get(owner=reader)
        self.assertEqual(wakfu_search.Search(make_char(reader)).arguments['forbidden'],
                         wakfu_search.Search(copy).arguments['forbidden'])

    def test_a_folder_that_dresses_nobody_gives_the_reason_and_no_empty_set(self):
        set_minimal_solution(self.char, None)
        self.keep_to(self.folder.id)
        for minimums in ({}, {'hp': 5000}):
            with self.subTest(minimums=minimums):
                wakfu_build_options.change(self.char, minimums=minimums)
                answer = self.client.post(self.path('searchagain'), follow=True)
                self.assertTemplateUsed(answer, 'chardata/wakfu/no_set.html')
                self.assertContains(answer, 'The pieces in Pandora and your locked pieces cannot '
                                    'make a set with your other choices.')
                self.assertNotContains(answer, 'You asked for no minimum')
