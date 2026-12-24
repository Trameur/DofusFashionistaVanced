# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Who may create a Wakfu build, how many, and what the pages carry."""

from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from chardata import create_project_view
from chardata.models import Char, Supporter
from chardata.tests_wakfu_pages_carry_no_ad_code import AD_MARKERS, _every_slot_configured
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form

CREATE = '/wakfu/createproject/'


class TheWakfuCreationPagesKeepTheLimitsTests(TestCase):
    def setUp(self):
        cache.clear()

    def guest_build(self):
        self.assertEqual(302, self.client.post(CREATE, wakfu_form()).status_code)
        return Char.objects.get()

    def test_every_page_is_missing_while_the_flag_is_off(self):
        with wakfu_flag(True):
            char = self.guest_build()
        with wakfu_flag(False):
            for prefix in ('', '/fr', '/es', '/pt', '/de'):
                for path in ('/wakfu/setup/', '/wakfu/setup/items/',
                             '/wakfu/project/%d/' % char.pk):
                    with self.subTest(path=prefix + path):
                        self.assertEqual(404, self.client.get(prefix + path).status_code)
                for path in (CREATE, '/wakfu/saveproject/%d/' % char.pk):
                    with self.subTest(path=prefix + path):
                        self.assertEqual(
                            404, self.client.post(prefix + path, wakfu_form()).status_code)
        self.assertEqual(1, Char.objects.count())

    def test_no_page_carries_ad_code(self):
        with wakfu_flag(True), _every_slot_configured():
            pages = [self.client.get('/wakfu/setup/')]
            pages.append(self.client.post(CREATE, wakfu_form(element=None)))
            char = self.guest_build()
            pages.append(self.client.get('/wakfu/project/%d/' % char.pk))
            for page in pages:
                html = page.content.decode('utf-8')
                self.assertIn('id="wakfu-form"', html)
                for marker in AD_MARKERS:
                    self.assertNotIn(marker, html)

    def test_a_guest_holds_one_wakfu_build_beside_a_dofus_one(self):
        with wakfu_flag(True):
            self.client.post('/createproject/', {'project': 'd', 'class': 'Iop',
                                                 'level': '100', 'byhand': '1'})
            self.assertEqual(['dofus3'],
                             list(Char.objects.values_list('game_version', flat=True)))
            self.client.post(CREATE, wakfu_form())
            char = Char.objects.get(game_version='wakfu')
            self.assertIsNone(char.owner)
            html = self.client.get('/wakfu/setup/').content.decode('utf-8')
            self.assertNotIn('id="wakfu-form"', html)
            self.assertIn('/wakfu/project/%d/' % char.pk, html)
            self.assertContains(self.client.post(CREATE, wakfu_form()), 'id="guest-replace-kept"')
        self.assertEqual(2, Char.objects.count())

    def test_a_guest_past_the_creation_ceiling_is_told_so(self):
        with wakfu_flag(True), mock.patch.object(
                create_project_view, 'GUEST_CREATES_PER_ADDRESS', 1):
            self.guest_build()
            self.client.cookies.clear()
            response = self.client.post(CREATE, wakfu_form())
        self.assertEqual(429, response.status_code)
        self.assertIn('role="alert"', response.content.decode('utf-8'))
        self.assertEqual(1, Char.objects.count())

    def test_an_account_stops_at_the_builds_of_one_version(self):
        self.client.force_login(User.objects.create_user('full', 'full@example.com'))
        with wakfu_flag(True), mock.patch.object(
                create_project_view, 'MAXIMUM_NUMBER_OF_PROJECTS', 1):
            self.assertEqual(302, self.client.post(CREATE, wakfu_form()).status_code)
            html = self.client.get('/wakfu/setup/').content.decode('utf-8')
            self.assertNotIn('id="wakfu-form"', html)
            self.assertRedirects(self.client.post(CREATE, wakfu_form()), '/wakfu/setup/')
        self.assertEqual(1, Char.objects.count())

    def test_a_supporter_goes_past_the_common_limit_up_to_their_own(self):
        user = User.objects.create_user('patron', 'patron@example.com')
        Supporter.objects.create(user=user, since=timezone.localdate(), coffees=1)
        self.client.force_login(user)
        with wakfu_flag(True), mock.patch.multiple(
                create_project_view, MAXIMUM_NUMBER_OF_PROJECTS=1,
                SUPPORTER_NUMBER_OF_PROJECTS=2):
            for held in (1, 2):
                self.client.post(CREATE, wakfu_form())
                self.assertEqual(held, Char.objects.count())
            self.assertRedirects(self.client.post(CREATE, wakfu_form()), '/wakfu/setup/')
        self.assertEqual(2, Char.objects.count())

    def test_nobody_else_opens_or_saves_a_build(self):
        with wakfu_flag(True):
            char = self.guest_build()
            self.client.cookies.clear()
            self.assertEqual(403, self.client.get(
                '/wakfu/project/%d/' % char.pk).status_code)
            self.assertEqual(403, self.client.post(
                '/wakfu/saveproject/%d/' % char.pk, wakfu_form()).status_code)

    def test_a_dofus_build_has_no_wakfu_settings_page(self):
        with wakfu_flag(True):
            self.client.post('/createproject/', {'project': 'd', 'class': 'Iop',
                                                 'level': '100', 'byhand': '1'})
            char = Char.objects.get()
            self.assertEqual(404, self.client.get(
                '/wakfu/project/%d/' % char.pk).status_code)

    def test_a_typed_name_is_escaped(self):
        with wakfu_flag(True):
            response = self.client.post(CREATE, wakfu_form(
                element=None, project='"><script>x</script>'))
        self.assertNotIn('<script>x</script>', response.content.decode('utf-8'))
