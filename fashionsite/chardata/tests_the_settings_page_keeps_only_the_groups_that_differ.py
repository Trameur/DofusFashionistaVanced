# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Settings page draws the /setup/ option groups at the highest level and keeps, per version, only the groups set apart from the site's defaults."""
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import UserAlias
from chardata.options import get_available_options
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_setup_more_options_post_todays_build_until_the_player_changes_them import (
    drawn_values, group_fields, section_table)
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
from fashionistapulp.structure import set_current_game_version


class _Settings(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.user = a_password_account()
        self.client.force_login(self.user)

    def page(self, version='dofus3'):
        response = self.client.get(_version_path(version, '/settings/'))
        self.assertEqual(200, response.status_code)
        html = response.content.decode('utf-8')
        return html, _Page(html)

    def drawn(self, version='dofus3'):
        html, page = self.page(version)
        return drawn_values(page), section_table(html)

    def save(self, version, values, publish=True):
        data = {'from_page': '1', 'new_builds': '1', 'publish_new_builds': ['0'] + (['1'] if publish else [])}
        for name, value in values.items():
            if value is not None:
                data[name] = value
        response = self.client.post(_version_path(version, '/settings/save/'), data)
        self.assertEqual(302, response.status_code)
        self.assertTrue(response['Location'].endswith('/settings/?saved=1'), response['Location'])
        return user_preferences.new_build_defaults(self.user, version)


class TheUntouchedPageKeepsTheSiteDefaultsTests(_Settings):

    def test_saving_the_page_as_drawn_stores_no_group_on_any_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                values, _table = self.drawn(version)
                self.assertIsNone(self.save(version, values))

    def test_the_page_draws_every_field_of_its_groups_and_no_item_source(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                values, table = self.drawn(version)
                self.assertEqual([], [name for name in group_fields(table) if name not in values])
                self.assertNotIn('inventory', [group for group, _names in table['groups']])
                self.assertNotIn('inventory_mode', values)


class OnlyTheChangedGroupsAreKeptTests(_Settings):

    def test_a_changed_scroll_choice_keeps_that_group_alone(self):
        values, _table = self.drawn()
        values['scrolling'] = 'clean'
        self.assertEqual({'groups': ['scrolls'], 'fields': {'scrolling': 'clean'}},
                         self.save('dofus3', values))

    def test_one_unchecked_dofus_keeps_that_field_alone(self):
        values, table = self.drawn()
        dofus_names = dict(table['groups'])['dofus']
        first = next(name for name in dofus_names if values[name] is not None)
        values[first] = None
        self.assertEqual({'groups': ['dofus'], 'fields': {first: None}}, self.save('dofus3', values))

    def test_a_range_exo_alone_keeps_the_range_field_alone(self):
        values, _table = self.drawn()
        self.assertEqual({'groups': ['exos'], 'fields': {'range_exo': 'yes'}},
                         self.save('dofus3', dict(values, range_exo='yes')))

    def test_the_stored_values_are_drawn_back_on_the_page(self):
        values, _table = self.drawn()
        values['scrolling'] = 'clean'
        values['choose_stats'] = None
        self.save('dofus3', values)
        drawn, _table = self.drawn()
        self.assertEqual('clean', drawn['scrolling'])
        self.assertIsNone(drawn['choose_stats'])

    def test_going_back_to_the_site_values_drops_the_version_entry(self):
        values, _table = self.drawn()
        changed = dict(values, scrolling='clean')
        self.save('dofus3', changed)
        self.assertIsNone(self.save('dofus3', values))

    def test_each_version_keeps_its_own_entry(self):
        values, _table = self.drawn('dofus3')
        self.save('dofus3', dict(values, scrolling='clean'))
        retro, _table = self.drawn('retro')
        self.assertEqual('fully', retro['scrolling'])
        self.save('retro', retro)
        self.assertEqual({'scrolling': 'clean'},
                         user_preferences.new_build_defaults(self.user, 'dofus3')['fields'])


class PostedValuesAreClampedTests(_Settings):

    def test_counts_past_the_slots_are_stored_at_the_slots(self):
        values, _table = self.drawn('retro')
        set_current_game_version('retro')
        slots = get_available_options()['exo_slots']
        entry = self.save('retro', dict(values, ap_exo='99', mp_exo='-4'))
        self.assertEqual(['exos'], entry['groups'])
        self.assertEqual((str(slots), '0'), (entry['fields']['ap_exo'], entry['fields']['mp_exo']))

    def test_an_unknown_scroll_choice_is_the_site_default(self):
        values, _table = self.drawn()
        self.assertIsNone(self.save('dofus3', dict(values, scrolling='halfway')))

    def test_a_stored_field_the_version_no_longer_offers_is_not_drawn(self):
        UserAlias.objects.filter(user=self.user).update(preferences={
            user_preferences.NEW_BUILDS: {'dofus3': {
                'groups': ['scrolls', 'teleport'],
                'fields': {'scrolling': 'clean', 'vanished_dofus': 'on'}}}})
        html, page = self.page()
        self.assertNotIn('vanished_dofus', html)
        self.assertEqual('clean', drawn_values(page)['scrolling'])


class ThePublishingDefaultTests(_Settings):

    def test_the_box_is_checked_by_default_and_saved_unchecked(self):
        html, page = self.page()
        boxes = [attrs for attrs, _ in page.find('input', type='checkbox')
                 if attrs.get('name') == 'publish_new_builds']
        self.assertEqual(1, len(boxes))
        self.assertIn('checked', boxes[0])
        values, _table = self.drawn()
        self.save('dofus3', values, publish=False)
        self.assertFalse(user_preferences.get(self.user, user_preferences.PUBLISH_NEW_BUILDS))
        html, page = self.page()
        boxes = [attrs for attrs, _ in page.find('input', type='checkbox')
                 if attrs.get('name') == 'publish_new_builds']
        self.assertNotIn('checked', boxes[0])
