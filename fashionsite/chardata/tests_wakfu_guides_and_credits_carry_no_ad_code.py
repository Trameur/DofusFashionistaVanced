# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu guides and the credits page carry no ad code."""
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_guides_content
from chardata.tests_wakfu_pages_carry_no_ad_code import AD_MARKERS, _every_slot_configured
from chardata.wakfu_flag_for_tests import wakfu_flag

PATHS = ['/%swakfu/%s/' % (prefix, page) for prefix in ('', 'fr/', 'es/', 'pt/', 'de/')
         for page in ('guides', 'credits')] + [
    '/wakfu/guides/%s/' % slug for key in wakfu_guides_content.ORDER
    for slug in wakfu_guides_content.alternate_slugs(key).values()]


class WakfuGuidesAndCreditsCarryNoAdCodeTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_no_guide_nor_the_credits_page_carries_ad_code(self):
        with _every_slot_configured(), wakfu_flag(True):
            for path in PATHS:
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(200, response.status_code)
                    page = response.content.decode('utf-8')
                    for marker in AD_MARKERS:
                        self.assertNotIn(marker, page)

    def test_a_dofus_guide_list_carries_ad_code_under_the_same_configuration(self):
        with _every_slot_configured(), wakfu_flag(True):
            self.assertIn(AD_MARKERS[0], self.client.get('/guides/').content.decode('utf-8'))
