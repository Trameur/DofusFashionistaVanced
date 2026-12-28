# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The language picked for the mails stays when the site is read in another one."""
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.comment_view import _author_language
from chardata.models import UserAlias


class MailsKeepTheLanguagePickedForThemTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.client.force_login(self.user)

    def pick(self, language):
        return self.client.post('/saveaccount/', {
            'alias': 'Holder', 'email': '', 'email_language': language,
            'email_language_shown': user_preferences.email_language(self.user)}).json()['email_language']

    def read_the_site_in(self, language):
        UserAlias.objects.filter(user=self.user).update(language=language)
        self.user.refresh_from_db()

    def test_a_language_picked_outlives_the_language_of_the_site(self):
        self.assertEqual('de', self.pick('de'))
        self.read_the_site_in('fr')
        self.assertEqual('de', _author_language(self.user))
        self.assertContains(self.client.get('/manageaccount/'), 'var email_language = "de"')

    def test_without_a_pick_the_mails_follow_the_site(self):
        self.read_the_site_in('fr')
        self.assertEqual('fr', _author_language(self.user))
        self.assertContains(self.client.get('/manageaccount/'), 'var email_language = ""')

    def test_saving_the_page_on_automatic_keeps_the_language_of_the_site(self):
        self.read_the_site_in('fr')
        self.assertEqual('', self.pick(''))
        self.assertEqual('fr', UserAlias.objects.get(user=self.user).language)

    def test_saving_the_page_on_a_pick_keeps_the_language_of_the_site(self):
        self.pick('de')
        self.read_the_site_in('fr')
        self.assertEqual('de', self.pick('de'))
        self.assertEqual('fr', UserAlias.objects.get(user=self.user).language)

    def test_going_back_to_automatic_forgets_the_pick(self):
        self.pick('de')
        self.assertEqual('', self.pick(''))
        self.read_the_site_in('es')
        self.assertEqual('es', _author_language(self.user))

    def test_other_settings_keep_the_pick_and_the_pick_keeps_them(self):
        user_preferences.set_flag(self.user, user_preferences.SWAP_DRACORUNES, True)
        self.pick('pt')
        user_preferences.set_flag(self.user, user_preferences.PUBLISH_NEW_BUILDS, False)
        self.assertEqual('pt', user_preferences.email_language(self.user))
        self.assertTrue(user_preferences.get(self.user, user_preferences.SWAP_DRACORUNES))
