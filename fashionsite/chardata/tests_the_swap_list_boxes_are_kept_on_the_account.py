# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The two swap list boxes are stored on the account, saved by a small endpoint and by the Settings page."""
import os
import re

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import UserAlias
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
from fashionistapulp.structure import set_current_game_version

SWAP = '/settings/swap/'
SAVE = '/settings/save/'
LOCALE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'locale')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class TheFlagsAreStoredTests(TestCase):

    def test_only_the_set_bonuses_are_on_by_default(self):
        user = a_password_account()
        self.assertEqual({'swap_dracorunes': False, 'swap_set_bonuses': True},
                         user_preferences.swap_flags(user))

    def test_a_visitor_has_no_flags(self):
        self.assertIsNone(user_preferences.swap_flags(AnonymousUser()))

    def test_the_set_bonus_flag_is_stored(self):
        user = a_password_account()
        user_preferences.set_flag(user, user_preferences.SWAP_SET_BONUSES, False)
        self.assertFalse(user_preferences.get(user, user_preferences.SWAP_SET_BONUSES))
        self.assertFalse(user_preferences.get(user, user_preferences.SWAP_DRACORUNES))

    def test_a_malformed_set_bonus_flag_is_dropped(self):
        user = a_password_account()
        UserAlias.objects.filter(user=user).update(
            preferences={user_preferences.SWAP_SET_BONUSES: 'yes'})
        self.assertEqual({}, user_preferences.read(user))


class TheSwapEndpointTests(TestCase):

    def test_an_account_saves_each_box(self):
        user = a_password_account()
        self.client.force_login(user)
        for key in ('swap_dracorunes', 'swap_set_bonuses'):
            with self.subTest(key=key):
                self.assertEqual(200, self.client.post(SWAP, {'key': key, 'on': 'true'}).status_code)
                self.assertTrue(user_preferences.get(user, key))
                self.assertEqual(200, self.client.post(SWAP, {'key': key, 'on': 'false'}).status_code)
                self.assertFalse(user_preferences.get(user, key))

    def test_a_visitor_is_refused(self):
        response = self.client.post(SWAP, {'key': 'swap_dracorunes', 'on': 'true'})
        self.assertEqual(403, response.status_code)
        self.assertFalse(UserAlias.objects.exists())

    def test_a_get_is_not_allowed(self):
        self.client.force_login(a_password_account())
        self.assertEqual(405, self.client.get(SWAP).status_code)

    def test_an_unknown_key_or_value_is_refused(self):
        user = a_password_account()
        self.client.force_login(user)
        for posted in ({'key': 'publish_new_builds', 'on': 'false'},
                       {'key': 'favourite_colour', 'on': 'true'},
                       {'key': 'swap_dracorunes', 'on': '1'},
                       {'key': 'swap_dracorunes'}):
            with self.subTest(posted=posted):
                self.assertEqual(400, self.client.post(SWAP, posted).status_code)
        self.assertEqual({}, user_preferences.read(user))

    def test_the_other_settings_are_kept(self):
        user = a_password_account()
        user_preferences.set_flag(user, user_preferences.PUBLISH_NEW_BUILDS, False)
        self.client.force_login(user)
        self.client.post(SWAP, {'key': 'swap_set_bonuses', 'on': 'true'})
        self.assertFalse(user_preferences.get(user, user_preferences.PUBLISH_NEW_BUILDS))


class TheSettingsPageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.user = a_password_account()
        self.client.force_login(self.user)

    def boxes(self):
        page = _Page(self.client.get('/settings/').content.decode('utf-8'))
        return {attrs['name']: 'checked' in attrs for attrs, _ in page.find('input')
                if attrs.get('type') == 'checkbox'
                and attrs.get('name') in ('swap_dracorunes', 'swap_set_bonuses')}

    def test_the_page_checks_only_the_set_bonuses_by_default(self):
        self.assertEqual({'swap_dracorunes': False, 'swap_set_bonuses': True}, self.boxes())

    def test_the_page_saves_both_boxes(self):
        self.client.post(SAVE, {'from_page': '1', 'swap_dracorunes': ['0', '1'],
                                'swap_set_bonuses': ['0', '1']})
        self.assertTrue(user_preferences.get(self.user, 'swap_dracorunes'))
        self.assertTrue(user_preferences.get(self.user, 'swap_set_bonuses'))
        self.assertEqual({'swap_dracorunes': True, 'swap_set_bonuses': True}, self.boxes())
        self.client.post(SAVE, {'from_page': '1', 'swap_dracorunes': '0',
                                'swap_set_bonuses': '0'})
        self.assertEqual({'swap_dracorunes': False, 'swap_set_bonuses': False}, self.boxes())

    def test_every_language_has_the_group_strings(self):
        for language in LANGUAGES:
            with open(os.path.join(LOCALE, language, 'LC_MESSAGES', 'django.po'),
                      encoding='utf-8') as handle:
                catalogue = handle.read()
            for text in ('Swap list', 'Show Dracorune variants', 'Take set bonuses into account'):
                with self.subTest(language=language, text=text):
                    found = re.search(r'msgid "%s"\r?\nmsgstr "(.*)"' % re.escape(text), catalogue)
                    self.assertIsNotNone(found)
                    self.assertEqual(language == 'en', found.group(1) == '')
                    self.assertNotIn('\u2014', found.group(1))
                    self.assertNotIn('\u2013', found.group(1))
