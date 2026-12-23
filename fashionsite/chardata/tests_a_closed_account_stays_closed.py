# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only an account that never logged in is opened by its mailed link."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from chardata.login_view import _generate_token_for_password_reset, _generate_token_for_user

ADDRESS = 'someone@test.local'
NEW = 'a-new-solid-one'


class AMailedLink(TestCase):

    def account(self, last_login):
        self.user = User.objects.create_user('someone', ADDRESS, 'pw-42-solid', is_active=False,
                                             last_login=last_login)
        self.password = self.user.password

    def confirm(self):
        return self.client.get(reverse('confirm_email', args=(
            'someone', _generate_token_for_user(self.user))))

    def reset(self):
        token = _generate_token_for_password_reset('someone', self.user.password, ADDRESS)
        return self.client.post(reverse('recover_password', args=('someone', token)),
                                {'new_password': NEW, 'confirm_password': NEW})

    def is_open(self):
        self.user.refresh_from_db()
        return self.user.is_active

    def test_a_confirmation_opens_a_new_account(self):
        self.account(None)
        self.assertEqual(302, self.confirm().status_code)
        self.assertTrue(self.is_open())

    def test_a_reset_opens_a_new_account(self):
        self.account(None)
        self.assertEqual(200, self.reset().status_code)
        self.assertTrue(self.is_open())

    def test_a_confirmation_leaves_a_closed_account_closed(self):
        self.account(timezone.now())
        self.assertContains(self.confirm(), 'invalid token')
        self.assertFalse(self.is_open())

    def test_a_reset_leaves_a_closed_account_as_it_is(self):
        self.account(timezone.now())
        self.assertEqual(403, self.reset().status_code)
        self.assertFalse(self.is_open())
        self.assertEqual(self.password, self.user.password)
