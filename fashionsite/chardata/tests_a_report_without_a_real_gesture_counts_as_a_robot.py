# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A report counts as a reader only after a trusted gesture on a page with no sign of automation; every other report a browser sends is kept apart as a robot."""
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase

from chardata.models import ActiveVisitor, PageHit, UsageHit, VisitSource
from chardata.tests_a_page_counts_once_a_browser_reports_it import (A_BROWSER, report,
                                                                     the_token_in)

A_LOOK = {'d': 'atelier', 'th': 'dark', 'tm': 'chosen', 'dv': 'phone', 'r': 'www.google.com'}


class TheReportSaysWhoReadThePageTests(TestCase):

    def reported(self, fields, agent=A_BROWSER):
        token = the_token_in(self.client.get('/about/', HTTP_USER_AGENT=A_BROWSER))
        report(self.client, token, dict(A_LOOK, **fields), HTTP_USER_AGENT=agent)
        return (set(PageHit.objects.values_list('human', flat=True)),
                set(UsageHit.objects.values_list('human', flat=True)),
                set(VisitSource.objects.values_list('human', flat=True)),
                set(ActiveVisitor.objects.values_list('human', flat=True)))

    def test_a_trusted_gesture_without_automation_is_a_reader(self):
        self.assertEqual(({True},) * 4, self.reported({'g': '1', 'a': '0'}))

    def test_the_timer_alone_is_a_robot(self):
        self.assertEqual(({False},) * 4, self.reported({'g': '0', 'a': '0'}))

    def test_a_gesture_on_an_automated_page_is_a_robot(self):
        self.assertEqual(({False},) * 4, self.reported({'g': '1', 'a': '1'}))

    def test_a_report_from_an_older_script_is_a_robot(self):
        self.assertEqual(({False},) * 4, self.reported({}))

    def test_a_value_other_than_one_is_no_gesture(self):
        self.assertEqual(({False},) * 4, self.reported({'g': 'true'}))

    def test_a_crawler_agent_is_still_dropped_whatever_it_claims(self):
        self.assertEqual((set(),) * 4,
                         self.reported({'g': '1', 'a': '0'}, agent='Mozilla/5.0 HeadlessChrome/158'))

    def test_readers_and_robots_of_the_same_page_and_day_keep_two_rows(self):
        token = the_token_in(self.client.get('/about/', HTTP_USER_AGENT=A_BROWSER))
        for fields in ({'g': '1'}, {'g': '1'}, {'g': '0'}):
            report(self.client, token, fields)
        self.assertEqual({True: 2, False: 1},
                         dict(PageHit.objects.values_list('human', 'count')))


class TheScriptSendsTheGestureAndTheAutomationHintsTests(SimpleTestCase):

    def test_both_fields_are_sent(self):
        with open(finders.find('chardata/seen.js'), encoding='utf-8') as f:
            script = f.read()
        self.assertIn("fields.set('g', event && event.isTrusted ? '1' : '0')", script)
        self.assertIn("fields.set('a', automated())", script)
        self.assertIn('WEBGL_debug_renderer_info', script)
