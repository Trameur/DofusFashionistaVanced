# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The login pages have the banner, menu and footer of Wakfu for a reader who comes from Wakfu,
and only then."""

import re
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from chardata.wakfu_flag_for_tests import wakfu_flag

FOOTER = re.compile(r'<span class="footer-items">([^<]*)</span>')


class TheLoginPageNamesTheGameTheReaderComesFromTests(TestCase):
    def setUp(self):
        cache.clear()

    def _footer(self, path='/login_page/', on=True, **headers):
        with wakfu_flag(on), \
                mock.patch('chardata.data_versions.current_data_version', return_value='1.2.3'):
            answer = self.client.get(path, headers=headers)
        self.assertEqual(200, answer.status_code)
        return FOOTER.search(answer.content.decode('utf-8')).group(1)

    def test_a_wakfu_page_before_it_gives_the_wakfu_footer(self):
        for before, footer in (
                ('http://testserver/wakfu/setup/', 'Items up to Wakfu update 1.2.3'),
                ('http://testserver/fr/wakfu/', "Objets jusqu'à la mise à jour Wakfu 1.2.3")):
            self.assertEqual(footer, self._footer(referer=before), before)

    def test_a_wakfu_page_to_go_back_to_gives_the_wakfu_footer(self):
        self.assertEqual('Items up to Wakfu update 1.2.3',
                         self._footer('/login/?next=/wakfu/workshop/'))

    def test_the_banner_and_the_menu_are_those_of_wakfu_only_for_a_reader_who_comes_from_it(self):
        for path in ('/login_page/', '/recover_password_email/', '/check_your_email/'):
            for before, wakfu in (('/wakfu/setup/', True), ('/dofus2/', False), ('/', False)):
                with self.subTest(path=path, before=before), wakfu_flag(True):
                    page = self.client.get(path, headers={
                        'referer': 'http://testserver' + before}).content.decode('utf-8')
                    self.assertEqual(wakfu, 'bands/band_wakfu' in page)
                    self.assertEqual(wakfu, 'href="/wakfu/spells/"' in page)
                    self.assertNotIn('/wakfu/login_page/"', page)

    def test_the_login_pages_of_the_other_games_keep_their_banner(self):
        for game in ('touch', 'retro', 'dofus2'):
            with self.subTest(game=game), wakfu_flag(True):
                page = self.client.get('/%s/login_page/' % game).content.decode('utf-8')
                self.assertNotIn('bands/band_wakfu', page)
                self.assertIn('href="/%s/setup/"' % game, page)

    def test_every_other_reader_keeps_the_dofus_footer(self):
        plain = self._footer()
        self.assertNotIn('Wakfu', plain)
        for before in ('http://testserver/dofus2/', 'https://example.com/wakfu/', 'http://[bad/wakfu/'):
            self.assertEqual(plain, self._footer(referer=before), before)

    def test_the_footer_never_names_wakfu_while_it_is_closed(self):
        self.assertNotIn('Wakfu', self._footer('/login/?next=/wakfu/', on=False,
                                               referer='http://testserver/wakfu/'))
