# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""With several copies of an item in a folder, the one added last is the one a build wears, its rolls saved or not, as the inventory guide says."""

import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from chardata.inventory_solver import get_inventory_stat_overrides
from chardata.models import InventoryFolder, InventoryItem
from fashionistapulp.structure import get_structure, set_current_game_version


class TheCopyAddedLastGivesItsRollsTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        self.hat = next(item for item in structure.get_available_items_list()
                        if structure.get_type_name_by_id(item.type) == 'Hat')
        self.vitality = structure.get_stat_by_key('vit').id
        owner = User.objects.create_user('copies', 'copies@bag.test', 'pw-42-solid')
        self.folder = InventoryFolder.objects.create(user=owner, name='mine', game_version='dofus3')

    def rolls_of(self, *copies):
        self.folder.items.all().delete()
        for vitality in copies:
            InventoryItem.objects.create(
                folder=self.folder, item_id=self.hat.id,
                custom_stats=json.dumps({'vit': vitality}) if vitality else '')
        return get_inventory_stat_overrides(self.folder).get(self.hat.id)

    def test_a_plain_copy_added_last_drops_the_rolls_of_the_first(self):
        self.assertIsNone(self.rolls_of(50, None))

    def test_the_rolls_added_last_are_kept(self):
        self.assertEqual({self.vitality: 60}, self.rolls_of(50, 60))
        self.assertEqual({self.vitality: 60}, self.rolls_of(None, 60))

    def test_copies_added_at_the_same_time_follow_the_order_they_were_saved_in(self):
        self.rolls_of(50, None)
        self.folder.items.update(added_time=timezone.now())
        self.assertEqual({}, get_inventory_stat_overrides(self.folder))
