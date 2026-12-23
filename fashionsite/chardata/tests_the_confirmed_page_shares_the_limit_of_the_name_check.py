# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The page after a confirmation counts as a name check and answers alike past the limit."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from chardata.login_view import NAME_CHECKS_PER_ADDRESS

ADDRESS, OTHER = '203.0.113.7', '203.0.113.8'


class TheConfirmedPage(TestCase):

    def setUp(self):
        cache.clear()
        User.objects.create_user('someone', 'someone@test.local', 'pw-42-solid')

    def page(self, name, address=ADDRESS):
        return Client(REMOTE_ADDR=address).get(reverse('email_confirmed_page', args=(name, 'no')))

    def test_past_the_limit_every_name_gets_the_login_page(self):
        self.assertEqual(200, self.page('someone').status_code)
        for _number in range(NAME_CHECKS_PER_ADDRESS - 1):
            self.assertEqual(404, self.page('nobody').status_code)
        for name in ('someone', 'nobody'):
            self.assertRedirects(self.page(name), reverse('login_page'),
                                 fetch_redirect_response=False)
        self.assertEqual(200, self.page('someone', OTHER).status_code)

    def test_the_name_check_counts_it_too(self):
        for _number in range(NAME_CHECKS_PER_ADDRESS):
            self.page('nobody')
        said = Client(REMOTE_ADDR=ADDRESS).post(reverse('check_if_taken'), {'username': 'nobody'})
        self.assertEqual(b'too-many', said.content)
