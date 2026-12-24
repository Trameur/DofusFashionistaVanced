# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Each named Dofus route is served on Wakfu, shared, planned for later, or has a reason not to."""
from django.test import SimpleTestCase

from chardata import game_urls, wakfu_urls


def _names(patterns):
    return {pattern.name for pattern in patterns if getattr(pattern, 'name', None)}


class EveryDofusPageHasAWakfuPageOrAReasonTests(SimpleTestCase):
    def setUp(self):
        self.dofus = _names(game_urls.urlpatterns)
        self.tables = {
            'served': _names(wakfu_urls.urlpatterns) - set(wakfu_urls.WAKFU_ONLY),
            'site': set(wakfu_urls.WAKFU_SITE_ROUTES),
            'planned': set(wakfu_urls.WAKFU_PLANNED),
            'not applicable': set(wakfu_urls.WAKFU_NOT_APPLICABLE),
        }

    def test_every_dofus_route_name_is_in_exactly_one_table(self):
        for name in sorted(self.dofus):
            homes = [table for table, names in self.tables.items() if name in names]
            self.assertEqual(1, len(homes), '%s is in %s' % (name, homes or 'no table'))

    def test_no_table_lists_a_name_the_dofus_routes_lack(self):
        for table, names in self.tables.items():
            self.assertEqual([], sorted(names - self.dofus), table)

    def test_a_wakfu_only_route_is_served_and_absent_from_dofus(self):
        only = set(wakfu_urls.WAKFU_ONLY)
        self.assertEqual(only, only & _names(wakfu_urls.urlpatterns))
        self.assertEqual(set(), only & self.dofus)

    def test_every_reason_is_written(self):
        for table in (wakfu_urls.WAKFU_SITE_ROUTES, wakfu_urls.WAKFU_NOT_APPLICABLE,
                      wakfu_urls.WAKFU_ONLY):
            for name, reason in table.items():
                self.assertTrue(reason.strip(), name)

    def test_a_wakfu_only_page_is_served_and_no_dofus_route_has_its_name(self):
        own = set(wakfu_urls.WAKFU_ONLY)
        self.assertEqual(set(), own - _names(wakfu_urls.urlpatterns))
        self.assertEqual(set(), own & self.dofus)

    def test_the_counts_are_printed(self):
        print('dofus route names %d: served %d, site %d, planned %d, not applicable %d' % (
            len(self.dofus), *(len(names) for names in self.tables.values())))
        self.assertEqual(len(self.dofus), sum(len(names) for names in self.tables.values()))
