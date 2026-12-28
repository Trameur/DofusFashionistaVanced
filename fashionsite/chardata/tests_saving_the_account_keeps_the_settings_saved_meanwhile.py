# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Saving the account page writes its own fields and keeps the settings saved at the same moment."""
from unittest import mock

from django.test import TestCase

from chardata import manage_account_view, user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import UserAlias


class SavingTheAccountKeepsTheSettingsSavedMeanwhileTests(TestCase):

    def test_a_setting_saved_meanwhile_stays(self):
        user = a_password_account()
        self.client.force_login(user)
        site_language = UserAlias.objects.get(user=user).language
        load = manage_account_view._get_or_create_alias

        def then_a_setting_is_saved(owner):
            alias = load(owner)
            user_preferences.set_flag(owner, user_preferences.SWAP_DRACORUNES, True)
            return alias

        with mock.patch.object(manage_account_view, '_get_or_create_alias', side_effect=then_a_setting_is_saved):
            self.client.post('/saveaccount/', {'alias': 'Renamed', 'email': '', 'email_language': 'pt',
                                               'email_language_shown': '', 'preview_size': '150'})
        alias = UserAlias.objects.get(user=user)
        self.assertEqual(('Renamed', False, site_language), (alias.alias, alias.notify_comments, alias.language))
        self.assertTrue(user_preferences.get(user, user_preferences.SWAP_DRACORUNES))
        self.assertEqual('pt', user_preferences.email_language(user))
