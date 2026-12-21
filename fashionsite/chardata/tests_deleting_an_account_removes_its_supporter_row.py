# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import datetime

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.account_deletion import destroy_account
from chardata.models import Supporter


class DeletingAnAccountRemovesItsSupporterRowTests(TestCase):

    def test_the_row_goes_with_the_account_and_no_other(self):
        leaving = User.objects.create_user('Ashleaf', 'ash@example.test', 'pw-42-solid')
        staying = User.objects.create_user('Oakleaf', 'oak@example.test', 'pw-42-solid')
        for user in (leaving, staying):
            Supporter.objects.create(user=user, since=datetime.date(2026, 12, 1))
        destroy_account(leaving.pk)
        self.assertEqual([staying.pk], list(Supporter.objects.values_list('user_id', flat=True)))

    def test_the_named_list_entry_goes_and_entries_without_an_account_stay(self):
        leaving = User.objects.create_user('Elmleaf', 'elm@example.test', 'pw-42-solid')
        Supporter.objects.create(user=leaving, since=datetime.date(2026, 12, 1), coffees=6,
                                 show_on_list=True)
        Supporter.objects.create(user=None, since=datetime.date(2026, 12, 2), coffees=2)
        destroy_account(leaving.pk)
        self.assertEqual([(None, 2)], list(Supporter.objects.values_list('user_id', 'coffees')))
        self.assertNotIn('Elmleaf', self.client.get('/supporters/').content.decode('utf-8'))
