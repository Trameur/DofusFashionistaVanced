# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The live visitor figures answer staff only, are never cached or indexed, and the Overview tab shows them."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from chardata.models import ActiveVisitor

URL = '/admin-tools/live.json'


class TheLiveFiguresAreForStaffOnlyTests(TestCase):

    def test_an_anonymous_visitor_gets_a_404(self):
        self.assertEqual(404, self.client.get(URL).status_code)

    def test_a_signed_in_reader_gets_a_404(self):
        self.client.force_login(User.objects.create_user('reader', 'r@x.test', 'pw-42-solid'))
        self.assertEqual(404, self.client.get(URL).status_code)

    def test_staff_gets_the_counts_uncached_and_unindexed(self):
        ActiveVisitor.objects.create(key='a', human=True, seen=timezone.now())
        ActiveVisitor.objects.create(key='b', human=False, seen=timezone.now())
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        answer = self.client.get(URL)
        self.assertEqual(200, answer.status_code)
        self.assertEqual({'humans_5': 1, 'robots_5': 1, 'humans_30': 1, 'robots_30': 1},
                         answer.json())
        self.assertEqual('private, no-store', answer['Cache-Control'])
        self.assertEqual('noindex', answer['X-Robots-Tag'])

    def test_the_overview_tab_shows_them_and_where_to_refresh_them(self):
        ActiveVisitor.objects.create(key='a', human=True, seen=timezone.now())
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid'))
        html = self.client.get('/admin-tools/?tab=overview&fragment=1').content.decode('utf-8')
        self.assertIn('data-live-url="%s"' % URL, html)
        self.assertRegex(html, r'data-live="humans_5">1<')
