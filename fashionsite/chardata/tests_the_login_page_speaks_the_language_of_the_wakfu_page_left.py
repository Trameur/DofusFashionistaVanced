# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A reader sent to sign in by a Wakfu page in French reads the sign-in pages in French."""

import html
import re
from urllib.parse import unquote

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from chardata.wakfu_flag_for_tests import wakfu_flag

LANG = re.compile(r'<html[^>]*\slang="?([a-z]{2})')


class TheLoginPageSpeaksTheLanguageOfTheWakfuPageLeftTests(TestCase):

    def setUp(self):
        cache.clear()

    def language(self, path='/login_page/', on=True, browser='en', **headers):
        with wakfu_flag(on):
            answer = self.client.get(path, headers={'accept-language': browser, **headers})
        self.assertEqual(200, answer.status_code)
        return LANG.search(answer.content.decode('utf-8')).group(1)

    def test_the_address_of_the_wakfu_page_left_decides(self):
        for code in ('fr', 'es', 'pt', 'de'):
            self.assertEqual(code, self.language(
                referer='http://testserver/%s/wakfu/setup/' % code), code)
            self.assertEqual(code, self.language('/login/?next=/%s/wakfu/setup/' % code), code)
            self.assertEqual(code, self.language(
                '/check_your_email/?next=/%s/wakfu/setup/' % code), code)

    @override_settings(DEBUG=True)
    def test_the_whole_password_reset_is_in_that_language_with_its_mail(self):
        User.objects.create_user('lost', 'lost@example.test', 'pw-42-solid')

        def step(url, posted=None):
            with wakfu_flag(True):
                send = self.client.get if posted is None else self.client.post
                answer = send(url, posted, headers={'accept-language': 'en'})
            self.assertEqual(200, answer.status_code, url)
            page = answer.content.decode('utf-8')
            self.assertEqual('fr', LANG.search(page).group(1), url)
            return page

        def link(page, start):
            [found] = {one for one in re.findall(r'\b(?:href|action)="?(%s[^" >]*)' % start, page)
                       if 'next=' in one}
            return html.unescape(found)

        page = step('/login_page/?next=/fr/wakfu/setup/')
        page = step(link(page, '/recover_password_email/'))
        step(link(page, '/recover_password/'), {'email': 'lost@example.test'})
        [sent] = mail.outbox
        self.assertIn('mot de passe', sent.subject)
        address = re.search(r'http://testserver(\S+)', sent.body).group(1)
        page = step(link(step(address), '/do_recover_password/'),
                    {'new_password': 'short', 'confirm_password': 'short'})
        self.assertIn('8 caract', page)
        page = step(link(page, '/do_recover_password/'),
                    {'new_password': 'pw-43-solid', 'confirm_password': 'pw-43-solid'})
        self.assertIn('/fr/wakfu/setup/', unquote(link(page, '/fr/login_page/')))

    def test_a_reset_asked_from_elsewhere_keeps_its_plain_addresses(self):
        User.objects.create_user('lost', 'lost@example.test', 'pw-42-solid')
        for asked in ('', '?next=https://example.com/fr/wakfu/', '?next=//example.com/fr/wakfu/'):
            mail.outbox.clear()
            cache.clear()
            with wakfu_flag(True):
                self.client.post('/recover_password/' + asked, {'email': 'lost@example.test'},
                                 headers={'accept-language': 'en'})
            self.assertNotIn('next=', mail.outbox[0].body, asked)

    def test_without_a_language_in_that_address_the_browser_decides(self):
        self.assertEqual('de', self.language(browser='de',
                                             referer='http://testserver/wakfu/setup/'))

    def test_another_site_another_game_and_a_closed_wakfu_change_nothing(self):
        self.assertEqual('en', self.language(referer='https://example.com/fr/wakfu/'))
        self.assertEqual('en', self.language(referer='http://testserver/fr/dofus2/'))
        self.assertEqual('en', self.language(on=False, referer='http://testserver/fr/wakfu/'))

    def test_the_next_page_goes_back_to_the_browsers_language(self):
        self.assertEqual('fr', self.language(referer='http://testserver/fr/wakfu/'))
        self.assertEqual('en', self.language())

    @override_settings(DEBUG=True)
    def test_the_mail_that_confirms_the_account_is_in_that_language(self):
        with wakfu_flag(True):
            answer = self.client.post(
                '/register/?next=/fr/wakfu/setup/',
                {'username': 'newcomer', 'email': 'new@example.test', 'password': 'pw-42-solid'},
                headers={'accept-language': 'en'})
        self.assertEqual(302, answer.status_code)
        [sent] = mail.outbox
        self.assertIn('Bienvenue', sent.subject)
