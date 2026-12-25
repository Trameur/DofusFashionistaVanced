# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every change sent from the build page and the build list has an answer for a failed request."""

import re

from django.template.loader import get_template
from django.test import SimpleTestCase

READS_ONLY = ('/getitemdetails/',)
SLOT_HELPER = '{url: apiBase + url'


def _posts(name):
    source = get_template(name).template.source
    for start in (match.end() for match in re.finditer(r'(?:\$\.post|(?<!function )postSlotChange)\(', source)):
        depth, end = 1, start
        while depth:
            depth += {'(': 1, ')': -1}.get(source[end], 0)
            end += 1
        chain = end
        while re.match(r'\s*\.\w+\(', source[chain:]):
            chain = source.index('(', chain) + 1
            depth = 1
            while depth:
                depth += {'(': 1, ')': -1}.get(source[chain], 0)
                chain += 1
        yield source[start:end], source[end:chain]


class FailedPostTests(SimpleTestCase):

    def _check(self, name, least):
        changes = [(call, chain) for call, chain in _posts(name)
                   if not call.startswith(SLOT_HELPER)
                   and not any(route in call for route in READS_ONLY)]
        self.assertGreaterEqual(len(changes), least)
        for call, chain in changes:
            with self.subTest(call=call[:80]):
                self.assertIn('.fail(', chain)

    def test_every_change_of_the_build_page_handles_a_failed_request(self):
        self._check('chardata/solution.html', 15)

    def test_every_change_of_the_build_list_handles_a_failed_request(self):
        self._check('chardata/load_projects.html', 3)
