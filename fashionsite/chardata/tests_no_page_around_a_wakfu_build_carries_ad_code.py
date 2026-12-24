# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The pages around a Wakfu build carry no advertisement code."""

import json

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, WorkshopItem
from chardata.solution import set_minimal_solution
from chardata.tests_wakfu_pages_carry_no_ad_code import AD_MARKERS, _every_slot_configured
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution, pieces


class NoPageAroundAWakfuBuildCarriesAdCode(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.other = make_char(self.owner, preset='tank')
        set_minimal_solution(self.other, make_solution(self.other, preset='tank'))
        Char.objects.filter(game_version='wakfu').update(link_shared=True)
        WorkshopItem.objects.create(user=self.owner, item_id=pieces()['HEAD'], quantity=1,
                                    game_version='wakfu')
        self.shared = '/wakfu/s/shared/%s/' % encode_char_id(self.char.pk)

    def pages(self):
        return ('/wakfu/sharedbuilds/', '/wakfu/sharedbuilds/iop/', '/wakfu/loadprojects/',
                self.path('solution'), self.shared, '/fr' + self.shared,
                '/wakfu/compare_sets/%d/%d' % (self.char.pk, self.other.pk),
                '/wakfu/choose_compare_sets/', '/wakfu/workshop/', '/wakfu/inventory/',
                '/wakfu/import/text/', '/wakfu/feed/', '/wakfu/loadprojectserror/other_game/')

    def assert_no_ad(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        html = response.content.decode()
        for marker in AD_MARKERS:
            self.assertNotIn(marker, html, path)

    def test_the_owner_sees_none(self):
        with _every_slot_configured():
            for path in self.pages():
                with self.subTest(path=path):
                    self.assert_no_ad(path)

    def test_a_guest_sees_none(self):
        self.client.logout()
        with _every_slot_configured():
            for path in ('/wakfu/sharedbuilds/', self.shared, '/wakfu/choose_compare_sets/',
                         '/wakfu/import/text/',
                         '/wakfu/compare_sets/s%s/s%s' % (encode_char_id(self.char.pk),
                                                         encode_char_id(self.other.pk))):
                with self.subTest(path=path):
                    self.assert_no_ad(path)

    def test_the_preview_of_a_file_carries_none(self):
        payload = self.client.get('/wakfu/export/fashionista/%d/' % self.char.pk).json()
        with _every_slot_configured():
            response = self.client.post('/wakfu/import/text/', {'text': json.dumps(payload)})
        self.assertContains(response, 'Bring this build in')
        for marker in AD_MARKERS:
            self.assertNotContains(response, marker)

    def test_no_dofus_address_shows_a_wakfu_build(self):
        for path in ('/solution/%d/' % self.char.pk,
                     '/s/shared/%s/' % encode_char_id(self.char.pk),
                     '/retro/s/shared/%s/' % encode_char_id(self.char.pk)):
            with self.subTest(path=path):
                self.assertContains(self.client.get(path), 'Error', status_code=404)
                self.assertNotContains(self.client.get(path), 'Braise', status_code=404)

    def test_the_dofus_gallery_keeps_its_ad_code(self):
        with _every_slot_configured():
            self.assertContains(self.client.get('/sharedbuilds/'), AD_MARKERS[0])
