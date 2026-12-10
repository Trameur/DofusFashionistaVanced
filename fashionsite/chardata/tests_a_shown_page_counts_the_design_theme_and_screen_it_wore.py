# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A shown page also counts the design, the theme, the theme setting and the screen class it was shown in, and nothing else."""
import os
import re

from django.contrib.staticfiles import finders
from django.test import TestCase

from chardata.models import PageHit, UsageHit
from chardata.page_seen_view import USAGE_FIELDS
from chardata.tests_a_page_counts_once_a_browser_reports_it import (
    A_BROWSER, read_and_report, report, the_token_in)

A_LOOK = {'d': 'atelier', 'th': 'dark', 'tm': 'auto', 'dv': 'phone'}


class AReportCountsOneViewUnderItsLookTests(TestCase):

    def test_one_report_counts_one_view(self):
        read_and_report(self.client, '/fr/retro/about/', A_LOOK)
        hit = UsageHit.objects.get()
        self.assertEqual(('atelier', 'dark', 'auto', 'phone', 'fr', 'retro', 1),
                         (hit.design, hit.theme, hit.theme_mode, hit.device, hit.language,
                          hit.game_version, hit.count))

    def test_the_same_look_adds_to_its_line_and_another_look_gets_its_own(self):
        read_and_report(self.client, '/about/', A_LOOK)
        read_and_report(self.client, '/about/', A_LOOK)
        read_and_report(self.client, '/about/', dict(A_LOOK, d='classic', tm='chosen'))
        self.assertEqual([('atelier', 2), ('classic', 1)],
                         sorted(UsageHit.objects.values_list('design', 'count')))

    def test_the_line_holds_no_more_than_the_look_the_day_and_the_page(self):
        fields = {f.name for f in UsageHit._meta.get_fields()}
        self.assertEqual({'id', 'day', 'design', 'theme', 'theme_mode', 'device', 'language',
                          'game_version', 'human', 'count'}, fields)

    def test_a_report_with_a_look_sets_no_cookie(self):
        token = the_token_in(self.client.get('/about/', HTTP_USER_AGENT=A_BROWSER))
        answer = report(self.client, token, A_LOOK)
        self.assertEqual(204, answer.status_code)
        self.assertFalse(answer.cookies)


class TheEndpointRejectsBadValuesTests(TestCase):

    def test_a_value_off_a_list_counts_no_look_but_still_counts_the_page(self):
        for bad in ({'d': 'hacker'}, {'th': 'blue'}, {'tm': 'yes'}, {'dv': 'watch'},
                    {'d': 'atelier ' * 40}, {'d': ''}, {'dv': 'PHONE'}):
            with self.subTest(bad=bad):
                answer = read_and_report(self.client, '/about/', dict(A_LOOK, **bad))
                self.assertEqual(200, answer.status_code)
                self.assertFalse(UsageHit.objects.exists())
        self.assertEqual(7, PageHit.objects.get(path='/about/').count)

    def test_a_report_without_a_look_counts_the_page_only(self):
        read_and_report(self.client, '/about/')
        self.assertEqual(1, PageHit.objects.get().count)
        self.assertFalse(UsageHit.objects.exists())

    def test_a_forged_token_counts_no_look(self):
        token = the_token_in(self.client.get('/about/', HTTP_USER_AGENT=A_BROWSER))
        self.assertEqual(204, report(self.client, token + 'x', A_LOOK).status_code)
        self.assertFalse(UsageHit.objects.exists())

    def test_a_crawler_counts_no_look(self):
        token = the_token_in(self.client.get('/about/', HTTP_USER_AGENT=A_BROWSER))
        report(self.client, token, A_LOOK, HTTP_USER_AGENT='GPTBot/1.2')
        self.assertFalse(UsageHit.objects.exists())


class TheScriptSendsOnlyTheListedValuesTests(TestCase):

    def test_every_value_the_script_can_send_is_on_the_server_list(self):
        with open(finders.find('chardata/seen.js'), encoding='utf-8') as handle:
            script = handle.read()
        sent = dict(re.findall(r"fields\.set\('(d|th|tm|dv)', (.+?)\);", script))
        self.assertEqual({'d', 'th', 'tm', 'dv'}, set(sent))
        for field, _column, allowed in USAGE_FIELDS:
            with self.subTest(field=field):
                # The values a branch answers, not the classes and cookie values it tests
                values = set(re.findall(r"\? '([a-z]+)'|: '([a-z]+)'", sent[field]))
                values = {v for pair in values for v in pair if v}
                self.assertTrue(values)
                self.assertLessEqual(values, set(allowed))


class ThePrivacyPageSaysWhatTheLookCountsTests(TestCase):

    SENTENCES = {
        'en': 'which design and theme it was shown in',
        'fr': "le design et le thème dans lesquels elle s'est affichée",
        'es': 'en qué diseño y tema se mostró',
        'pt': 'em qual design e tema ela foi exibida',
        'de': 'in welchem Design und Theme sie angezeigt wurde',
    }

    def test_each_language_carries_the_sentence(self):
        for lang, sentence in self.SENTENCES.items():
            with self.subTest(lang=lang):
                path = '/privacy/' if lang == 'en' else '/%s/privacy/' % lang
                self.assertContains(self.client.get(path, HTTP_ACCEPT_LANGUAGE=lang), sentence)
