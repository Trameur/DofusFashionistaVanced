from django.contrib.auth import get_user
from django.test import Client, TestCase

from chardata.account_deletion_fixtures import PASSWORD, a_password_account
from chardata.login_view import _prehash_password


class SessionsAfterAPasswordChangeTests(TestCase):

    def change(self, client, user, new):
        return client.post('/change_password/', {
            'username': user.username, 'password': _prehash_password(PASSWORD),
            'newPassword': _prehash_password(new)}).content

    def test_the_page_that_made_the_change_stays_signed_in_and_the_others_do_not(self):
        user = a_password_account()
        here, elsewhere = Client(), Client()
        for client in (here, elsewhere):
            client.post('/local_login/', {'username': user.username,
                                          'password': _prehash_password(PASSWORD)})
            self.assertEqual(user, get_user(client))
        self.assertEqual(b'ok', self.change(here, user, 'another-long-one'))
        self.assertEqual(user, get_user(here))
        self.assertFalse(get_user(elsewhere).is_authenticated)

    def test_a_visitor_who_changes_a_password_is_not_signed_in(self):
        user = a_password_account()
        visitor = Client()
        self.assertEqual(b'ok', self.change(visitor, user, 'another-long-one'))
        self.assertFalse(get_user(visitor).is_authenticated)
