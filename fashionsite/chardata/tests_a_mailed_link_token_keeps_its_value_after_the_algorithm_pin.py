# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A link token mailed before salted_hmac got an explicit algorithm still verifies."""
import hashlib
import hmac
import unittest
import warnings

import django
from django.conf import settings
from django.contrib.auth.models import User
from django.core.signing import TimestampSigner
from django.test import TestCase
from django.utils.crypto import salted_hmac

from chardata import login_view, manage_account_view

DEFAULT_IS_STILL_SHA1 = django.VERSION[0] < 2028


def _sha1_reference(salt, value):
    key = hashlib.sha1((salt + settings.SECRET_KEY).encode()).digest()
    return hmac.new(key, value.encode(), hashlib.sha1).hexdigest()


def _issued_with_the_default(salt, value):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return salted_hmac(salt, value).hexdigest()


class AMailedLinkTokenKeepsItsValueTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='Tokentester', email='tokentester@example.com', password='Invented-pass-1')

    def _activation_value(self):
        return '%s|%d' % (self.user.username, self.user.pk)

    def _reset_value(self):
        return '%s|%s|%s' % (self.user.username, self.user.password, self.user.email)

    def _fingerprint_value(self):
        return '%s|%s|%d' % (self.user.email, self.user.password, 0)

    def test_every_pinned_token_matches_the_sha1_reference(self):
        self.assertEqual(
            login_view._generate_token_for_user(self.user),
            _sha1_reference(login_view.EMAIL_CONFIRMATION_SALT, self._activation_value()))
        self.assertEqual(
            login_view._password_reset_hmac(self.user.username, self.user.password, self.user.email),
            _sha1_reference(login_view.PASSWORD_RESET_SALT, self._reset_value()))
        self.assertEqual(
            manage_account_view._account_fingerprint(self.user),
            _sha1_reference(manage_account_view.EMAIL_CHANGE_SALT, self._fingerprint_value()))

    @unittest.skipUnless(DEFAULT_IS_STILL_SHA1, 'the default algorithm is no longer sha1')
    def test_an_activation_token_issued_with_the_default_still_matches(self):
        issued = _issued_with_the_default(login_view.EMAIL_CONFIRMATION_SALT,
                                          self._activation_value())
        self.assertEqual(issued, login_view._generate_token_for_user(self.user))

    @unittest.skipUnless(DEFAULT_IS_STILL_SHA1, 'the default algorithm is no longer sha1')
    def test_a_reset_token_issued_with_the_default_still_verifies(self):
        issued = TimestampSigner(salt=login_view.PASSWORD_RESET_SALT).sign(
            _issued_with_the_default(login_view.PASSWORD_RESET_SALT, self._reset_value()))
        self.assertTrue(login_view._password_reset_token_is_valid(
            self.user.username, self.user.password, self.user.email, issued))

    @unittest.skipUnless(DEFAULT_IS_STILL_SHA1, 'the default algorithm is no longer sha1')
    def test_an_address_change_fingerprint_issued_with_the_default_still_matches(self):
        issued = _issued_with_the_default(manage_account_view.EMAIL_CHANGE_SALT,
                                          self._fingerprint_value())
        self.assertEqual(issued, manage_account_view._account_fingerprint(self.user))
