# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build counts toward the 100 / 500 limit at every door, and is public once dressed."""

import json
import re
from unittest import mock

from django.utils import timezone

from chardata import create_project_view, user_preferences, wakfu_search
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, Supporter
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution

COMMON, SUPPORTER = 3, 4


class TheLimitHoldsAtEveryDoorTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        wakfu_search.keep(self.char, self.stored)
        Char.objects.filter(pk=self.char.pk).update(link_shared=True)
        self.file = json.dumps(self.client.get(
            '/wakfu/export/fashionista/%d/' % self.char.pk).json())
        for name, value in (('MAXIMUM_NUMBER_OF_PROJECTS', COMMON),
                            ('SUPPORTER_NUMBER_OF_PROJECTS', SUPPORTER)):
            limit = mock.patch.object(create_project_view, name, value)
            limit.start()
            self.addCleanup(limit.stop)

    def doors(self):
        code = encode_char_id(self.char.pk)
        return {
            'creation page': ('/wakfu/createproject/', wakfu_form()),
            'import page': ('/wakfu/import/text/', {'text': self.file, 'confirm': '1'}),
            'duplicate from the list': ('/wakfu/duplicateproject/',
                                        {'project_id': str(self.char.pk)}),
            'duplicate from the page': ('/wakfu/duplicatemyproject/%d/' % self.char.pk, {}),
            'copy of a shared build': ('/wakfu/duplicatesomeonesproject/%s/' % code, {}),
        }

    def held(self):
        return Char.objects.filter(owner=self.owner, game_version='wakfu', deleted=False).count()

    def fill(self, wanted):
        Char.objects.filter(owner=self.owner).exclude(pk=self.char.pk).delete()
        for _index in range(wanted - 1):
            make_char(self.owner)

    def assert_every_door_stops_at(self, limit):
        for door, (path, fields) in self.doors().items():
            with self.subTest(door=door):
                self.fill(limit - 1)
                self.client.post(path, fields)
                self.assertEqual(limit, self.held())
                self.client.post(path, fields)
                self.assertEqual(limit, self.held())

    def test_an_account_stops_at_the_common_limit(self):
        self.assert_every_door_stops_at(COMMON)

    def test_a_supporter_stops_at_their_own_limit(self):
        Supporter.objects.create(user=self.owner, since=timezone.localdate(), coffees=1)
        self.assert_every_door_stops_at(SUPPORTER)

    def test_a_build_another_site_sends_offers_no_creation_at_the_limit(self):
        for held, offered in ((COMMON - 1, True), (COMMON, False)):
            with self.subTest(held=held):
                self.fill(held)
                page = self.client.post('/wakfu/import/build/', {'data': self.file, 'hop': '1'})
                self.assertEqual(200, page.status_code)
                self.assertEqual(offered, page.context['can_create'])
                self.assertEqual(held, self.held())

    def test_builds_of_dofus_leave_the_room_of_wakfu(self):
        self.fill(1)
        for index in range(COMMON):
            char = make_char(self.owner)
            Char.objects.filter(pk=char.pk).update(game_version='dofus3', name='D%d' % index)
        self.client.post('/wakfu/createproject/', wakfu_form())
        self.assertEqual(2, self.held())


class PublicByDefaultTests(ResultPageCase):
    def created(self, **fields):
        before = set(Char.objects.values_list('pk', flat=True))
        self.assertEqual(302, self.client.post(
            '/wakfu/createproject/', wakfu_form(**fields)).status_code)
        return Char.objects.exclude(pk__in=before).get()

    def box(self, path):
        """The publish box of a page: ticked, unticked, or None without one."""
        found = re.search(r'<input[^>]*name="publish"[^>]*>', self.text(path))
        return 'checked' in found.group() if found else None

    def dressed(self, char):
        wakfu_search.keep(char, make_solution(char))
        char.refresh_from_db()
        return char

    def test_a_new_build_joins_the_gallery_with_its_first_set(self):
        char = self.created()
        self.assertEqual((False, True), (char.link_shared, char.auto_publish))
        self.assertTrue(self.dressed(char).link_shared)
        self.assertIn(encode_char_id(char.pk), self.text('/wakfu/sharedbuilds/'))

    def test_an_unticked_box_keeps_the_build_private(self):
        self.assertIs(True, self.box('/wakfu/setup/'))
        self.assertFalse(self.dressed(self.created(publish_choice='1')).link_shared)
        self.assertTrue(self.dressed(self.created(publish_choice='1', publish='on')).link_shared)

    def test_the_setting_of_the_account_is_followed(self):
        user_preferences.set_flag(self.owner, user_preferences.PUBLISH_NEW_BUILDS, False)
        self.assertIs(False, self.box('/wakfu/setup/'))
        self.assertFalse(self.dressed(self.created()).link_shared)

    def test_a_visitor_without_an_account_publishes_nothing(self):
        self.client.logout()
        self.assertIsNone(self.box('/wakfu/setup/'))
        self.assertFalse(self.dressed(self.created(publish_choice='1', publish='on')).link_shared)

    def test_the_settings_page_of_a_build_offers_no_publish_box(self):
        self.assertIsNone(self.box(self.path('project')))

    def test_a_build_made_private_stays_private_through_the_next_searches(self):
        char = self.dressed(self.created())
        self.client.post('/wakfu/hidesharinglink/%d/' % char.pk)
        char.refresh_from_db()
        self.assertFalse(self.dressed(char).link_shared)
