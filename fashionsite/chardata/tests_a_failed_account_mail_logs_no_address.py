# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""When an account mail cannot leave, the log says which mail and why, never to whom."""

from smtplib import SMTPRecipientsRefused
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata import manage_account_view

ADDRESS = 'reader.private@x.test'
REFUSED = SMTPRecipientsRefused({ADDRESS: (550, b'no such mailbox')})


class AFailedAccountMailLogsNoAddress(TestCase):

    def _assert_silent(self, seen):
        text = '\n'.join(seen.output)
        self.assertNotIn(ADDRESS, text)
        self.assertIn('SMTPRecipientsRefused', text)

    def test_the_welcome_mail(self):
        with mock.patch('chardata.login_view.send_mail', side_effect=REFUSED), \
                mock.patch('chardata.login_view.recaptcha_ok', return_value=True), \
                self.assertLogs('chardata.login_view', level='ERROR') as seen:
            self.client.post('/register/', {'username': 'reader', 'password': 'a' * 64,
                                            'email': ADDRESS})
        self._assert_silent(seen)
        self.assertFalse(User.objects.filter(username='reader').exists())

    def test_the_reset_mail(self):
        User.objects.create_user('reader', ADDRESS, 'a' * 64)
        with mock.patch('chardata.login_view.send_mail', side_effect=REFUSED), \
                self.assertLogs('chardata.login_view', level='ERROR') as seen:
            self.client.post('/recover_password/', {'email': ADDRESS})
        self._assert_silent(seen)

    def test_the_two_mails_of_an_address_change(self):
        source = open(manage_account_view.__file__, encoding='utf-8').read()
        self.assertNotIn('logger.exception', source)
