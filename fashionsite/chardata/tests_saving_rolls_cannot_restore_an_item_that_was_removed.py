from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import inventory_view
from chardata.models import InventoryFolder, InventoryItem


class InventoryRollsDuringRemovalTests(TestCase):

    def test_a_removed_item_returns_the_missing_item_response(self):
        player = User.objects.create_user('roll-keeper')
        self.client.force_login(player)
        folder = InventoryFolder.objects.create(user=player, name='Spare pieces')
        item = InventoryItem.objects.create(folder=folder, item_id=41)
        item_id = item.pk

        def remove_after_load(_game_version):
            InventoryItem.objects.filter(pk=item_id).delete()
            return Mock(get_stat_by_key=Mock(return_value=object()),
                        get_item_by_id=Mock(return_value=None))

        with patch.object(inventory_view, 'get_structure', side_effect=remove_after_load):
            response = self.client.post('/inventory/update/', {'id': item_id, 'stats': '{"str": 16}'})

        self.assertEqual(400, response.status_code)
        self.assertEqual({'ok': False}, response.json())
        self.assertTrue(InventoryFolder.objects.filter(pk=folder.pk).exists())
        self.assertFalse(folder.items.exists())
