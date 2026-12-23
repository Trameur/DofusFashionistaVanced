# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A password change or a sign-up sent without a password is refused."""

from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase


class AnAccountKeepsAPassword(TestCase):

    def test_a_change_without_a_new_password_keeps_the_old_one(self):
        user = User.objects.create_user('holder', 'h@x.test', 'the-old-one')
        for extra in ({}, {'newPassword': ''}):
            with self.subTest(extra=extra):
                answer = self.client.post('/change_password/', dict(
                    extra, username='holder', password='the-old-one'))
                self.assertEqual(b'invalid', answer.content)
                user.refresh_from_db()
                self.assertTrue(user.check_password('the-old-one'))

    def test_a_sign_up_without_a_password_creates_nothing(self):
        with mock.patch('chardata.login_view.recaptcha_ok', return_value=True):
            answer = self.client.post('/register/', {'username': 'newcomer', 'email': 'n@x.test'})
        self.assertEqual(403, answer.status_code)
        self.assertFalse(User.objects.exists())
