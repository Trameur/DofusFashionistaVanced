# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account made from the login page of a build opens that build once confirmed, on this site only."""

import re
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.core import mail
from django.core.cache import cache
from django.test import TestCase

BUILD = '/fr/solution_linked/Iop/abc/?a=1'


class SignUpTests(TestCase):

    def setUp(self):
        cache.clear()
        patch = mock.patch('chardata.login_view.recaptcha_ok', return_value=True)
        patch.start()
        self.addCleanup(patch.stop)

    def _next(self, address):
        return parse_qs(urlsplit(address).query).get('next')

    def _register(self, address):
        return self.client.post(address, {'username': 'newcomer', 'email': 'new@example.test', 'password': 'a' * 40})

    def test_every_step_carries_the_page(self):
        page = self.client.get('/login_page/', {'next': BUILD}).content.decode('utf-8')
        form, = [tag for tag in re.findall(r'<form[^>]*>', page) if 'register-form' in tag]
        action = re.search(r'action="?([^" >]+)', form).group(1)
        self.assertEqual([BUILD], self._next(action))
        answer = self._register(action)
        self.assertEqual([BUILD], self._next(answer['Location']))
        waiting = self.client.get(answer['Location']).content.decode('utf-8')
        login = re.search(r"login_page/\?next=[^'\" >]+", waiting).group(0)
        self.assertEqual([BUILD], self._next(login))
        link = re.search(r'http://testserver(/\S*confirm_email\S+)', mail.outbox[0].body).group(1)
        confirmed = self.client.get(link)
        self.assertEqual([BUILD], self._next(confirmed['Location']))
        self.assertEqual(BUILD, self.client.get(confirmed['Location']).context['next_page'])

    def test_no_other_site_is_carried(self):
        for number, address in enumerate(('https://example.com/', '//example.com/', '/\\example.com/', 'javascript:alert(1)')):
            with self.subTest(address=address):
                cache.clear()
                answer = self.client.post('/register/?next=' + address, {
                    'username': 'other%d' % number, 'email': 'other%d@example.test' % number, 'password': 'a' * 40})
                self.assertIsNone(self._next(answer['Location']))
