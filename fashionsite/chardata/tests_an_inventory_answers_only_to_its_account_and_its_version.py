# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Folders, pieces and saved rolls are read and changed only by the account that owns them, in the version they belong to."""
import json

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import InventoryFolder, InventoryItem
from fashionistapulp.structure import get_structure

LOCKER = 12623


class _Inventory(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('invowner', 'invowner@example.test', 'pw')
        self.stranger = User.objects.create_user('invother', 'invother@example.test', 'pw')
        self.folder = InventoryFolder.objects.create(
            user=self.owner, name='Main bank', game_version='dofus3')
        self.piece = InventoryItem.objects.create(
            folder=self.folder, item_id=LOCKER, custom_stats=json.dumps({'vit': 7}))

    def post(self, user, path, **fields):
        self.client.force_login(user)
        return self.client.post(path, fields)

    def rolls(self):
        self.piece.refresh_from_db()
        return json.loads(self.piece.custom_stats or '{}')


class AStrangerCannotTouchAnInventoryTests(_Inventory):

    def test_a_folder_is_deleted_by_its_owner_only(self):
        self.post(self.stranger, '/inventory/folder/delete/', folder_id=self.folder.id)
        self.assertTrue(InventoryFolder.objects.filter(pk=self.folder.pk).exists())
        self.post(self.owner, '/inventory/folder/delete/', folder_id=self.folder.id)
        self.assertFalse(InventoryFolder.objects.filter(pk=self.folder.pk).exists())

    def test_a_piece_is_removed_by_its_owner_only(self):
        self.post(self.stranger, '/inventory/remove/', id=self.piece.id)
        self.assertTrue(InventoryItem.objects.filter(pk=self.piece.pk).exists())
        self.post(self.owner, '/inventory/remove/', id=self.piece.id)
        self.assertFalse(InventoryItem.objects.filter(pk=self.piece.pk).exists())

    def test_rolls_are_changed_by_their_owner_only(self):
        answer = self.post(self.stranger, '/inventory/update/', id=self.piece.id,
                           stats=json.dumps({'vit': 1}))
        self.assertEqual(400, answer.status_code)
        self.assertEqual({'vit': 7}, self.rolls())
        self.post(self.owner, '/inventory/update/', id=self.piece.id,
                  stats=json.dumps({'vit': 9}))
        self.assertEqual({'vit': 9}, self.rolls())

    def test_a_piece_is_added_by_the_folder_owner_only(self):
        answer = self.post(self.stranger, '/inventory/add/', folder_id=self.folder.id,
                           item_id=LOCKER)
        self.assertEqual(400, answer.status_code)
        self.assertEqual(1, self.folder.items.count())
        answer = self.post(self.owner, '/inventory/add/', folder_id=self.folder.id,
                           item_id=LOCKER, stats=json.dumps({'vit': 5}))
        self.assertEqual(200, answer.status_code)
        self.assertEqual({'vit': 5},
                         json.loads(self.folder.items.order_by('-id').first().custom_stats))

    def test_an_account_lists_its_own_folders_only(self):
        self.client.force_login(self.stranger)
        self.assertEqual([], self.client.get('/inventory/folders/').json()['folders'])
        self.assertNotContains(self.client.get('/inventory/'), 'Main bank')
        self.client.force_login(self.owner)
        self.assertEqual(['Main bank'], [one['name'] for one in
                         self.client.get('/inventory/folders/').json()['folders']])


class AnInventoryStaysInItsVersionTests(_Inventory):

    def test_the_folder_is_not_listed_nor_filled_nor_deleted_from_another_version(self):
        self.client.force_login(self.owner)
        self.assertEqual([], self.client.get('/retro/inventory/folders/').json()['folders'])
        piece = next(iter(get_structure('retro').items_dict.values()))
        answer = self.post(self.owner, '/retro/inventory/add/', folder_id=self.folder.id,
                           item_id=piece.id)
        self.assertEqual('folder', answer.json()['error'])
        self.assertEqual(1, self.folder.items.count())
        self.post(self.owner, '/retro/inventory/folder/delete/', folder_id=self.folder.id)
        self.assertTrue(InventoryFolder.objects.filter(pk=self.folder.pk).exists())

    def test_a_piece_is_not_removed_nor_changed_from_another_version(self):
        self.post(self.owner, '/retro/inventory/remove/', id=self.piece.id)
        self.assertTrue(InventoryItem.objects.filter(pk=self.piece.pk).exists())
        answer = self.post(self.owner, '/retro/inventory/update/', id=self.piece.id,
                           stats=json.dumps({'vit': 9}))
        self.assertEqual(400, answer.status_code)
        self.assertEqual({'vit': 7}, self.rolls())
