# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""At the folder limit the inventory says so where the new folder form stands, and gives the form back once there is room."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_view import LOCALIZED_UI, MAX_FOLDERS_PER_VERSION
from chardata.models import InventoryFolder

FORM = 'class="inv-folder-form"'


class AFullInventorySaysSoTests(TestCase):

    def test_the_limit_is_said_in_five_languages(self):
        owner = User.objects.create_user('collector', password='x')
        self.client.force_login(owner)
        InventoryFolder.objects.bulk_create(
            InventoryFolder(user=owner, name='Stock %d' % number, game_version='dofus3')
            for number in range(MAX_FOLDERS_PER_VERSION - 1))
        self.assertContains(self.client.get('/inventory/'), FORM)
        self.client.post('/inventory/folder/add/', {'name': 'The last'})
        for language, text in LOCALIZED_UI.items():
            with self.subTest(language=language):
                page = self.client.get('/inventory/' if language == 'en' else '/%s/inventory/' % language)
                self.assertNotContains(page, FORM)
                self.assertContains(page, text['folders_full'] % MAX_FOLDERS_PER_VERSION, html=True)
        InventoryFolder.objects.filter(name='The last').delete()
        self.assertContains(self.client.get('/inventory/'), FORM)
