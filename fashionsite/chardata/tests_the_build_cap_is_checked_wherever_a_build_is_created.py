# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account at its cap is refused on every page that creates a build, not only on the setup page."""
import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from chardata import create_project_view
from chardata.create_project_view import (MAXIMUM_NUMBER_OF_PROJECTS,
                                          SUPPORTER_NUMBER_OF_PROJECTS, project_cap_reached)
from chardata.models import Char, Supporter
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build

REFUSED = '/loadprojectserror/too_many/'
CREATIONS = {
    'setup page': ('/createproject/', {'project': 'More', 'charname': 'More', 'level': '150',
                                       'class': 'Iop', 'byhand': 'byhand'}),
    'quick start': ('/quickstart/', {'char_class': 'Iop', 'char_level': '200', 'element': 'str'}),
    'smart build': ('/smartbuild/', {'q': 'Iop 200 earth PvM', 'confirm': '1'}),
    'text import': ('/import/text/', {'text': 'Gobball Hat', 'confirm': '1',
                                      'char_class': 'Iop', 'level': '50'}),
}


class _Capped(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('capfern', 'capfern@example.test', 'pw')
        self.client.force_login(self.user)
        for name, value in (('MAXIMUM_NUMBER_OF_PROJECTS', 2), ('SUPPORTER_NUMBER_OF_PROJECTS', 3)):
            limit = mock.patch.object(create_project_view, name, value)
            limit.start()
            self.addCleanup(limit.stop)

    def _held(self):
        return Char.objects.filter(owner=self.user).count()


class EveryCreationChecksTheCapTests(_Capped):

    def test_each_page_creates_below_the_cap_and_refuses_at_it(self):
        for page, (path, fields) in CREATIONS.items():
            with self.subTest(page=page):
                Char.objects.filter(owner=self.user).delete()
                _build(self.user, 'One')
                answer = self.client.post(path, fields, HTTP_ACCEPT_LANGUAGE='en')
                self.assertEqual(302, answer.status_code)
                self.assertNotIn('loadprojectserror', answer['Location'])
                self.assertEqual(2, self._held())
                answer = self.client.post(path, fields, HTTP_ACCEPT_LANGUAGE='en')
                self.assertEqual(REFUSED, answer['Location'])
                self.assertEqual(2, self._held())

    def test_a_build_made_signed_out_is_claimed_even_at_the_cap(self):
        self.client.logout()
        path, fields = CREATIONS['setup page']
        self.client.post(path, fields)
        _build(self.user, 'One')
        _build(self.user, 'Two')
        made = Char.objects.get(owner=None)
        with mock.patch.object(create_project_view, 'get_anon_char_ids',
                               return_value={'dofus3': made.pk}):
            self.client.force_login(self.user)
            self.client.post('/saveprojecttouser/')
        made.refresh_from_db()
        self.assertEqual(self.user, made.owner)


class ASupporterHoldsMoreBuildsTests(_Capped):

    def _reached_with(self, held, **flag):
        Char.objects.filter(owner=self.user).delete()
        Supporter.objects.filter(user=self.user).delete()
        for index in range(held):
            _build(self.user, 'Build %d' % index)
        if flag:
            Supporter.objects.create(user=self.user, since=timezone.localdate(), **flag)
        return project_cap_reached(self.user, 'dofus3')

    def test_a_supporter_goes_past_the_common_cap_up_to_their_own(self):
        self.assertTrue(self._reached_with(2))
        self.assertFalse(self._reached_with(2, coffees=1))
        self.assertTrue(self._reached_with(3, coffees=1))

    def test_a_hidden_badge_keeps_the_room_and_an_ended_flag_does_not(self):
        self.assertFalse(self._reached_with(2, coffees=1, show_badge=False))
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        self.assertTrue(self._reached_with(2, coffees=1, until=yesterday))

    @override_settings(SUPPORT_LINKS=[{'label': 'Ko-fi', 'url': 'https://example.test/'}])
    def test_the_support_page_gives_both_caps(self):
        html = self.client.get('/support/', HTTP_ACCEPT_LANGUAGE='en').content.decode()
        self.assertIn('up to 3 builds per game version, instead of 2.', html)


class TheCapsTests(TestCase):

    def test_a_hundred_builds_and_five_hundred_for_a_supporter(self):
        self.assertEqual((100, 500), (MAXIMUM_NUMBER_OF_PROJECTS, SUPPORTER_NUMBER_OF_PROJECTS))
