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
