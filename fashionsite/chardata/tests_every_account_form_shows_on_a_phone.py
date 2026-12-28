# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""No phone rule of the shared sheet hides a field of the account pages, in any of the three designs."""

import re

from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata.login_view import _generate_token_for_password_reset
from chardata.tests_the_setup_stylesheet_support import stylesheet

DESIGNS = ('', 'fm-enhanced', 'fm-modern')
FIELDS = 'input:not([type=hidden]), select, button, p.text'


def hiding_selectors():
    return [selector for rule in stylesheet('responsive.css')
            if rule['declarations'].get('display', ('',))[0] == 'none'
            for selector in rule['selectors'] if '.fm-' in selector and '::' not in selector]


class EveryAccountFormShowsOnAPhoneTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('reader', 'reader@example.test', 'pw-42-solid')
        self.reset = '/do_recover_password/reader/%s/' % _generate_token_for_password_reset(
            self.user.username, self.user.password, self.user.email)

    def main(self, path):
        page = BeautifulSoup(self.client.get(path).content, 'html5lib')
        self.assertTrue(page.select('.fm-acct'), path)
        return page

    def hidden(self, page, design):
        page.html['class'] = [design, 'fm-light']
        gone = {id(inner) for selector in hiding_selectors() for box in page.select(selector)
                for inner in [box, *box.find_all(True)]}
        return [str(field)[:80] for card in page.select('.fm-acct') for field in card.select(FIELDS)
                if id(field) in gone]

    def check(self, *paths):
        for path in paths:
            page = self.main(path)
            for design in DESIGNS:
                with self.subTest(path=re.sub(r'/[^/]{20,}/', '/token/', path), design=design):
                    self.assertEqual([], self.hidden(page, design))

    def test_the_signed_out_pages_keep_their_fields(self):
        self.check('/login_page/', '/recover_password_email/', self.reset, '/email_confirmed/reader/no/')

    def test_the_account_page_keeps_its_fields(self):
        self.client.force_login(self.user)
        self.check('/manageaccount/')

    def test_the_classic_design_still_leaves_out_the_picture_beside_the_form(self):
        page = self.main(self.reset)
        page.html['class'] = ['fm-light']
        picture = page.select_one('table.fm-page-art > tbody > tr > td > img').parent
        self.assertTrue(any(picture in page.select(selector) for selector in hiding_selectors()))
