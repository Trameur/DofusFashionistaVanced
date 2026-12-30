# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The page is read again after a save only once no other open piece holds rolls that are not saved."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

LOCKER = 12623
TWO_OPEN = """
    var one = piece(%d), two = piece(%d);
    one.edit.click();
    two.edit.click();
    one.fields()[0].value = 3;
"""


@skipIf(NODE is None, 'node is not installed')
class SavingOnePieceTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('twoeditors', 'twoeditors@example.test', 'pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.cards = [InventoryItem.objects.create(folder=folder, item_id=LOCKER).id for _ in range(2)]
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id).content.decode('utf-8')

    def run_page(self, body):
        return run_on_page(self.page, TWO_OPEN % tuple(self.cards) + body, self.cards)

    def test_the_page_waits_for_the_other_piece_and_says_the_first_is_saved(self):
        self.assertEqual([0, '5', 'Saved', 1, 2], self.run_page("""
            two.fields()[0].value = 5;
            one.save().click();
            await settled();
            var waited = [reloads, two.fields()[0].value, one.card.querySelector('.inv-feedback').textContent];
            two.save().click();
            await settled();
            return waited.concat(reloads, sent.length);
        """))

    def test_closing_the_other_piece_reads_the_page_again(self):
        self.assertEqual([0, 1], self.run_page("""
            two.fields()[0].value = 5;
            one.save().click();
            await settled();
            var waited = reloads;
            two.cancel().click();
            await settled();
            return [waited, reloads];
        """))

    def test_a_piece_open_and_untouched_does_not_hold_the_page(self):
        self.assertEqual(1, self.run_page("one.save().click(); await settled(); return reloads;"))

    def test_closing_a_piece_when_nothing_was_saved_leaves_the_page(self):
        self.assertEqual(0, self.run_page("two.cancel().click(); await settled(); return reloads;"))
