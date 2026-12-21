# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Flagging a supporter is a superuser's POST, or a command that changes nothing without --go."""
import datetime
import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase
from django.utils import timezone

from chardata import supporters
from chardata.models import Supporter, UserAlias

ACTION = '/admin-supporter-action/'


def _account(name, email, username=None):
    user = User.objects.create_user(username or name, email, 'pw-42-solid')
    if name:
        UserAlias.objects.create(user=user, alias=name)
    return user


class TheNameTheAdminSeesIsTheNameTheSiteShowsTests(TestCase):

    def test_a_name_made_of_digits_is_a_name_not_an_id(self):
        decoy = _account('Decoy', 'decoy@example.test')
        donor = _account(str(decoy.pk), 'digits@example.test')
        self.assertEqual(donor, supporters.find_account(str(decoy.pk)))
        self.assertEqual(decoy, supporters.find_account('#%d' % decoy.pk))

    def test_every_listed_name_finds_its_account_again(self):
        aliased = _account('Amberleaf', 'amber@example.test', username='amber@example.test')
        plain = _account(None, 'birch@example.test', username='birchleaf')
        address = _account(None, 'cedar@example.test', username='cedar@example.test')
        for user in (aliased, plain, address):
            Supporter.objects.create(user=user, since=datetime.date(2026, 12, 1))
        names = {user_id: name for user_id, name, _row in supporters.listing()}
        self.assertEqual({aliased.pk: 'Amberleaf', plain.pk: 'birchleaf',
                          address.pk: 'Player%d' % address.pk}, names)
        for user_id, name in names.items():
            with self.subTest(name=name):
                self.assertEqual(user_id, supporters.find_account(name).pk)

    def test_an_address_never_finds_an_account(self):
        _account(None, 'cedar@example.test', username='cedar@example.test')
        self.assertIsNone(supporters.find_account('cedar@example.test'))


class TheAdminActionTests(TestCase):

    def setUp(self):
        self.donor = _account('Amberleaf', 'amber@example.test', username='amber@example.test')
        self.admin = User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid')
        self.staff = User.objects.create_user('helper', 'helper@example.test', 'pw-42-solid',
                                              is_staff=True)

    def _post(self, client, **data):
        return client.post(ACTION, data)

    def test_a_visitor_a_user_and_a_staff_member_get_a_404(self):
        for who in (None, self.donor, self.staff):
            client = Client()
            if who is not None:
                client.force_login(who)
            with self.subTest(who=who and who.username):
                self.assertEqual(404, self._post(client, account='Amberleaf', action='add').status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_a_get_is_refused(self):
        self.client.force_login(self.admin)
        self.assertEqual(405, self.client.get(ACTION, {'account': 'Amberleaf',
                                                       'action': 'add'}).status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_a_post_without_the_csrf_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(403, self._post(client, account='Amberleaf', action='add').status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_a_superuser_flags_by_name_and_removes_by_id(self):
        self.client.force_login(self.admin)
        answer = self._post(self.client, account='Amberleaf', action='add')
        self.assertEqual(200, answer.status_code)
        self.assertEqual('Amberleaf', answer.json()['name'])
        self.assertTrue(Supporter.objects.filter(user=self.donor).exists())
        self._post(self.client, account='#%d' % self.donor.pk, action='remove')
        self.assertFalse(Supporter.objects.exists())

    def test_an_unknown_account_is_a_404_with_nothing_created(self):
        self.client.force_login(self.admin)
        self.assertEqual(404, self._post(self.client, account='Nobody', action='add').status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_the_answer_never_carries_the_address(self):
        self.client.force_login(self.admin)
        text = self._post(self.client, account='Amberleaf', action='add').content.decode()
        self.assertNotIn('amber@example.test', text)

    def test_the_tab_lists_the_supporters_by_public_name(self):
        Supporter.objects.create(user=self.donor, since='2026-12-01')
        self.client.force_login(self.admin)
        html = self.client.get('/admin-tools/', {'tab': 'supporters'}).content.decode()
        self.assertIn('id="admin-supporter-form"', html)
        self.assertIn('Amberleaf', html)
        self.assertNotIn('amber@example.test', html)


class TheCommandTests(TestCase):

    def setUp(self):
        self.donor = _account('Amberleaf', 'amber@example.test', username='amber@example.test')

    def _run(self, *args):
        out = io.StringIO()
        call_command('supporter', *args, stdout=out)
        return out.getvalue()

    def test_add_without_go_changes_nothing(self):
        self.assertIn('would be flagged', self._run('add', 'Amberleaf'))
        self.assertFalse(Supporter.objects.exists())

    def test_add_with_go_flags_from_the_given_day(self):
        self._run('add', 'Amberleaf', '--since', '2026-12-01', '--go')
        self.assertEqual('2026-12-01', Supporter.objects.get(user=self.donor).since.isoformat())

    def test_remove_without_go_keeps_the_flag(self):
        self._run('add', '#%d' % self.donor.pk, '--go')
        self._run('remove', 'Amberleaf')
        self.assertTrue(Supporter.objects.exists())
        self._run('remove', 'Amberleaf', '--go')
        self.assertFalse(Supporter.objects.exists())

    def test_the_list_prints_public_names_never_addresses(self):
        google = User.objects.create_user('someone@example.test', 'someone@example.test', 'pw')
        self._run('add', 'Amberleaf', '--go')
        self._run('add', '#%d' % google.pk, '--go')
        listing = self._run('list')
        self.assertIn('Amberleaf', listing)
        self.assertIn('Player%d' % google.pk, listing)
        self.assertNotIn('@', listing)

    def test_a_start_in_the_future_is_refused(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        with self.assertRaises(CommandError):
            self._run('add', 'Amberleaf', '--since', tomorrow.isoformat(), '--go')
        self.assertFalse(Supporter.objects.exists())

    def test_an_unknown_account_is_an_error(self):
        with self.assertRaises(CommandError):
            self._run('add', 'Nobody', '--go')
