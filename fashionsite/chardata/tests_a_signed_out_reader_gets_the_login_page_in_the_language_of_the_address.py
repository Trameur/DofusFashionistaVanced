# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A signed-out reader of the inventory or the workshop lands on the login page in the language of that address."""
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import translation
from django.utils.translation import gettext

VERSIONS = ('', '/touch')
PAGES = ('/inventory/', '/workshop/')
PREFIXED = ('fr', 'es', 'pt', 'de')


class LoginLanguageTests(TestCase):

    def assert_page_speaks(self, page, language):
        self.assertEqual(language, BeautifulSoup(page.content, 'html.parser').html['lang'])
        with translation.override(language):
            self.assertContains(page, gettext('Login with Google'))

    def test_the_login_page_keeps_the_language_the_version_and_the_address(self):
        for language in PREFIXED:
            for version in VERSIONS:
                for page in PAGES:
                    asked = '/%s%s%s?sort=1&n=2' % (language, version, page)
                    with self.subTest(asked=asked):
                        answer = self.client.get(asked, HTTP_ACCEPT_LANGUAGE='en')
                        self.assertEqual(302, answer.status_code)
                        target = urlsplit(answer['Location'])
                        self.assertEqual(('', '', '/%s%s/login_page/' % (language, version)), target[:3])
                        self.assertEqual({'next': [asked]}, parse_qs(target.query))
                        self.assert_page_speaks(self.client.get(answer['Location'], HTTP_ACCEPT_LANGUAGE='en'), language)

    def test_an_address_without_a_language_is_answered_in_the_one_of_the_browser(self):
        for version in VERSIONS:
            for page in PAGES:
                for language in ('en', 'de'):
                    with self.subTest(page=version + page, language=language):
                        answer = self.client.get(version + page, HTTP_ACCEPT_LANGUAGE=language)
                        self.assertEqual({'next': [version + page]}, parse_qs(urlsplit(answer['Location']).query))
                        self.assert_page_speaks(self.client.get(answer['Location'], HTTP_ACCEPT_LANGUAGE=language), language)

    def test_an_address_of_another_site_is_never_the_one_opened(self):
        for page in PAGES:
            for hostile in ('https://elsewhere.example/', '//elsewhere.example/', '/\\elsewhere.example'):
                with self.subTest(page=page, hostile=hostile):
                    self.client.logout()
                    asked = '/fr' + page
                    answer = self.client.get(asked, {'next': hostile})
                    target = urlsplit(answer['Location'])
                    self.assertEqual(('', '', '/fr/login_page/'), target[:3])
                    followed = parse_qs(target.query)['next']
                    self.assertEqual(1, len(followed))
                    self.assertTrue(followed[0].startswith(asked + '?'), followed)
                    self.client.force_login(User.objects.get_or_create(username='someone')[0])
                    self.assertNotContains(self.client.get('/fr/login_page/', {'next': hostile}), 'window.location.replace')

    def test_a_script_is_still_told_its_session_has_ended(self):
        for language in PREFIXED:
            with self.subTest(language=language), translation.override(language):
                answer = self.client.post('/%s/inventory/add/' % language, {}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
                self.assertEqual(401, answer.status_code)
                self.assertEqual(gettext('Your session has ended. Log in again, then try again.'), answer.json()['error'])
