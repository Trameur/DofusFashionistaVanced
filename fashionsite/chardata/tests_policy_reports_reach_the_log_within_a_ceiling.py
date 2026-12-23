# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A policy report is written in the log, under one ceiling for all of them and without the name of an account."""

import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata.csp_report_view import MAX_LINES_PER_MINUTE

JOURNAL = 'chardata.csp_report_view'


class TheReportsAreWritten(SimpleTestCase):

    def test_the_site_prints_them_and_mails_none(self):
        logger = settings.LOGGING['loggers'][JOURNAL]
        self.assertEqual(['console'], logger['handlers'])
        self.assertFalse(logger['propagate'])
        self.assertLessEqual(logging.getLevelName(logger['level']), logging.WARNING)


class TheReportsStayWithinACeiling(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _send(self, origin, page='https://site.test/faq/'):
        response = self.client.post('/csp-report/', json.dumps({'csp-report': {
            'effective-directive': 'script-src', 'blocked-uri': origin, 'document-uri': page}}),
            content_type='application/csp-report')
        self.assertEqual(204, response.status_code)

    def test_many_different_origins_share_one_ceiling_and_leave_the_cache_alone(self):
        cache.set('a page somebody needs', 1, 600)
        with self.assertLogs(JOURNAL, level='WARNING') as seen:
            for number in range(MAX_LINES_PER_MINUTE + 30):
                self._send('https://a%d.test' % number)
        self.assertEqual(MAX_LINES_PER_MINUTE, len(seen.output))
        self.assertIsNone(cache.get('csp:script-src:https://a%d.test' % (MAX_LINES_PER_MINUTE + 5)))
        self.assertEqual(1, cache.get('a page somebody needs'))

    def test_the_link_of_an_account_is_not_written(self):
        with self.assertLogs(JOURNAL, level='WARNING') as seen:
            for prefix in ('', '/fr', '/retro', '/fr/retro'):
                self._send('https://b.test', 'https://site.test%s/do_recover_password/holder/Tok3n/' % prefix)
        text = '\n'.join(seen.output)
        self.assertNotIn('holder', text)
        self.assertNotIn('Tok3n', text)
        self.assertIn('/do_recover_password/<id>/', text)
