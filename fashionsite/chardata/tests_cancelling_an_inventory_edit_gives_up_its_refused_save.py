# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Cancel closes the notice of a refused save of that piece and keeps the one of another piece."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

LOCKER = 12623
REFUSED = """
    var one = piece(%d), two = piece(%d), notice = document.getElementById('inv-unsaved');
    var names = document.getElementById('inv-unsaved-what');
    var refusal = {ok: false, error: 'rolls', message: 'Too high'};
    one.edit.click();
    two.edit.click();
"""


@skipIf(NODE is None, 'node is not installed')
class CancelledEditTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('cancels', 'cancels@example.test', 'pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.cards = [InventoryItem.objects.create(folder=folder, item_id=LOCKER).id for _ in range(2)]
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id).content.decode('utf-8')

    def run_page(self, body):
        return run_on_page(self.page, REFUSED % tuple(self.cards) + body, self.cards)

    def test_the_notice_of_the_cancelled_piece_goes(self):
        self.assertEqual([False, True], self.run_page("""
            answers.push(refusal);
            one.save().click();
            await settled();
            var before = notice.hidden;
            one.cancel().click();
            return [before, notice.hidden];
        """))

    def test_the_notice_of_the_other_piece_stays(self):
        shown, names = self.run_page("""
            answers.push(refusal, refusal);
            one.save().click();
            await settled();
            two.save().click();
            await settled();
            one.cancel().click();
            return [!notice.hidden, names.textContent];
        """)
        self.assertTrue(shown)
        self.assertIn('Piece %d' % self.cards[1], names)
        self.assertNotIn('Piece %d' % self.cards[0], names)
