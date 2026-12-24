# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A line that gives a share of the wearer's level is found by the stat filter of the items."""
import os

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from fashionistapulp import wakfu_sublimations

CRIMSON_DOFUS = 33395


class TheStatFilterReadsAShareOfTheLevelTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()) or wakfu_sublimations.load() is None:
            self.skipTest('no Wakfu database or block built; run update_data_wakfu.py')
        self.idx = data.index('en')

    def found(self, least):
        return {one.id for one in data.filter_items(
            self.idx, {'stats': [('dmg_in_percent', least)]})}

    def test_the_crimson_dofus_gives_at_least_the_level_it_is_worn_at(self):
        level = self.idx.by_id[CRIMSON_DOFUS].level
        self.assertIn(CRIMSON_DOFUS, self.found(1))
        self.assertIn(CRIMSON_DOFUS, self.found(level))
        self.assertNotIn(CRIMSON_DOFUS, self.found(level + 1))

    def test_every_such_line_reaches_the_filter(self):
        for item, shares in wakfu_sublimations.load().ITEM_SHARES.items():
            for key, _percent in shares:
                self.assertGreater(self.idx.by_id[item].stats.get(key, 0), 0, item)
