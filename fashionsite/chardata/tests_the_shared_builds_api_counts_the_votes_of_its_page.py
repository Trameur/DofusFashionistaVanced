# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The shared builds API gives each build its own likes and favorites, and counts them for the builds it lists alone."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.models import BuildVote, Char


class TheSharedBuildsApiVotesTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        people = [User.objects.create_user('voter-%d' % n, 'v%d@x.test' % n, 'pw-42-solid')
                  for n in range(3)]
        self.builds = [Char.objects.create(
            name='Votes %d' % n, char_name='', char_class='Iop', char_build='', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
            exclusions=b'', owner=people[0], link_shared=True, game_version='dofus3',
            minimal_solution=b'x') for n in range(3)]
        for person in people:
            BuildVote.objects.create(user=person, build=self.builds[0], vote_type='like')
        BuildVote.objects.create(user=people[1], build=self.builds[0], vote_type='favorite')
        BuildVote.objects.create(user=people[2], build=self.builds[1], vote_type='favorite')

    def _page(self, **asked):
        with CaptureQueriesContext(connection) as queries:
            answer = self.client.get('/api/v1/shared-builds/', asked)
        self.assertEqual(200, answer.status_code)
        return answer.json(), [query['sql'] for query in queries.captured_queries]

    def test_each_build_carries_its_own_votes(self):
        page, _queries = self._page()
        self.assertEqual({'Votes 0': (3, 1), 'Votes 1': (0, 1), 'Votes 2': (0, 0)},
                         {build['name']: (build['like_count'], build['favorite_count'])
                          for build in page['results']})
        self.assertEqual(3, page['total'])

    def test_the_votes_are_read_for_the_listed_builds_alone(self):
        page, queries = self._page(page_size=1)
        self.assertEqual(1, len(page['results']))
        votes = [sql for sql in queries if 'chardata_buildvote' in sql]
        self.assertEqual(1, len(votes))
        self.assertNotIn('JOIN', votes[0])

    def test_a_page_past_the_end_is_empty_and_keeps_the_total(self):
        page, _queries = self._page(page=50)
        self.assertEqual(([], 3), (page['results'], page['total']))

    def test_the_list_reads_no_stored_set(self):
        _page, queries = self._page()
        self.assertEqual([], [sql for sql in queries
                              if 'minimal_solution' in sql.partition(' FROM ')[0]])
