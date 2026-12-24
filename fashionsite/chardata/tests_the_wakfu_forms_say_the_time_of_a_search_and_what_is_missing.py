# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""The time a standard Wakfu search may take, on the creation page and beside the search button."""

from chardata.fashion_action import GUARD_BUDGET_SECONDS, solve_budget_seconds
from chardata.wakfu_solution_for_tests import ResultPageCase


class TheTimeAnnouncedTests(ResultPageCase):
    def test_the_creation_page_and_the_waiting_screen_announce_one_figure(self):
        level = next(one for one in self.client.get(self.path('project')).context['effort']['levels']
                     if one['key'] == 'standard')
        self.assertIn(str(GUARD_BUDGET_SECONDS), level['text'])
        self.assertEqual(GUARD_BUDGET_SECONDS, solve_budget_seconds(self.char))
        self.assertIn('loadingAndRunUnchecked(%d)' % GUARD_BUDGET_SECONDS, self.text())


class AnEmptyImportTests(ResultPageCase):
    def test_an_empty_import_box_says_what_to_put_in_it(self):
        sentence = 'Paste a build or choose its file first.'
        self.assertNotContains(self.client.get('/wakfu/import/text/'), sentence)
        self.assertContains(self.client.post('/wakfu/import/text/', {'text': '  '}), sentence,
                            status_code=400)
