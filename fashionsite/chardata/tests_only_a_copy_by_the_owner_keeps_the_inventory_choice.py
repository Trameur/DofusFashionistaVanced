import pickle
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import projects_view
from chardata.encoded_char_id import encode_char_id
from chardata.char_blobs import read_char_blob
from chardata.models import Char, InventoryFolder
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build


class InventoryChoicesOnCopiesTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('set-author')
        self.reader = User.objects.create_user('set-reader')
        folder = InventoryFolder.objects.create(user=self.owner, name='Worn pieces')
        self.original = _build(self.owner, 'Maple set')
        self.options = {'inventory_folder': folder.pk, 'inventory_mode': 'only', 'ap_exo': True}
        self.original.options = pickle.dumps(self.options)
        self.original.save(update_fields=['options'])

    def test_another_account_gets_the_worn_rolls_without_the_inventory_choice(self):
        self.client.force_login(self.reader)
        worn_rolls = {42: {'str': 16}}
        with patch.object(projects_view, 'rolls_to_carry', return_value=worn_rolls) as carry:
            response = self.client.post('/duplicatesomeonesproject/%s/' %
                                        encode_char_id(self.original.pk))
        self.assertEqual(302, response.status_code)
        copied = Char.objects.get(owner=self.reader)
        self.assertEqual({'ap_exo': True}, read_char_blob(copied.options, {}, 'options', copied))
        self.assertEqual(worn_rolls, read_char_blob(copied.stat_overrides, {}, 'stat_overrides', copied))
        carry.assert_called_once_with(self.original)

    def test_the_owner_keeps_both_inventory_fields(self):
        self.client.force_login(self.owner)
        response = self.client.post('/duplicatemyproject/%d/' % self.original.pk)
        self.assertEqual(302, response.status_code)
        copied = Char.objects.filter(owner=self.owner).exclude(pk=self.original.pk).get()
        self.assertEqual(self.options, read_char_blob(copied.options, {}, 'options', copied))
