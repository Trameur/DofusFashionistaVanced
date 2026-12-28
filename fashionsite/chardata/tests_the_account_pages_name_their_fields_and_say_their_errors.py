# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every field of the account pages has a name, every notice is spoken, and a long player name wraps on its profile."""

import os
import re

from django.test import SimpleTestCase

HERE = os.path.dirname(__file__)


def _read(*parts):
    with open(os.path.join(HERE, *parts), encoding='utf-8') as handle:
        return handle.read()


def _template(name):
    return _read('templates', 'chardata', name)


class AccountFieldTests(SimpleTestCase):

    def test_every_visible_account_field_has_a_name(self):
        for name in ('manage_account.html', 'pw_recovery_email.html'):
            page = _template(name)
            for field in re.findall(r'<(?:input|select)\b[^\n]*', page):
                field = field.split('/>')[0]
                if re.search(r'type=["\'](?:hidden|checkbox|submit)["\']', field):
                    continue
                with self.subTest(name=name, field=field):
                    key = re.search(r'id="([^"]+)"', field).group(1)
                    self.assertTrue('aria-label=' in field or 'for="%s"' % key in page)

    def test_the_password_fields_tell_the_password_manager_which_one_they_are(self):
        page = _template('manage_account.html')
        for key, kind in (('login-password', 'current-password'), ('password', 'new-password'),
                          ('password-confirm', 'new-password')):
            self.assertIn('id="%s" class="pretty-input" autocomplete="%s"' % (key, kind), page)

    def test_every_notice_is_spoken(self):
        for name, count in (('manage_account.html', 5), ('login.html', 4)):
            notices = re.findall(r'<label id="[^"]+"[^>]*></label>', _template(name))
            self.assertEqual(count, len(notices))
            for notice in notices:
                self.assertIn('role="status"', notice)

    def test_a_long_player_name_wraps_on_its_profile(self):
        page = _template('user_profile.html').replace('\r\n', '\n')
        self.assertIn('.profile-header > div:first-child { min-width: 0; }', page)
        self.assertIn('.profile-name {\n            overflow-wrap: anywhere;', page)

    def test_the_page_numbers_of_the_encyclopedia_are_24_pixels_wide_on_a_phone(self):
        self.assertRegex(_read('static', 'chardata', 'responsive.css'),
                         r'\.fm-enhanced \.encyclopedia-page-link \{[^}]*min-width: 24px;')

    def test_a_long_build_name_wraps_on_its_profile(self):
        self.assertRegex(_template('user_profile.html'), r'\.profile-build-name \{[^}]*overflow-wrap: anywhere;')

    def test_the_grade_range_of_a_spell_stays_on_one_line(self):
        self.assertIn('.monster-hit-grade { white-space: nowrap; }', _template('encyclopedia_monster.html'))

    def test_the_phone_header_and_monster_title_keep_their_room(self):
        sheet = _read('static', 'chardata', 'responsive.css')
        self.assertRegex(sheet, r'\.fm-topnav\.fm-nav-js \.fm-topnav-in \{ row-gap: 6px; \}')
        self.assertRegex(sheet, r'h1\.encyclopedia-monster-name \{ --fm-h1-size-sm: clamp\(')
        self.assertIn('html.fm-enhanced .header-controls .login { column-gap: 4px; }', sheet)

    def test_the_page_arrows_of_the_encyclopedia_have_a_name(self):
        for name in ('encyclopedia.html', 'encyclopedia_monsters.html', 'encyclopedia_sets.html'):
            page = _template(name)
            self.assertIn('previous_page_number }}" aria-label="{% trans "Previous" %}">', page)
            self.assertIn('next_page_number }}" aria-label="{% trans "Next" %}">', page)

    def test_the_account_and_profile_headings_start_at_one_and_skip_no_level(self):
        self.assertIn('class="profile-name" aria-level="1"', _template('user_profile.html'))
        self.assertIn('class="profile-builds-title" aria-level="2"', _template('user_profile.html'))
        self.assertNotRegex(_template('manage_account.html'), r'<h3(?! aria-level="2")')

    def test_the_classic_account_page_leaves_out_its_character_on_a_phone(self):
        self.assertRegex(_read('static', 'chardata', 'responsive.css'),
                         r'\.fm-page-art:has\(\.fm-acct\) > tbody > tr > td:has\(> img\) \{ display: none; \}')
