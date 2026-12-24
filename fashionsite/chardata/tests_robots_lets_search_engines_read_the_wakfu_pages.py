# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""robots.txt lets search engines read every Wakfu page the sitemap names, and no page of a build."""

import re

from django.core.cache import cache
from django.test import TestCase

from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_urls import SITEMAP_PATHS

PREFIXES = ('/wakfu', '/fr/wakfu', '/es/wakfu', '/pt/wakfu', '/de/wakfu')


def _rules(robots):
    """[(length, allowed, pattern)] of the group every search engine follows."""
    found = []
    for line in robots.split('User-agent: *')[1].splitlines():
        rule = re.match(r'(Allow|Disallow): (\S+)$', line.strip())
        if rule:
            word, path = rule.groups()
            pattern = '.*'.join(re.escape(part) for part in path.rstrip('$').split('*'))
            found.append((len(path), word == 'Allow',
                          re.compile(pattern + ('$' if path.endswith('$') else ''))))
    return found


def _readable(rules, path):
    """The longest rule that matches decides, as search engines document it."""
    matching = [(length, allowed) for length, allowed, pattern in rules if pattern.match(path)]
    return max(matching)[1] if matching else True


class RobotsLetsSearchEnginesReadWakfuTests(TestCase):
    def setUp(self):
        cache.clear()

    def _robots(self, flag):
        with wakfu_flag(flag):
            return self.client.get('/robots.txt').content.decode('utf-8')

    def test_every_wakfu_hub_and_class_page_is_readable_while_wakfu_is_open(self):
        rules = _rules(self._robots(True))
        self.assertEqual([], [prefix + path for prefix in PREFIXES
                              for path in SITEMAP_PATHS + ('/spells/class/8-iop/',)
                              if not _readable(rules, prefix + path)])

    def test_the_spells_page_of_a_build_stays_closed(self):
        rules = _rules(self._robots(True))
        for path in ('/spells/12/', '/fr/spells/12/', '/wakfu/spells/12/', '/fr/wakfu/spells/12/',
                     '/touch/spells/12/', '/fr/touch/spells/12/'):
            self.assertFalse(_readable(rules, path), path)

    def test_robots_does_not_name_wakfu_while_it_is_closed(self):
        self.assertNotIn('wakfu', self._robots(False).lower())
