# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""/setup/ starts a new build from its owner's Settings: the owner sees and keeps them, everyone else gets the site's, and no existing build moves."""
import json

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import Char, CharBaseStats
from chardata.tests_a_setup_option_group_is_stored_only_when_the_player_changed_it import (
    _Creations, markers)
from chardata.tests_the_setup_more_options_post_todays_build_until_the_player_changes_them import (
    drawn_values, section_table)
from chardata.tests_the_setup_page_draws_the_live_weights_panel import setup_page
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.structure import set_current_game_version

OWN_NOTE = 'These options start from your settings. Changes here apply to this build only.'
SITE_NOTE = 'Left as they are, these options start your build like any new build.'
DOFUS3 = {'groups': ['exos', 'scrolls'],
          'fields': {'ap_exo': 'no', 'mp_exo': 'gelano', 'range_exo': 'yes', 'scrolling': 'clean'}}
RETRO = {'groups': ['exos'], 'fields': {'ap_exo': '2', 'mp_exo': '1', 'range_exo': '0'}}


def publish_box(page):
    boxes = [attrs for attrs, _ in page.find('input', id='publish-cb')]
    assert len(boxes) == 1, boxes
    return boxes[0]


class _Owners(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.other = a_password_account('neighbour', 'neighbour@test.local')
        user_preferences.set_new_build_defaults(self.owner, 'dofus3', DOFUS3)
        user_preferences.set_new_build_defaults(self.owner, 'retro', RETRO)
        user_preferences.set_flag(self.owner, user_preferences.PUBLISH_NEW_BUILDS, False)

    def page_of(self, user, version='dofus3'):
        if user is None:
            self.client.logout()
        else:
            self.client.force_login(user)
        return setup_page(self.client, version)


class TheOwnerSeesTheirDefaultsTests(_Owners):

    def test_the_owner_page_draws_the_stored_values_and_lists_them(self):
        html, page = self.page_of(self.owner)
        values = drawn_values(page)
        for name, value in DOFUS3['fields'].items():
            self.assertEqual(value, values[name], name)
        self.assertEqual(DOFUS3, section_table(html)['profile'])
        self.assertIn(OWN_NOTE, html)
        self.assertNotIn(SITE_NOTE, html)

    def test_the_owner_publish_box_follows_the_setting(self):
        html, page = self.page_of(self.owner)
        self.assertNotIn('checked', publish_box(page))

    def test_the_versions_keep_apart(self):
        html, page = self.page_of(self.owner, 'retro')
        self.assertEqual(RETRO, section_table(html)['profile'])
        self.assertEqual('2', drawn_values(page)['ap_exo'])


class EveryoneElseGetsTheSiteDefaultsTests(_Owners):

    def test_another_account_and_a_guest_draw_the_same_page_as_before(self):
        plain = a_password_account('plain', 'plain@test.local')
        html, page = self.page_of(plain)
        expected = drawn_values(page)
        for user in (self.other, None):
            with self.subTest(user=user):
                html, page = self.page_of(user)
                self.assertEqual(expected, drawn_values(page))
                self.assertNotIn('profile', section_table(html))
                self.assertIn(SITE_NOTE, html)

    def test_another_account_has_its_publish_box_checked(self):
        html, page = self.page_of(self.other)
        self.assertIn('checked', publish_box(page))

    def test_a_guest_reads_no_account_values(self):
        self.assertIsNone(user_preferences.new_build_defaults(AnonymousUser(), 'dofus3'))


class TheScriptKeepsTheOwnersValuesTests(_Owners):

    def test_a_level_change_keeps_the_profile_fields_and_moves_the_others(self):
        html, page = self.page_of(self.owner, 'retro')
        table = section_table(html)
        current = drawn_values(page)
        moved = run_script(self, 'var table = %s; var current = %s;'
                                 ' var kept = setupMoreFollow(table, 200, 50, current, {},'
                                 ' setupMoreProfileTouched(table)).values;'
                                 ' var plain = setupMoreFollow(table, 200, 50, current, {}, {}).values;'
                                 ' return [kept.mp_exo, plain.mp_exo];'
                           % (json.dumps(table), json.dumps(current)))
        self.assertEqual([None, '0'], moved)

    def test_a_table_without_a_profile_touches_nothing(self):
        self.assertEqual({}, run_script(self, 'return setupMoreProfileTouched({groups: []});'))


class TheCreatedBuildTests(_Creations):

    def test_the_owner_values_posted_by_the_page_are_stored(self):
        fields = [(name, value) for name, value in DOFUS3['fields'].items()]
        char = self.create('dofus3', fields + markers(*DOFUS3['groups']))
        stored = self.stored(char)
        self.assertEqual((False, 'gelano', True),
                         tuple(stored['options'][key] for key in ('ap_exo', 'mp_exo', 'range_exo')))
        self.assertEqual({0}, {row[1] for row in stored['scrolls']})

    def test_saving_settings_leaves_the_existing_builds_alone(self):
        char = self.create('dofus3')
        before = self.stored(char)
        user_preferences.set_new_build_defaults(self.owner, 'dofus3', DOFUS3)
        self.client.force_login(self.owner)
        response = self.client.post('/settings/save/', {'new_builds': '1', 'scrolling': 'clean',
                                                        'publish_new_builds': '0'})
        self.assertEqual(200, response.status_code)
        self.assertEqual(before, self.stored(Char.objects.get(pk=char.pk)))
        self.assertEqual(before['scrolls'], sorted(CharBaseStats.objects.filter(char=char)
                                                   .values_list('stat', 'scrolled_value',
                                                                'total_value')))
