# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece read from a text or a screenshot stays on the page while other pieces are saved, until it is added or discarded."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

LOCKER = 12623
READ = """
    var saved = piece(%d), text = document.getElementById('inv-text-input');
    async function read(found) {
        answers.push({items: found ? [{id: 1, name: 'Mist Hat', level: 1, stats: []}] : []});
        text.value = 'Mist Hat';
        document.getElementById('inv-text-read').click();
        await settled();
    }
    async function save() {
        saved.edit.click();
        saved.save().click();
        await settled();
    }
"""


@skipIf(NODE is None, 'node is not installed')
class APieceReadTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('reader', password='pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.card = InventoryItem.objects.create(folder=folder, item_id=LOCKER).id
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id).content.decode('utf-8')

    def run_page(self, body):
        return run_on_page(self.page, READ % self.card + body, [self.card])

    def test_the_page_waits_until_the_read_piece_is_added(self):
        self.assertEqual([0, 1], self.run_page("""
            await read(true);
            await save();
            var waited = reloads;
            document.getElementById('inv-ocr-add').click();
            await settled();
            return [waited, reloads];
        """))

    def test_a_refused_addition_still_holds_the_page(self):
        self.assertEqual(0, self.run_page("""
            await read(true);
            answers.push({ok: false});
            document.getElementById('inv-ocr-add').click();
            await settled();
            await save();
            return reloads;
        """))

    def test_discarding_the_read_piece_reads_the_page_again(self):
        self.assertEqual([0, 1], self.run_page("""
            await read(true);
            await save();
            var waited = reloads;
            text.value = ' ';
            document.getElementById('inv-text-read').click();
            await settled();
            return [waited, reloads];
        """))

    def test_a_text_without_a_known_piece_does_not_hold_the_page(self):
        self.assertEqual(1, self.run_page("await read(false); await save(); return reloads;"))

    def test_another_piece_read_during_the_addition_is_kept(self):
        self.assertEqual(0, self.run_page("""
            await read(true);
            document.getElementById('inv-ocr-add').click();
            answers.push({items: [{id: 2, name: 'Fog Hat', level: 1, stats: []}]});
            document.getElementById('inv-text-read').click();
            await settled();
            return reloads;
        """))
