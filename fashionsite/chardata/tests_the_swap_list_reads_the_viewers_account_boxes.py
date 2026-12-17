# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build page and the lock picker carry the viewer's own swap list boxes, and a visitor's page carries none."""
import json
import os
import re
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.test import SimpleTestCase, TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.inclusions_view import lock_section
from chardata.models import Char
from chardata.solution_view import shared_build_path
from chardata.tests_the_set_bonus_box_shows_on_a_solved_build import a_char
from fashionistapulp.structure import set_current_game_version

STATIC = os.path.join(os.path.dirname(__file__), 'static', 'chardata')


def account_on_page(response):
    found = re.search(r'usePopupSwapAccount\((.*)\);', response.content.decode('utf-8'))
    return json.loads(found.group(1)) if found else 'missing'


class TheBuildPageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.viewer = a_password_account('viewer', 'viewer@test.local')
        user_preferences.set_flag(self.owner, user_preferences.SWAP_DRACORUNES, True)
        user_preferences.set_flag(self.viewer, user_preferences.SWAP_SET_BONUSES, False)
        self.char = a_char(self.owner, True)

    def test_the_owner_gets_the_owners_boxes(self):
        self.client.force_login(self.owner)
        account = account_on_page(self.client.get('/solution/%d/' % self.char.id, follow=True))
        self.assertEqual({'swap_dracorunes': True, 'swap_set_bonuses': True,
                          'url': '/settings/swap/'}, account)

    def test_another_player_on_a_shared_build_gets_their_own_boxes(self):
        Char.objects.filter(id=self.char.id).update(link_shared=True)
        self.client.force_login(self.viewer)
        response = self.client.get(shared_build_path(Char.objects.get(id=self.char.id)))
        self.assertEqual(200, response.status_code)
        self.assertEqual({'swap_dracorunes': False, 'swap_set_bonuses': False,
                          'url': '/settings/swap/'}, account_on_page(response))

    def test_a_visitor_gets_none(self):
        Char.objects.filter(id=self.char.id).update(link_shared=True)
        response = self.client.get(shared_build_path(Char.objects.get(id=self.char.id)))
        self.assertEqual(200, response.status_code)
        self.assertIsNone(account_on_page(response))


class TheLockPickerTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.char = a_char(self.owner, True)

    def test_the_lock_section_carries_the_accounts_boxes(self):
        user_preferences.set_flag(self.owner, user_preferences.SWAP_DRACORUNES, True)
        request = SimpleNamespace(COOKIES={}, session={}, user=self.owner)
        found = lock_section(request, self.char)['data']['swap_account']
        self.assertEqual({'swap_dracorunes': True, 'swap_set_bonuses': True,
                          'url': '/settings/swap/'}, found)

    def test_a_visitor_gets_none(self):
        request = SimpleNamespace(COOKIES={}, session={}, user=AnonymousUser())
        self.assertIsNone(lock_section(request, self.char)['data']['swap_account'])


class TheScriptsTests(SimpleTestCase):

    def script(self, name):
        with open(os.path.join(STATIC, name), encoding='utf-8') as handle:
            return handle.read()

    def test_each_box_saves_to_the_account_when_there_is_one(self):
        script = self.script('solution_popup.js')
        self.assertIn("savePopupSwapFlag('swap_dracorunes', checked);", script)
        self.assertIn("savePopupSwapFlag('swap_set_bonuses', checked);", script)
        self.assertIn('if (!popupSwapAccount || !popupSwapAccount.url) {', script)

    def test_the_account_wins_over_the_device(self):
        script = self.script('solution_popup.js')
        self.assertIn('popupDracoruneVariants = account.swap_dracorunes === true;', script)
        self.assertIn('popupSetBonuses = account.swap_set_bonuses === true;', script)

    def test_the_lock_picker_hands_the_account_to_the_popup(self):
        self.assertIn('usePopupSwapAccount(data.swap_account || null);', self.script('setup.js'))
