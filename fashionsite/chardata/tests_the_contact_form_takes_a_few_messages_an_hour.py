# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The contact form takes a few messages an hour from one sender, says so past that, and counts only what left."""

from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import translation
from django.utils.translation import gettext

from chardata import contact_view
from chardata.models import RateCounter

SAID = 'You have sent several messages in the last hour. Your text is kept: go back and send it again later.'


class TheContactFormLimitTests(TestCase):

    def setUp(self):
        captcha = mock.patch('chardata.contact_view.recaptcha_ok', return_value=True)
        captcha.start()
        self.addCleanup(captcha.stop)

    def send(self, message='Words'):
        return self.client.post('/fr/send/', {'topic': 'Hello', 'message': message})['Location']

    def fill(self):
        for _message in range(contact_view.MESSAGES_PER_WINDOW):
            self.assertIn('/thankyou/', self.send())

    def test_one_more_is_refused_with_its_reason(self):
        self.fill()
        refused = self.send()
        self.assertIn('/nomessage/', refused)
        self.assertEqual(contact_view.MESSAGES_PER_WINDOW, len(mail.outbox))
        with translation.override('fr'):
            said = gettext(SAID)
        self.assertNotEqual(SAID, said)
        self.assertIn(said, self.client.get(refused).content.decode())

    def test_an_account_has_its_own_count(self):
        self.fill()
        self.client.force_login(User.objects.create_user('writer', 'w@test.local', 'pw-42-solid'))
        self.assertIn('/thankyou/', self.send())

    def test_a_message_that_did_not_leave_is_not_counted(self):
        with mock.patch('chardata.contact_view.send_mail', side_effect=OSError), \
                self.assertLogs('chardata.contact_view', 'ERROR'):
            for _message in range(contact_view.MESSAGES_PER_WINDOW + 1):
                self.assertIn('mail_failed', self.send())
        self.fill()

    def test_an_incomplete_form_is_not_counted(self):
        self.send(message='')
        self.assertFalse(RateCounter.objects.filter(key__startswith='contact-').exists())
