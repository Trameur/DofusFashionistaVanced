# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A signed-out reader of their own build is told to log in, and comes back to the page they asked for."""
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char
from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import (
    TailorSavesThePendingEditsFirstTests as Engine)

SCRIPT = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}


class SignedOutOwnerTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('someone', 's@example.com', 'x')
        self.char = Char.objects.create(owner=self.owner, name='Mine', char_name='Mine', char_class='Iop',
                                        level=200, link_shared=False)
        self.page = '/fr/project/%d/?from=mail&n=1' % self.char.id

    def log_in_link(self, page):
        links = [link['href'] for link in BeautifulSoup(page.content, 'html.parser').select('a[href*="login_page/?next="]')]
        return links[0] if links else None

    def test_the_refusal_offers_the_login_page_and_keeps_the_address(self):
        page = self.client.get(self.page)
        self.assertEqual(403, page.status_code)
        link = self.log_in_link(page)
        self.assertEqual([self.page], parse_qs(urlsplit(link).query)['next'])
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(link), 'window.location.replace')
        self.assertEqual(200, self.client.get(self.page).status_code)

    def test_a_form_refused_to_a_signed_out_reader_points_at_the_page_it_came_from(self):
        page = self.client.post('/fr/duplicatemyproject/%d/' % self.char.id, {},
                                HTTP_REFERER='http://testserver' + self.page)
        self.assertEqual(403, page.status_code)
        self.assertEqual([self.page], parse_qs(urlsplit(self.log_in_link(page)).query)['next'])

    def test_the_settings_form_asks_to_log_in_and_comes_back(self):
        answer = self.client.post('/fr/settings/save/', {'from_page': '1'})
        self.assertRedirects(answer, '/fr/login_page/?next=%2Ffr%2Fsettings%2F')

    def test_another_account_is_not_told_to_log_in(self):
        self.client.force_login(User.objects.create_user('other', 'o@example.com', 'x'))
        page = self.client.get(self.page)
        self.assertEqual(403, page.status_code)
        self.assertIsNone(self.log_in_link(page))

    def test_the_login_page_only_opens_a_page_of_this_site(self):
        self.client.force_login(self.owner)
        for address in ('https://elsewhere.example/', '//elsewhere.example/', '/\\elsewhere.example', 'javascript:alert(1)', ''):
            with self.subTest(address=address):
                self.assertNotContains(self.client.get('/login_page/', {'next': address}), 'window.location.replace')

    def test_a_reader_still_signed_out_stays_on_the_login_page(self):
        page = self.client.get('/login/?next=/workshop/')
        self.assertNotContains(page, 'window.location.replace')
        self.assertContains(page, 'login%2F%3Fnext%3D%2Fworkshop%2F')

    def test_a_script_reads_whether_to_log_in(self):
        path = '/fr/setitemlocked/%d/' % self.char.id
        out = self.client.post(path, {}, **SCRIPT)
        self.client.force_login(User.objects.create_user('other', 'o@example.com', 'x'))
        elsewhere = self.client.post(path, {}, **SCRIPT)
        self.assertEqual([403, 403], [out.status_code, elsewhere.status_code])
        self.assertEqual([True, False], [out.json()['login'], elsewhere.json()['login']])
        self.assertNotEqual(out.json()['message'], elsewhere.json()['message'])

    def test_a_refused_save_says_the_reason_of_the_server(self):
        self.assertEqual(['why', 'The changes could not be saved. Try again.'], Engine.run_script(self, """
            var said = [], refuse = null;
            alert = function(text) { said.push(text); };
            $.post = function() {
                var reject;
                return {fail: function(run) { reject = run; return this; }, always: function(next) {
                    refuse = function(answer) { reject(answer); next(); };
                }};
            };
            saveStateEngine('/optionspost/7/', function() { return 'a=1'; });
            refuse({responseJSON: {message: 'why'}});
            saveStateEngine('/optionspost/7/', function() { return 'a=2'; });
            refuse({});
            return said;"""))
