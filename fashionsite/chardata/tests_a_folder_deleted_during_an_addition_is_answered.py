# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece added to a folder that another tab deletes at that moment is refused like any missing folder."""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import TransactionTestCase

from chardata import inventory_view
from chardata.models import InventoryFolder, InventoryItem

LOCKER = 12623


class AFolderDeletedDuringAnAdditionTests(TransactionTestCase):

    def setUp(self):
        self.user = User.objects.create_user('twotabs', 'twotabs@example.test', 'pw')
        self.folder = InventoryFolder.objects.create(user=self.user, name='Bank')
        self.client.force_login(self.user)

    def test_the_addition_is_refused_and_nothing_is_kept(self):
        create = InventoryItem.objects.create

        def delete_first(**fields):
            InventoryFolder.objects.filter(pk=self.folder.pk).delete()
            return create(**fields)

        with patch.object(inventory_view.InventoryItem.objects, 'create', side_effect=delete_first):
            answer = self.client.post('/inventory/add/', {'folder_id': self.folder.id, 'item_id': LOCKER})
        self.assertEqual((400, {'ok': False, 'error': 'folder'}), (answer.status_code, answer.json()))
        self.assertFalse(InventoryItem.objects.exists())

    def test_the_folder_is_held_before_its_pieces_are_deleted(self):
        InventoryItem.objects.create(folder=self.folder, item_id=LOCKER)
        written = []

        def note(execute, sql, params, many, context):
            if 'chardata_inventory' in sql:
                written.append(sql)
            return execute(sql.replace(' FOR UPDATE', ''), params, many, context)

        with patch.object(connection.features, 'has_select_for_update', True), connection.execute_wrapper(note):
            self.client.post('/inventory/folder/delete/', {'folder_id': self.folder.id})
        self.assertIn(' FOR UPDATE', written[0])
        self.assertFalse(InventoryFolder.objects.exists())
