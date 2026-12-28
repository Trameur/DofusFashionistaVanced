from unittest import mock

from django.contrib.auth.models import User
from django.core import signing
from django.db import DatabaseError
from django.test import Client, TestCase

from chardata import manage_account_view
from chardata.account_deletion_fixtures import (a_build, a_google_account, a_password_account,
                                                fill_every_relation, mailed_link, outcome_of)
from chardata.models import Char
from chardata.tests_deleting_an_account_asks_for_proof_first import _AnAccount, manage_account_view_url


class PasswordProofTests(_AnAccount):

    def test_another_session_of_the_same_account_cannot_use_the_password_link(self):
        build = a_build(self.user, shared=True)
        other = Client()
        other.force_login(self.user)
        link = self.type_the_password()['Location']
        for response in (other.get(link), other.post(link, {'understood': '1'})):
            self.assertEqual(302, response.status_code)
            self.assertEqual('invalid', outcome_of(response))
        self.assertTrue(self.still_there())
        build.refresh_from_db()
        self.assertFalse(build.deleted)
        self.assertEqual(200, self.client.get(link).status_code)
        self.assertEqual('deleted', outcome_of(self.client.post(link, {'understood': '1'})))

    def test_the_signed_payload_keeps_the_session_key_private(self):
        link = self.type_the_password()['Location']
        payload = signing.loads(link.rstrip('/').split('/')[-1],
                                salt=manage_account_view.ACCOUNT_DELETION_SALT)
        self.assertNotIn(self.client.session.session_key, repr(payload))

    def test_a_second_password_proof_cannot_make_the_first_sessions_link_valid_here(self):
        link = self.type_the_password()['Location']
        first = self.client
        self.client = Client()
        self.client.force_login(self.user)
        own = self.type_the_password()['Location']
        self.assertEqual('invalid', outcome_of(self.client.post(link, {'understood': '1'})))
        self.assertEqual(200, first.get(link).status_code)
        self.assertEqual(200, self.client.get(own).status_code)

    def test_an_old_password_link_without_a_session_fingerprint_is_invalid(self):
        token = signing.dumps({'user': self.user.pk, 'bound': True,
                               'current': manage_account_view._account_fingerprint(self.user)},
                              salt=manage_account_view.ACCOUNT_DELETION_SALT)
        response = self.client.post('/confirm_account_deletion/%s/' % token, {'understood': '1'})
        self.assertEqual('invalid', outcome_of(response))
        self.assertTrue(self.still_there())

    def test_a_database_failure_restores_every_build_in_its_original_state(self):
        other = a_password_account('next', 'next@test.local')
        builds = fill_every_relation(self.user, other)
        expected = {b.pk: (b.owner_id, b.name, b.char_name, b.deleted, b.link_shared) for b in builds}
        link = manage_account_view_url(self.user)
        with mock.patch.object(User, 'delete', side_effect=DatabaseError('locked')), \
                self.assertLogs('chardata.manage_account_view', level='ERROR'):
            response = self.client.post(link, {'understood': '1'})
        self.assertEqual('failed', outcome_of(response))
        self.assertTrue(self.still_there())
        actual = {b.pk: (b.owner_id, b.name, b.char_name, b.deleted, b.link_shared)
                  for b in Char.objects.filter(pk__in=expected)}
        self.assertEqual(expected, actual)


class MailedProofTests(TestCase):

    def test_the_google_account_link_still_works_in_another_browser(self):
        user = a_google_account('sky', 'sky@test.local')
        self.client.force_login(user)
        self.assertEqual('sent', outcome_of(self.client.post('/delete_account/')))
        link = mailed_link()
        browser = Client()
        self.assertEqual(200, browser.get(link).status_code)
        self.assertEqual('deleted', outcome_of(browser.post(link, {'understood': '1'})))
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
