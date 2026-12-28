# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An ID that another account shows as its name finds nobody, so that no account is flagged for another."""
import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from chardata import supporters
from chardata.kofi_fixtures import an_account
from chardata.models import Supporter


class AnIdThatIsAlsoANameFindsNoAccountTests(TestCase):

    def setUp(self):
        self.donor = an_account('Willowfern')
        self.namesake = an_account('#%d' % self.donor.pk)

    def test_the_shared_text_finds_nobody(self):
        self.assertIsNone(supporters.find_account('#%d' % self.donor.pk))

    def test_the_name_and_the_other_id_still_find_each_account(self):
        self.assertEqual(self.donor, supporters.find_account('Willowfern'))
        self.assertEqual(self.namesake, supporters.find_account('#%d' % self.namesake.pk))

    def test_an_id_that_is_its_own_name_finds_its_account(self):
        own = an_account('Placeholder')
        own.useralias.alias = '#%d' % own.pk
        own.useralias.save()
        self.assertEqual(own, supporters.find_account('#%d' % own.pk))

    def test_the_page_and_the_command_flag_nobody_and_say_why(self):
        self.client.force_login(User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid'))
        answer = self.client.post('/admin-supporter-action/', {
            'action': 'add', 'account': '#%d' % self.donor.pk})
        self.assertContains(answer, 'two answer to it', status_code=404)
        with self.assertRaisesMessage(CommandError, 'two answer to it'):
            call_command('supporter', 'add', '#%d' % self.donor.pk, '--go', stdout=io.StringIO())
        self.assertFalse(Supporter.objects.exists())
