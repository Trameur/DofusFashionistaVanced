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
    drawn_values, group_fields, section_table)
from chardata.tests_the_setup_page_draws_the_live_weights_panel import setup_page
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.structure import set_current_game_version

OWN_NOTE = 'These options start from your settings. Changes here apply to this build only.'
SITE_NOTE = 'Left as they are, these options start your build like any new build.'
DOFUS3 = {'groups': ['exos', 'scrolls'],
          'fields': {'ap_exo': 'no', 'mp_exo': 'gelano', 'range_exo': 'yes', 'scrolling': 'clean'}}
RETRO = {'groups': ['exos'], 'fields': {'ap_exo': '2', 'mp_exo': '1', 'range_exo': '0'}}
RETRO_KEPT = {'groups': ['exos'], 'fields': {'ap_exo': '2'}}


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
        self.assertEqual(RETRO_KEPT, section_table(html)['profile'])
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

    def test_a_level_change_keeps_the_stored_fields_and_moves_the_others_of_their_group(self):
        html, page = self.page_of(self.owner, 'retro')
        table = section_table(html)
        current = drawn_values(page)
        moved = run_script(self, 'var table = %s; var current = %s;'
                                 ' var kept = setupMoreFollow(table, 200, 50, current, {},'
                                 ' setupMoreProfileTouched(table)).values;'
                                 ' return [kept.ap_exo === undefined, kept.mp_exo];'
                           % (json.dumps(table), json.dumps(current)))
        self.assertEqual([True, '0'], moved)

    def test_a_table_without_a_profile_touches_nothing(self):
        self.assertEqual({}, run_script(self, 'return setupMoreProfileTouched({groups: []});'))


class TheCreatedBuildTests(_Creations):

    def page_post(self, level):
        """What the owner's /setup/ page posts once its level is set: the section's fields and the markers its script adds."""
        self.client.force_login(self.owner)
        html, page = setup_page(self.client, 'dofus3')
        table = section_table(html)
        values, groups = run_script(
            self, 'var table = %s; var values = %s;'
                  ' var moved = setupMoreFollow(table, 200, %d, values, {},'
                  ' setupMoreProfileTouched(table)).values;'
                  ' for (var key in moved) { values[key] = moved[key]; }'
                  ' return [values, setupMoreChanged(table.groups,'
                  ' setupMoreDefaults(table, %d), values)];'
                  % (json.dumps(table), json.dumps(drawn_values(page)), level, level))
        names = group_fields(table)
        return [(name, value) for name, value in values.items()
                if name in names and value is not None] + markers(*groups)

    def exos(self, char):
        options = self.stored(char)['options']
        return tuple(options[key] for key in ('ap_exo', 'mp_exo', 'range_exo'))

    def test_the_owner_values_posted_by_the_page_are_stored(self):
        user_preferences.set_new_build_defaults(self.owner, 'dofus3', DOFUS3)
        char = self.create('dofus3', self.page_post(200))
        self.assertEqual((False, 'gelano', True), self.exos(char))
        self.assertEqual({0}, {row[1] for row in self.stored(char)['scrolls']})

    def test_a_range_exo_alone_leaves_a_low_build_its_level_exos(self):
        user_preferences.set_new_build_defaults(
            self.owner, 'dofus3', {'groups': ['exos'], 'fields': {'range_exo': 'yes'}})
        self.assertEqual((False, False, True), self.exos(self.create('dofus3', self.page_post(100),
                                                                     level=100)))

    def test_saving_settings_leaves_the_existing_builds_alone(self):
        char = self.create('dofus3')
        before = self.stored(char)
        published = Char.objects.get(pk=char.pk).auto_publish
        self.assertTrue(published)
        user_preferences.set_new_build_defaults(self.owner, 'dofus3', DOFUS3)
        self.client.force_login(self.owner)
        response = self.client.post('/settings/save/', {'new_builds': '1', 'scrolling': 'clean',
                                                        'publish_new_builds': '0'})
        self.assertEqual(200, response.status_code)
        self.assertEqual(before, self.stored(Char.objects.get(pk=char.pk)))
        self.assertEqual(published, Char.objects.get(pk=char.pk).auto_publish)
        self.assertIn('dofus', user_preferences.new_build_defaults(self.owner, 'dofus3')['groups'])
        self.assertEqual(before['scrolls'], sorted(CharBaseStats.objects.filter(char=char)
                                                   .values_list('stat', 'scrolled_value',
                                                                'total_value')))


class APassiveAboveTheLevelIsDroppedByTheServerTests(_Creations):

    def test_a_posted_passive_above_the_level_is_not_required(self):
        from chardata.required_passives import OFFERED_FIELD
        from chardata.tests_a_quick_start_build_takes_its_owners_defaults import a_passive_above
        from fashionistapulp.model import REQUIRED_PASSIVES_OPTION
        field, spell_id = a_passive_above(100)
        posted = [(field, 'on'), (OFFERED_FIELD, '1')] + markers('passives')
        high = self.stored(self.create('dofus3', posted))['options']
        low = self.stored(self.create('dofus3', posted, level=100))['options']
        self.assertIn(spell_id, high.get(REQUIRED_PASSIVES_OPTION, []))
        self.assertNotIn(spell_id, low.get(REQUIRED_PASSIVES_OPTION, []))
