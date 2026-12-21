# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Where names are listed, the badge is one query for the page, not one per name."""
import datetime

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.comment_view import get_comments_for_build
from chardata.models import BuildComment, Supporter, UserAlias
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build


def _owners(count, start=0):
    owners = []
    for i in range(start, start + count):
        user = User.objects.create_user('leaf%d' % i, 'leaf%d@example.test' % i, 'pw')
        UserAlias.objects.create(user=user, alias='Leaf%d' % i)
        Supporter.objects.create(user=user, since=datetime.date(2026, 12, 1))
        owners.append(user)
    return owners


def _supporter_queries(captured):
    return [q['sql'] for q in captured.captured_queries if 'chardata_supporter' in q['sql']]


class TheSupporterBadgeCostsNoQueryPerRowTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _gallery_queries(self):
        cache.clear()
        with CaptureQueriesContext(connection) as captured:
            html = self.client.get('/sharedbuilds/').content.decode('utf-8')
        return _supporter_queries(captured), html

    def test_the_gallery_asks_once_for_one_owner_or_twenty(self):
        for owner in _owners(1):
            _build(owner, 'Solo')
        one, html = self._gallery_queries()
        self.assertEqual(1, html.count('class="fm-supporter-badge"'))
        for i, owner in enumerate(_owners(19, start=1)):
            _build(owner, 'Many%d' % i)
        twenty, html = self._gallery_queries()
        self.assertEqual(20, html.count('class="fm-supporter-badge"'))
        self.assertEqual(1, len(one))
        self.assertEqual(len(one), len(twenty))

    def test_the_comments_ask_once_for_one_author_or_twenty(self):
        build = _build(_owners(1)[0], 'Talked')
        authors = _owners(20, start=1)
        BuildComment.objects.create(user=authors[0], build=build, content='one')
        with CaptureQueriesContext(connection) as captured:
            comments = get_comments_for_build(build, authors[0])
        one = _supporter_queries(captured)
        for author in authors[1:]:
            BuildComment.objects.create(user=author, build=build, content='more')
        with CaptureQueriesContext(connection) as captured:
            comments = get_comments_for_build(build, authors[0])
        self.assertEqual(20, sum(1 for c in comments if c['supporter']))
        self.assertEqual(1, len(one))
        self.assertEqual(len(one), len(_supporter_queries(captured)))
