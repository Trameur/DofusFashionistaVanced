# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Once a piece is removed, both counts follow, the focus goes to the next piece and an emptied folder says it is empty."""
import re
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

LOCKER = 12623


@skipIf(NODE is None, 'node is not installed')
class RemovingAPieceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('remover', 'remover@example.test', 'pw')
        self.folder = InventoryFolder.objects.create(user=self.user, name='Bank')
        self.client.force_login(self.user)

    def page(self):
        return self.client.get('/inventory/?folder=%d' % self.folder.id).content.decode('utf-8')

    def empty_text(self, page):
        return re.search(r'<p [^>]*id="inv-empty"[^>]*>', page).group(0)

    def test_the_counts_the_focus_and_the_empty_text_follow(self):
        first, second = [InventoryItem.objects.create(folder=self.folder, item_id=LOCKER).id for _ in range(2)]
        page = self.page()
        self.assertIn('Bank (<span id="inv-items-count">2</span>)', page)
        self.assertIn(' hidden', self.empty_text(page))
        seen = run_on_page(page, """
            var found = [];
            for (var id of [%d, %d]) {
                piece(id).remove.focus();
                piece(id).remove.click();
                await settled();
                found.push([String(document.getElementById('inv-items-count').textContent),
                    String(document.querySelector('.inv-folder-selected .inv-folder-count').textContent),
                    document.getElementById('inv-empty').hidden,
                    document.activeElement.className]);
            }
            return found;
        """ % (first, second), [first, second])
        self.assertEqual([['1', '1', True, 'inv-edit'], ['0', '0', False, 'inv-folder-selected']], seen)

    def test_an_empty_folder_shows_its_text(self):
        self.assertNotIn(' hidden', self.empty_text(self.page()))
