# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A login started on a Wakfu page ends on that page, after the guest builds are claimed."""

from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from chardata.wakfu_flag_for_tests import wakfu_flag

PAGE = '/fr/wakfu/setup/?a=1&b=2'
CLAIM = 'saveprojecttouser'


class ALoginFromWakfuGoesBackToWakfuTests(TestCase):
    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)

    def _page(self, path='/login_page/', **headers):
        return self.client.get(path, headers=headers).content.decode('utf-8')

    def _sign_in(self):
        self.client.force_login(User.objects.create_user('Reader', 'reader@example.com', 'x'))

    def test_the_password_and_google_logins_come_back_through_the_claiming_page(self):
        answer = self.client.get('/login_page/', headers={'referer': 'http://testserver' + PAGE})
        self.assertEqual(PAGE, answer.context['page_before'])
        again = answer.context['login_again_url']
        self.assertEqual({'next': [PAGE]}, parse_qs(urlsplit(again).query))
        text = answer.content.decode('utf-8')
        google = text.split('/login/google-oauth2/')[1].split('"')[0]
        self.assertEqual({'next': [again]}, parse_qs(google.lstrip('?')))
        self.assertNotIn('location.replace', text)

    def test_a_signed_in_reader_goes_back_only_once_the_builds_are_claimed(self):
        self._sign_in()
        text = self._page('/login_page/?next=/wakfu/setup/')
        self.assertIn('location.replace("/wakfu/setup/")', text)
        self.assertLess(text.index(CLAIM), text.index('location.replace'))

    def test_no_other_site_is_ever_gone_to(self):
        self._sign_in()
        for next_page in ('https://example.com/wakfu/', '//example.com/wakfu/',
                          '/\\example.com/wakfu/', 'http://testserver//example.com/wakfu/',
                          '////fr/wakfu/', 'http://testserver//fr/wakfu/'):
            text = self.client.get('/login_page/', {'next': next_page}).content.decode('utf-8')
            self.assertNotIn('location.replace', text, next_page)
        text = self._page('/login_page/?next=javascript:/wakfu/')
        self.assertIn('location.replace("/wakfu/")', text)

    @override_settings(DEBUG=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_a_new_account_goes_back_too(self):
        text = self._page(referer='http://testserver/wakfu/setup/')
        action = text.split('id="register-form" action="')[1].split('"')[0]
        sent = self.client.post(action, {'username': 'Newcomer', 'password': 'x' * 64,
                                         'email': 'newcomer@example.com'})
        self.assertIn('login_page/?next=%2Fwakfu%2Fsetup%2F',
                      self.client.get(sent.url).content.decode('utf-8'))
        link = mail.outbox[0].body.split()[-1]
        confirmed = self.client.get(link[link.index('/', 8):])
        self.assertTrue(User.objects.get(username='Newcomer').is_active)
        self.assertEqual({'next': ['/wakfu/setup/']}, parse_qs(urlsplit(confirmed.url).query))

    def test_a_dofus_login_is_what_it_was(self):
        self.assertIn('next=%2Flogin_page%2F"', self._page(referer='http://testserver/setup/'))
        self.assertIn('action="%s"' % reverse('register'), self._page())
