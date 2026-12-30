# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A visitor without an account is asked to log in on the Settings page; an account reaches the page from the header and from its account page."""
from django.test import TestCase

from chardata.account_deletion_fixtures import a_password_account
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
from fashionistapulp.structure import set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class AVisitorIsAskedToLogInTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_the_page_shows_a_login_link_and_no_form(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                response = self.client.get('/settings/', HTTP_ACCEPT_LANGUAGE=language)
                self.assertEqual(200, response.status_code)
                page = _Page(response.content.decode('utf-8'))
                self.assertEqual([], page.find('form', id='user-settings'))
                self.assertEqual([], page.find('details', id='setup-more'))
                self.assertTrue([attrs for attrs, _ in page.find('a')
                                 if (attrs.get('href') or '').rstrip('/').endswith('login_page')])

    def test_the_header_offers_no_settings_link_to_a_visitor(self):
        path = '/settings/'
        spans = _Page(self.client.get(path).content.decode('utf-8')).find('span')
        self.assertTrue(spans)
        self.assertEqual([], [attrs for attrs, _ in spans if attrs.get('class') == 'fm-login-settings'])
        self.client.force_login(a_password_account())
        spans = _Page(self.client.get(path).content.decode('utf-8')).find('span')
        self.assertTrue([attrs for attrs, _ in spans if attrs.get('class') == 'fm-login-settings'])


class AnAccountReachesThePageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(a_password_account())

    def settings_links(self, path):
        page = _Page(self.client.get(path).content.decode('utf-8'))
        return [attrs['href'] for attrs, _ in page.find('a') if attrs.get('href', '').endswith('/settings/')]

    def test_the_header_links_to_the_page_of_the_version(self):
        self.assertIn('/settings/', self.settings_links('/manageaccount/'))
        self.assertIn('/retro/settings/', self.settings_links('/retro/sharedbuilds/'))

    def test_the_account_page_links_to_the_settings_twice_header_included(self):
        self.assertEqual(2, self.settings_links('/manageaccount/').count('/settings/'))

    def test_the_page_draws_the_form_in_every_language(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                response = self.client.get('/settings/', HTTP_ACCEPT_LANGUAGE=language)
                page = _Page(response.content.decode('utf-8'))
                self.assertEqual(1, len(page.find('form', id='user-settings')))
                self.assertEqual(1, len(page.find('details', id='setup-more')))
