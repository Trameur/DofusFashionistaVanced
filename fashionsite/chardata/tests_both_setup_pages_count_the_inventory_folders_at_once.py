# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.contrib.auth.models import User
from django.test import RequestFactory

from chardata.models import InventoryFolder, InventoryItem
from chardata.options_view import _inventory_folders_for
from chardata.setup_options import _folders
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage


class BothSetupPagesCountTheInventoryFoldersAtOnceTests(_EditPage):

    def test_both_selectors_show_only_the_owners_folders_in_name_order(self):
        char = self.create('dofus3')
        request = RequestFactory().get('/setup/')
        request.user = self.owner
        other = User.objects.create(username='indigo-inventory')
        InventoryFolder.objects.create(user=other, name='Indigo', game_version='dofus3')
        InventoryFolder.objects.create(user=self.owner, name='Amber', game_version='retro')
        expected = []
        for name, count in [('Willow', 3), ('Pine', 0), ('Birch', 1)]:
            folder = InventoryFolder.objects.create(user=self.owner, name=name, game_version='dofus3')
            InventoryItem.objects.bulk_create(
                [InventoryItem(folder=folder, item_id=1) for _ in range(count)])
            expected.insert(0, {'id': folder.pk, 'name': name, 'count': count})

        with self.assertNumQueries(1):
            self.assertEqual(expected, _folders(request, 'dofus3'))
        with self.assertNumQueries(1):
            self.assertEqual(expected, _inventory_folders_for(request, char))
        for path in ('/setup/', '/project/%d/' % char.pk):
            html = self.client.get(path).content.decode('utf-8')
            selector = re.search(r'<select\b[^>]*\bname="inventory_folder"[^>]*>(.*?)</select>', html, re.S)
            self.assertEqual(['Birch (1)', 'Pine (0)', 'Willow (3)'],
                             re.findall(r'<option[^>]*>(.*?)</option>', selector.group(1)))
        request.user = other
        with self.assertNumQueries(0):
            self.assertEqual([], _inventory_folders_for(request, char))
