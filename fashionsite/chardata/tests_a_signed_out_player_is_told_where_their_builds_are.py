# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The empty list of builds offers the login to a player who is signed out, and only to them."""
from django.contrib.auth.models import User
from django.test import TestCase

HINTS = {'': 'If you have an account', '/fr': 'Si tu as un compte', '/es': 'Si tienes una cuenta',
         '/pt': 'Se você tem uma conta', '/de': 'Wenn du ein Konto hast'}


class ASignedOutPlayerIsToldWhereTheirBuildsAreTests(TestCase):

    def test_signed_out(self):
        for prefix, hint in HINTS.items():
            with self.subTest(prefix=prefix):
                self.assertContains(self.client.get(prefix + '/loadprojects/'), hint)

    def test_signed_in(self):
        self.client.force_login(User.objects.create_user('player', 'player@test.local', 'pw-42-solid'))
        self.assertNotContains(self.client.get('/loadprojects/'), 'If you have an account')
