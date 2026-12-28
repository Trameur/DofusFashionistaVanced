from unittest import mock

from django.contrib.auth import authenticate, get_user
from django.test import TestCase

from chardata.account_deletion_fixtures import PASSWORD, a_password_account
from chardata.login_view import _prehash_password


class ConcurrentPasswordTests(TestCase):

    def test_a_change_authenticated_before_the_reset_gets_the_wrong_password_answer(self):
        user = a_password_account()
        self.client.force_login(user)
        recovered = _prehash_password('from-recovery')

        def reset_after_login(**credentials):
            authenticated = authenticate(**credentials)
            self.assertEqual(user, authenticated)
            user.set_password(recovered)
            user.save(update_fields=['password'])
            return authenticated

        with mock.patch('chardata.login_view.authenticate', side_effect=reset_after_login):
            response = self.client.post('/change_password/', {
                'username': user.username, 'password': _prehash_password(PASSWORD),
                'newPassword': _prehash_password('from-the-old-page')})
        self.assertEqual(b'invalid', response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password(recovered))
        self.assertFalse(get_user(self.client).is_authenticated)
