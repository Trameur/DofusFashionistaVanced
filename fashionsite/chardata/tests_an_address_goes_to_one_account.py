# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Of two requests giving one address to an account at once, the second finds it taken."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from chardata import rate_limit
from chardata.account_deletion_fixtures import a_password_account
from chardata.manage_account_view import _email_change_token

WANTED = 'wanted@test.local'


@override_settings(DEBUG=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AnAddressGoesToOneAccountTests(TestCase):

    def someone_is_first(self):
        note_hit = rate_limit.note_hit

        def after_the_other_request(key, *args):
            if key.startswith('address:') and not User.objects.filter(username='first').exists():
                a_password_account('first', WANTED)
            return note_hit(key, *args)

        return mock.patch.object(rate_limit, 'note_hit', side_effect=after_the_other_request)

    def holders(self):
        return list(User.objects.filter(email__iexact=WANTED).values_list('username', flat=True))

    def register(self, address=WANTED):
        return self.client.post(reverse('register'), {
            'username': 'second', 'password': 'x' * 64, 'email': address})

    def test_a_registration_that_comes_second_makes_no_account(self):
        with self.someone_is_first():
            self.register(WANTED.upper())
        self.assertEqual(['first'], self.holders())
        self.assertFalse(User.objects.filter(username='second').exists())

    def test_a_change_that_comes_second_is_refused(self):
        user = a_password_account('second', 'second@test.local')
        with self.someone_is_first():
            answer = self.client.post(reverse('confirm_email_change', args=(_email_change_token(user, WANTED),)))
        self.assertIn('/taken/', answer['Location'])
        self.assertEqual(['first'], self.holders())

    def test_a_registration_alone_makes_its_account(self):
        self.register()
        self.assertEqual(['second'], self.holders())
