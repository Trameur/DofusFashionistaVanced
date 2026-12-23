# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account made with a password still gets its reset mail once Google is linked to it."""

from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from social_django.models import UserSocialAuth

ADDRESS = 'holder@x.test'


class ALinkedAccountKeepsItsPassword(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('holder', ADDRESS, 'a-password')
        UserSocialAuth.objects.create(user=self.user, provider='google-oauth2', uid='1')

    def test_it_gets_the_reset_mail(self):
        self.client.post('/recover_password/', {'email': ADDRESS})
        self.assertEqual([[ADDRESS]], [message.to for message in mail.outbox])

    def test_its_address_cannot_open_a_second_account(self):
        with mock.patch('chardata.login_view.recaptcha_ok', return_value=True):
            self.client.post('/register/', {'username': 'second', 'password': 'a' * 64,
                                            'email': ADDRESS})
        self.assertFalse(User.objects.filter(username='second').exists())

    def test_an_account_google_made_gets_none(self):
        self.user.set_unusable_password()
        self.user.save()
        self.client.post('/recover_password/', {'email': ADDRESS})
        self.assertEqual([], mail.outbox)
