# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""A Wakfu build whose lowest item level is above the level of its character."""

import dataclasses

from chardata import wakfu_build_options, wakfu_search
from chardata.wakfu_solution_for_tests import LEVEL, ResultPageCase

CAUSE = 'The lowest item level you asked for is'


class TheLowestItemLevelTests(ResultPageCase):
    def asking(self, least):
        wakfu_build_options.store(self.char, dataclasses.replace(
            self.choices(), min_item_level=least, minimums={'ap': 16}))
        with self.solving(wakfu_search.NoSet(wakfu_search.INFEASIBLE)):
            response = self.client.post(self.path('searchagain'), follow=True)
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')

    def test_the_page_without_a_set_names_it_as_the_cause(self):
        page = self.asking(LEVEL + 1)
        self.assertIn('%s %d, above your level %d' % (CAUSE, LEVEL + 1, LEVEL), page)

    def test_a_level_the_character_reaches_is_listed_and_not_blamed(self):
        page = self.asking(LEVEL - 10)
        self.assertNotIn(CAUSE, page)
        self.assertIn('Lowest item level: %d' % (LEVEL - 10), page)
