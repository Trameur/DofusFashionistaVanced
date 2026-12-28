from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.comment_view import _author_language
from chardata.models import UserAlias
from chardata.url_language import explicit_user_language


class MailLanguageTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.client.force_login(self.user)
        UserAlias.objects.filter(user=self.user).update(language='fr')

    def save(self, shown, chosen):
        return self.client.post('/saveaccount/', {
            'alias': 'Birch', 'email_language': chosen, 'email_language_shown': shown}).json()

    def assert_languages(self, mail, site):
        self.user.refresh_from_db()
        self.assertEqual(mail, _author_language(self.user))
        page = self.client.get('/manageaccount/')
        self.assertEqual(site, explicit_user_language(page.wsgi_request))

    def test_choosing_german_and_returning_to_automatic_keep_the_site_in_french(self):
        self.assertEqual('de', self.save('', 'de')['email_language'])
        self.assert_languages('de', 'fr')
        self.assertEqual('', self.save('de', '')['email_language'])
        self.assert_languages('fr', 'fr')

    def test_a_tab_left_on_automatic_cannot_clear_a_choice_or_restore_an_old_choice(self):
        user_preferences.set_email_language(self.user, 'de')
        self.assertEqual('de', self.save('', '')['email_language'])
        self.assertEqual('Birch', UserAlias.objects.get(user=self.user).alias)
        self.assertEqual('pt', self.save('de', 'pt')['email_language'])
        self.assertEqual('pt', self.save('de', 'de')['email_language'])

    def test_a_form_without_the_original_language_cannot_clear_a_new_choice(self):
        user_preferences.set_email_language(self.user, 'es')
        self.client.post('/saveaccount/', {'alias': 'Birch', 'email_language': ''})
        self.assertEqual('es', user_preferences.email_language(self.user))

    def test_the_form_keeps_the_displayed_language_in_step_with_the_select(self):
        page = self.client.get('/manageaccount/')
        self.assertContains(page, 'name="email_language_shown"')
        self.assertContains(page, '#email_language, #email-language-shown', count=2)

    def test_automatic_without_a_site_language_uses_english(self):
        UserAlias.objects.filter(user=self.user).update(language=None)
        self.assert_languages('en', None)
