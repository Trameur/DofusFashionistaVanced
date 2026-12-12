# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The settings are saved on the account only, keep only what the site knows, stay under their cap, and go when the account goes."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion import destroy_account
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import UserAlias

SAVE = '/settings/save/'


class OnlyAnAccountSavesSettingsTests(TestCase):

    def test_a_visitor_without_an_account_is_refused(self):
        response = self.client.post(SAVE, {user_preferences.SWAP_DRACORUNES: '1'})
        self.assertEqual(403, response.status_code)
        self.assertFalse(UserAlias.objects.exists())

    def test_a_visitor_reads_the_site_defaults(self):
        from django.contrib.auth.models import AnonymousUser
        self.assertFalse(user_preferences.get(AnonymousUser(), user_preferences.SWAP_DRACORUNES))
        self.assertTrue(user_preferences.get(AnonymousUser(), user_preferences.PUBLISH_NEW_BUILDS))

    def test_a_get_saves_nothing(self):
        user = a_password_account()
        self.client.force_login(user)
        self.assertEqual(405, self.client.get(SAVE).status_code)

    def test_the_swap_box_is_saved_and_read_back_for_the_account_alone(self):
        user = a_password_account()
        other = a_password_account('neighbour', 'neighbour@test.local')
        self.client.force_login(user)
        response = self.client.post(SAVE, {user_preferences.SWAP_DRACORUNES: '1'})
        self.assertEqual(200, response.status_code)
        self.assertTrue(user_preferences.get(user, user_preferences.SWAP_DRACORUNES))
        self.assertFalse(user_preferences.get(other, user_preferences.SWAP_DRACORUNES))
        self.client.post(SAVE, {user_preferences.SWAP_DRACORUNES: '0'})
        self.assertFalse(user_preferences.get(user, user_preferences.SWAP_DRACORUNES))

    def test_an_account_without_an_alias_row_gets_one_on_its_first_save(self):
        user = User.objects.create_user('bare', 'bare@test.local', 'pw-bare-5')
        user_preferences.set_swap_dracorunes(user, True)
        self.assertTrue(UserAlias.objects.get(user=user).preferences[user_preferences.SWAP_DRACORUNES])

    def test_a_first_save_racing_another_one_finds_the_row_it_created(self):
        user = a_password_account()
        empty = UserAlias.objects.none()
        with mock.patch.object(UserAlias.objects, 'filter', return_value=empty):
            user_preferences.set_swap_dracorunes(user, True)
        self.assertEqual(1, UserAlias.objects.filter(user=user).count())
        self.assertTrue(user_preferences.get(user, user_preferences.SWAP_DRACORUNES))

    def test_a_partial_save_keeps_the_settings_not_posted(self):
        user = a_password_account()
        user_preferences.set_flag(user, user_preferences.PUBLISH_NEW_BUILDS, False)
        self.client.force_login(user)
        self.client.post(SAVE, {user_preferences.SWAP_DRACORUNES: '1'})
        self.assertFalse(user_preferences.get(user, user_preferences.PUBLISH_NEW_BUILDS))


class OnlyKnownSettingsAreKeptTests(TestCase):

    def test_an_unknown_posted_key_is_not_stored(self):
        user = a_password_account()
        self.client.force_login(user)
        self.client.post(SAVE, {'favourite_colour': 'red', user_preferences.SWAP_DRACORUNES: '1'})
        self.assertEqual({user_preferences.SWAP_DRACORUNES: True},
                         UserAlias.objects.get(user=user).preferences)

    def test_unknown_or_malformed_stored_values_are_dropped_on_read(self):
        user = a_password_account()
        UserAlias.objects.filter(user=user).update(preferences={
            'favourite_colour': 'red',
            user_preferences.SWAP_DRACORUNES: 'yes',
            user_preferences.NEW_BUILDS: {
                'nowhere': {'groups': ['exos'], 'fields': {'ap_exo': '0'}},
                'dofus3': {'groups': ['exos', 'teleport'],
                           'fields': {'ap_exo': '0', 'mp_exo': 3, 'x' * 100: '1'}},
                'retro': {'groups': ['teleport'], 'fields': {}},
            }})
        self.assertEqual({user_preferences.NEW_BUILDS: {
            'dofus3': {'groups': ['exos'], 'fields': {'ap_exo': '0'}}}},
            user_preferences.read(user))

    def test_an_empty_entry_gives_the_version_back_to_the_site_defaults(self):
        user = a_password_account()
        entry = {'groups': ['scrolls'], 'fields': {'scrolling': 'clean'}}
        user_preferences.set_new_build_defaults(user, 'dofus3', entry)
        self.assertEqual(entry, user_preferences.new_build_defaults(user, 'dofus3'))
        user_preferences.set_new_build_defaults(user, 'dofus3', None)
        self.assertIsNone(user_preferences.new_build_defaults(user, 'dofus3'))


class TheSettingsStayUnderTheirCapTests(TestCase):

    def test_settings_past_the_cap_are_refused_and_the_row_kept(self):
        user = a_password_account()
        user_preferences.set_swap_dracorunes(user, True)
        fields = {'field%d' % index: 'v' * user_preferences.MAX_VALUE for index in range(500)}
        with self.assertRaises(user_preferences.TooLarge):
            user_preferences.set_new_build_defaults(user, 'dofus3',
                                                    {'groups': ['dofus'], 'fields': fields})
        self.assertEqual({user_preferences.SWAP_DRACORUNES: True},
                         UserAlias.objects.get(user=user).preferences)


class TheSettingsGoWithTheAccountTests(TestCase):

    def test_deleting_the_account_removes_its_settings_and_leaves_others(self):
        user = a_password_account()
        other = a_password_account('neighbour', 'neighbour@test.local')
        for account in (user, other):
            user_preferences.set_new_build_defaults(
                account, 'dofus3', {'groups': ['scrolls'], 'fields': {'scrolling': 'clean'}})
        destroy_account(user.pk)
        self.assertFalse(UserAlias.objects.filter(user_id=user.pk).exists())
        self.assertEqual({'groups': ['scrolls'], 'fields': {'scrolling': 'clean'}},
                         user_preferences.new_build_defaults(other, 'dofus3'))
