# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account that picked a language for its mails gets each of them in it, whatever page asked."""
from django.contrib.auth import get_user
from django.core import mail
from django.test import TestCase
from django.utils import translation
from django.utils.translation import gettext

from chardata import user_preferences
from chardata.account_deletion_fixtures import ADDRESS, a_password_account, mailed_link


class EveryAccountMailFollowsThePickedLanguage(TestCase):

    def setUp(self):
        mail.outbox = []
        self.user = a_password_account()
        self.client.cookies['django_language'] = 'fr'

    def pick(self, language='de'):
        self.assertTrue(user_preferences.set_email_language(self.user, language) is not False)

    def assert_mail(self, subject, language='de', index=-1):
        with translation.override(language):
            self.assertEqual(gettext(subject), mail.outbox[index].subject)

    def test_the_password_mail(self):
        self.pick()
        self.client.post('/recover_password/', {'email': ADDRESS})
        self.assert_mail('Password change requested for The Dofus Fashionista')

    def test_an_account_that_picked_nothing_gets_the_language_of_the_page(self):
        self.client.post('/recover_password/', {'email': ADDRESS})
        self.assert_mail('Password change requested for The Dofus Fashionista', 'fr')

    def test_both_mails_of_an_address_change(self):
        self.pick()
        self.client.force_login(self.user)
        self.client.post('/saveaccount/', {
            'alias': 'Holder', 'email': 'new@test.local',
            'email_shown': get_user(self.client).email})
        self.assert_mail('Confirm your new email address for The Dofus Fashionista')
        self.client.post(mailed_link(route='confirm_email_change'))
        self.assert_mail('Your email address was changed on The Dofus Fashionista')

    def test_both_mails_of_a_deletion(self):
        self.pick()
        self.client.force_login(self.user)
        self.client.post('/delete_account/')
        self.assert_mail('Confirm the deletion of your account on The Dofus Fashionista')
        self.client.post(mailed_link(), {'understood': '1'})
        self.assert_mail('Your account on The Dofus Fashionista was deleted')
