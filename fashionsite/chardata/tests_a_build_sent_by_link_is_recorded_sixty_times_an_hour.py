# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build sent by link or through the hop is recorded sixty times an hour for one address, then refused."""

import html
import json

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import translation

from chardata import fashionista_build
from chardata.fashionista_build_view import MAX_BODY
from chardata.models import Char, ImportAttempt, RateCounter
from chardata.rate_limit import hits
from chardata.text_build_view import (MALFORMED_LINKS_PER_ADDRESS, SENT_LINK_WINDOW,
                                      SENT_LINKS_PER_ADDRESS)
from chardata.wakfu_build_file import export_build
from chardata.wakfu_solution_for_tests import ResultPageCase

BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
ADDRESS, OTHER = '203.0.113.7', '203.0.113.8'
KEY = 'sent-link-ip:%s'
MALFORMED_KEY = 'sent-malformed-ip:%s'


class _LinkCase:
    path = None

    def payload(self, number):
        raise NotImplementedError

    def send(self, payload, address=ADDRESS, client=None, **extra):
        return self.raw(fashionista_build.encode_link_data(payload), address, client, **extra)

    def raw(self, data, address=ADDRESS, client=None, **extra):
        return (client or Client()).get(self.path, {'data': data}, HTTP_USER_AGENT=BROWSER,
                                        REMOTE_ADDR=address, **extra)

    def fill(self, count, address=ADDRESS):
        for number in range(count):
            self.send(self.payload(number), address)

    def seed(self, count):
        from django.utils import timezone
        RateCounter.objects.create(key=KEY % ADDRESS, window_start=timezone.now(), count=count)

    def test_the_sixty_first_link_writes_no_row_and_another_address_still_works(self):
        cache.clear()
        builds = Char.objects.count()
        self.fill(SENT_LINKS_PER_ADDRESS)
        self.assertEqual(60, ImportAttempt.objects.count())
        refused = self.send(self.payload(60))
        self.assertEqual(429, refused.status_code)
        self.assertIn(fashionista_build.message('rate_limited'),
                      html.unescape(refused.content.decode('utf-8')))
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertEqual(200, self.send(self.payload(60), OTHER).status_code)
        self.assertEqual(61, ImportAttempt.objects.count())
        self.assertEqual(builds, Char.objects.count())

    def hop(self, payload, address=ADDRESS):
        return Client().post(self.path, {'data': json.dumps(payload), 'hop': '1'},
                             HTTP_USER_AGENT=BROWSER, REMOTE_ADDR=address)

    def test_the_sixty_first_malformed_link_writes_no_row(self):
        for number in range(MALFORMED_LINKS_PER_ADDRESS):
            self.assertNotEqual(429, self.raw('bad%d' % number).status_code)
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertEqual(0, hits(KEY % ADDRESS, SENT_LINK_WINDOW))
        self.assertEqual(429, self.raw('bad60').status_code)
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertNotEqual(429, self.raw('bad60', OTHER).status_code)
        self.assertEqual(61, ImportAttempt.objects.count())

    def test_the_hop_shares_the_sixty_of_the_link(self):
        self.fill(30)
        for number in range(30, 60):
            self.assertEqual(200, self.hop(self.payload(number)).status_code)
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertEqual(429, self.hop(self.payload(60)).status_code)
        self.assertEqual(429, self.send(self.payload(60)).status_code)
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertEqual(200, self.hop(self.payload(60), OTHER).status_code)

    def straight(self, content, address=ADDRESS):
        return Client().post(self.path, {'data': content}, HTTP_USER_AGENT=BROWSER,
                             REMOTE_ADDR=address, HTTP_SEC_FETCH_SITE='same-origin')

    def test_a_form_of_our_own_origin_shares_the_sixty_of_the_link(self):
        self.fill(30)
        for number in range(30, 60):
            self.assertEqual(200, self.straight(json.dumps(self.payload(number))).status_code)
        self.assertEqual(429, self.straight(json.dumps(self.payload(60))).status_code)
        self.assertEqual(60, ImportAttempt.objects.count())
        self.assertEqual(200, self.straight(json.dumps(self.payload(60)), OTHER).status_code)

    def test_a_form_over_the_size_limit_counts_as_malformed(self):
        for number in range(3):
            self.straight('x' * (MAX_BODY + 1))
        self.assertEqual(3, hits(MALFORMED_KEY % ADDRESS, SENT_LINK_WINDOW))

    def test_a_form_of_another_site_reaches_the_hop_and_counts_nothing(self):
        page = Client().post(self.path, {'data': json.dumps(self.payload(0))},
                             HTTP_USER_AGENT=BROWSER, REMOTE_ADDR=ADDRESS)
        self.assertContains(page, 'name="hop"')
        self.assertEqual(0, ImportAttempt.objects.count())
        self.assertEqual(0, hits(KEY % ADDRESS, SENT_LINK_WINDOW))

    def test_the_sites_own_form_neither_counts_nor_meets_the_limit(self):
        self.seed(SENT_LINKS_PER_ADDRESS)
        client = Client()
        client.force_login(User.objects.create_user('paster', password='x'))
        page = client.post(self.path.replace('build', 'text'),
                           {'text': json.dumps(self.payload(0))},
                           HTTP_USER_AGENT=BROWSER, REMOTE_ADDR=ADDRESS)
        self.assertEqual(200, page.status_code)
        self.assertEqual(1, ImportAttempt.objects.count())
        self.assertEqual(60, hits(KEY % ADDRESS, SENT_LINK_WINDOW))

    def test_a_malformed_link_counts_apart_from_the_readable_ones(self):
        self.send(self.payload(0))
        self.assertEqual(1, hits(KEY % ADDRESS, SENT_LINK_WINDOW))
        for data in ('%%%', 'x', fashionista_build.encode_link_data({'format': 'other'}),
                     fashionista_build.encode_link_data(self.unreadable())):
            self.assertNotEqual(500, self.raw(data).status_code)
        self.assertEqual(1, hits(KEY % ADDRESS, SENT_LINK_WINDOW))
        self.assertEqual(4, hits(MALFORMED_KEY % ADDRESS, SENT_LINK_WINDOW))

    def test_a_signed_in_player_meets_the_same_limit(self):
        self.seed(SENT_LINKS_PER_ADDRESS)
        client = Client()
        client.force_login(User.objects.create_user('sender', password='x'))
        self.assertEqual(429, self.send(self.payload(0), client=client).status_code)
        self.assertEqual(0, ImportAttempt.objects.count())

    def test_the_refusal_speaks_the_players_language(self):
        self.seed(SENT_LINKS_PER_ADDRESS)
        for language in ('fr', 'en', 'es', 'pt', 'de'):
            with self.subTest(language=language):
                with translation.override(language):
                    said = str(fashionista_build.message('rate_limited'))
                page = self.send(self.payload(0), HTTP_ACCEPT_LANGUAGE=language)
                self.assertIn(said, html.unescape(page.content.decode('utf-8')))


class ADofusLinkIsRecordedSixtyTimesAnHour(_LinkCase, TestCase):
    path = '/import/build/'

    def payload(self, number):
        return dict(fashionista_build.example_payload('dofus3'), name='Build %d' % number)

    def unreadable(self):
        return dict(self.payload(1), items=[987654321])


class AWakfuLinkIsRecordedSixtyTimesAnHour(_LinkCase, ResultPageCase):
    path = '/wakfu/import/build/'

    def payload(self, number):
        return dict(export_build(self.char), name='Build %d' % number)

    def unreadable(self):
        return dict(self.payload(1), level='x')


del ResultPageCase
