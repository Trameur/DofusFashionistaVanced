# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Quick start and smithmagic opened on one item are not crawled, the bare pages are."""
import re

from django.test import TestCase

PREFIXES = ('', '/touch', '/fr', '/fr/retro')


def _allowed(rules, path):
    """Longest matching rule wins, an allow wins a tie (RFC 9309)."""
    best = (0, True)
    for kind, rule in rules:
        pattern = re.escape(rule).replace(r'\*', '.*')
        if pattern.endswith(r'\$'):
            pattern = pattern[:-2] + '$'
        if re.match(pattern, path):
            best = max(best, (len(rule), kind == 'allow'))
    return best[1]


class AToolOpenedOnOneItemIsNotCrawledTests(TestCase):

    def setUp(self):
        body = self.client.get('/robots.txt').content.decode('utf-8')
        group = body.split('User-agent: *', 1)[1].split('User-agent:')[0]
        self.rules = [
            (kind.lower(), rule.strip()) for kind, rule in
            re.findall(r'(?m)^(Allow|Disallow):[ ]*(\S+)', group)]
        self.assertGreater(len(self.rules), 20)

    def test_the_address_of_one_item_is_blocked(self):
        for prefix in PREFIXES:
            for query in ('quickstart/?item=44', 'quickstart/?set=1',
                          'forgemagie/?item=44'):
                path = '%s/%s' % (prefix, query)
                self.assertFalse(_allowed(self.rules, path), path)

    def test_the_bare_page_and_the_paged_lists_stay_open(self):
        for prefix in PREFIXES:
            for page in ('quickstart/', 'forgemagie/', 'sharedbuilds/?page=2',
                         'encyclopedia/?page=2'):
                path = '%s/%s' % (prefix, page)
                self.assertTrue(_allowed(self.rules, path), path)
