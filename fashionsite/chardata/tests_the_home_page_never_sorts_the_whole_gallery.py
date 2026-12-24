"""The popular builds of the home page are ranked before their votes are joined."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import home_view
from chardata.data_versions import current_data_version
from chardata.models import BuildVote, Char


def _build(name, **fields):
    fields.setdefault('minimal_solution', b'x')
    return Char.objects.create(
        name=name, char_name=name, char_class='Iop', char_build='Str', level=200,
        minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
        exclusions=b'', link_shared=True, **fields)


class ThePopularBuildsTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_voted_and_seen_builds_share_one_ranking(self):
        now = {'solved_version': current_data_version('dofus3'), 'solved_time': timezone.now()}
        readers = User.objects.bulk_create([User(username='reader%d' % n) for n in range(2)])
        seen = _build('Seen', view_count=4, **now)
        favorite = _build('Favorite', **now)
        liked = _build('Liked', **now)
        plain = _build('Plain', **now)
        BuildVote.objects.create(user=readers[0], build=favorite, vote_type='favorite')
        BuildVote.objects.create(user=readers[0], build=liked, vote_type='like')
        with CaptureQueriesContext(connection) as queries:
            featured = home_view._score_featured_builds('dofus3')
        self.assertEqual([(build['char_name'], build['like_count'], build['favorite_count'])
                          for build in featured],
                         [(favorite.name, 0, 1), (seen.name, 0, 0), (liked.name, 1, 0),
                          (plain.name, 0, 0)])
        joined = [row['sql'] for row in queries if 'JOIN "chardata_buildvote"' in row['sql']]
        self.assertTrue(all('"chardata_char"."id" IN (' in sql for sql in joined))
