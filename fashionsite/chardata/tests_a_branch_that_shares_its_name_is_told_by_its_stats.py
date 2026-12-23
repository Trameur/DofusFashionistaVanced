# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The two Gelano rings read apart by their stats, in the item search and on the inventory card."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.forgemagie_view import name_with_its_branch
from chardata.models import InventoryFolder, InventoryItem
from fashionistapulp.structure import get_structure


class ABranchThatSharesItsNameIsToldByItsStatsTests(TestCase):

    def test_the_search_and_the_card_give_each_ring_the_same_telling_name(self):
        owner = User.objects.create_user('ringer', 'ringer@test.local', 'pw-42-solid')
        self.client.force_login(owner)
        folder = InventoryFolder.objects.create(user=owner, name='mine', game_version='dofus3')
        found = {entry['id']: entry['name'] for entry in self.client.get(
            '/fr/forgemagie/items/', {'q': 'gelano', 'all_types': '1'}).json()['items']
            if entry['name'].startswith('Gelano') and entry['level'] == 60}
        self.assertEqual({'Gelano (1 PA)', 'Gelano (1 PA, 1 PM)'}, set(found.values()))
        for item_id in found:
            InventoryItem.objects.create(folder=folder, item_id=item_id)
        cards = self.client.get('/fr/inventory/').context['inventory_items']
        self.assertEqual(sorted(found.values()), sorted(card['name'] for card in cards))

    def test_branches_with_the_same_stats_keep_their_plain_name(self):
        structure = get_structure('dofus3')
        hat = structure.get_item_by_name('Tynril Hat')
        self.assertTrue(hat.or_conditions)
        self.assertEqual(structure.get_item_name_in_language(hat, 'fr'),
                         name_with_its_branch(structure, hat, 'fr'))
