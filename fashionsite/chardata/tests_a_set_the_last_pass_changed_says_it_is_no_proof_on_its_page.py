# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build page of a set changed by the last pass of single items says so, once, and claims neither a proof nor a search cut short."""
import pickle

from django.test import TestCase

from chardata.last_swaps import _kept
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome


class ASetTheLastPassChangedTests(_FlowMixin, TestCase):
    version = 'dofus3'
    prefix = ''

    def page(self, char, swapped, language='en'):
        minimal = self.minimal(char)
        if swapped:
            _kept(self.minimal(char), minimal, 'asked')
            char.minimal_solution = pickle.dumps(minimal)
            char.save(update_fields=['minimal_solution'])
        page = self.client.get('/%s/solution/%d/' % (language, char.pk) if language != 'en'
                               else '/solution/%d/' % char.pk, follow=True)
        self.assertEqual(200, page.status_code)
        return page.content.decode()

    def test_the_page_gives_the_reason_in_place_of_the_proof(self):
        for proven in (True, False):
            with self.subTest(proven=proven):
                char = self.build()
                self.solve(char, _outcome(self.hat, 1000.0, proven=proven))
                before = self.page(char, False)
                self.assertNotIn('solver-swapped', before)
                self.assertEqual(proven, 'The search finished' in before)
                after = self.page(char, True)
                self.assertEqual(1, after.count('solver-swapped'))
                self.assertIn('so it is not a proof', after)
                self.assertNotIn('The search finished', after)
                self.assertNotIn('ran out of time', after)
