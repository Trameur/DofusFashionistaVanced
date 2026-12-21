# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The list switch in the settings shows for an active supporter and only edits that row."""
import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from chardata.models import Supporter, UserAlias


class TheSupportersListSwitchTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('Hazelleaf', 'hazel@example.test', 'pw-42-solid')
        UserAlias.objects.create(user=self.user, alias='Hazelleaf')
        self.client.force_login(self.user)

    def _settings(self):
        return self.client.get('/settings/').content.decode('utf-8')

    def _save(self, **data):
        self.client.post('/settings/save/', dict({'from_page': '1'}, **data))

    def test_the_switch_shows_only_for_an_active_supporter_and_starts_off(self):
        self.assertNotIn('name="supporter_list"', self._settings())
        Supporter.objects.create(user=self.user, since=datetime.date(2026, 12, 1))
        html = self._settings()
        self.assertIn('data-site-checked="false" name="supporter_list" type="checkbox" value="1"/>', html)

    def test_the_switch_turns_the_name_on_and_off_without_touching_the_badge(self):
        Supporter.objects.create(user=self.user, since=datetime.date(2026, 12, 1), coffees=4)
        self._save(supporter_list='1')
        row = Supporter.objects.get(user=self.user)
        self.assertEqual((True, True, 4), (row.show_on_list, row.show_badge, row.coffees))
        self._save(supporter_list='0', supporter_badge='0')
        row.refresh_from_db()
        self.assertEqual((False, False), (row.show_on_list, row.show_badge))

    def test_the_switch_cannot_create_or_extend_a_row(self):
        self._save(supporter_list='1', supporter_badge='1', coffees='50')
        self.assertFalse(Supporter.objects.exists())
        ended = timezone.localdate() - datetime.timedelta(days=1)
        Supporter.objects.create(user=self.user, since=datetime.date(2026, 1, 1), until=ended,
                                 coffees=2)
        self._save(supporter_list='1', coffees='50', until='')
        row = Supporter.objects.get(user=self.user)
        self.assertEqual((ended, 2, False), (row.until, row.coffees, row.show_on_list))

    def test_a_posted_count_never_changes_the_coffees(self):
        Supporter.objects.create(user=self.user, since=datetime.date(2026, 12, 1), coffees=3)
        self._save(supporter_list='1', coffees='99')
        self.assertEqual(3, Supporter.objects.get(user=self.user).coffees)
