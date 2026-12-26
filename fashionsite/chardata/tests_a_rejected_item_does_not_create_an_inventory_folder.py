from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import InventoryFolder


class InventoryFolderAdditionTests(TestCase):

    def test_an_unknown_item_leaves_room_to_add_a_real_item_with_the_same_folder_name(self):
        owner = User.objects.create_user('paper-gear-collector')
        self.client.force_login(owner)
        item_id = 301
        structure = Mock()
        structure.get_item_by_id.side_effect = {item_id: SimpleNamespace(id=item_id)}.get
        with (
            patch('chardata.inventory_view.get_structure', return_value=structure),
            patch('chardata.inventory_view.rolls_out_of_reach', return_value={}),
        ):
            rejected = self.client.post('/inventory/add/', {
                'new_folder_name': 'Paper gear', 'item_id': 999999999,
            })
            self.assertEqual(400, rejected.status_code)
            self.assertEqual('item', rejected.json()['error'])
            self.assertFalse(InventoryFolder.objects.filter(user=owner).exists())

            accepted = self.client.post('/inventory/add/', {
                'new_folder_name': 'Paper gear', 'item_id': item_id,
            })
        self.assertEqual(200, accepted.status_code)
        folder = InventoryFolder.objects.get(user=owner, name='Paper gear')
        self.assertEqual(folder.pk, accepted.json()['folder_id'])
        self.assertEqual(item_id, folder.items.get().item_id)
