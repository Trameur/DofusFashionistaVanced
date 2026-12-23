# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account that keeps its new builds out of the gallery is obeyed by every door without a publish box: Quick Start, imports, natural-language builds and copies of someone else's build."""
from django.test import RequestFactory, TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_build, a_password_account
from chardata.coaching_view import create_build
from chardata.create_project_view import wants_to_publish
from chardata.version_copy import copy_publishes
from fashionistapulp.structure import set_current_game_version


class _Publishing(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.private = a_password_account()
        self.public = a_password_account('neighbour', 'neighbour@test.local')
        user_preferences.set_flag(self.private, user_preferences.PUBLISH_NEW_BUILDS, False)

    def request(self, user, data=None):
        request = RequestFactory().post('/', data or {})
        request.user = user
        request.game_version = 'dofus3'
        return request


class ADoorWithoutABoxReadsTheSettingTests(_Publishing):

    def test_a_page_without_a_box_follows_the_account(self):
        self.assertFalse(wants_to_publish(self.request(self.private)))
        self.assertTrue(wants_to_publish(self.request(self.public)))

    def test_the_box_of_the_page_still_wins(self):
        self.assertTrue(wants_to_publish(self.request(self.private,
                                                      {'publish_choice': '1', 'publish': 'on'})))
        self.assertFalse(wants_to_publish(self.request(self.public, {'publish_choice': '1'})))

    def test_a_build_made_for_an_import_or_a_sentence_follows_the_account(self):
        set_current_game_version('dofus3')
        self.assertFalse(create_build(self.request(self.private), 'Iop', 200, {'str'}, 'dofus3')
                         .auto_publish)
        self.assertTrue(create_build(self.request(self.public), 'Iop', 200, {'str'}, 'dofus3')
                        .auto_publish)

    def test_a_build_asked_private_stays_private_whatever_the_account_says(self):
        set_current_game_version('dofus3')
        self.assertFalse(create_build(self.request(self.public), 'Iop', 200, {'str'}, 'dofus3',
                                      private=True).auto_publish)

    def test_a_copy_of_someone_elses_build_follows_the_account(self):
        theirs = a_build(self.public, shared=True)
        self.assertFalse(copy_publishes(self.request(self.private), theirs))
