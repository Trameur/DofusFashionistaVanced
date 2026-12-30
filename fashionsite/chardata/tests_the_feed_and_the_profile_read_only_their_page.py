"""The feed and a profile read the votes of the builds they show, and none of their stored sets."""
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.models import BuildVote, Char, UserAlias, UserFollow

HAS_A_SET = 'NOT ("chardata_char"."minimal_solution" = X\'\')'


class TheFeedAndTheProfileReadOnlyTheirPageTests(TestCase):

    def setUp(self):
        self.reader, self.author = User.objects.bulk_create(
            [User(username='reader'), User(username='author')])
        UserAlias.objects.create(user=self.author, alias='Aube')
        UserFollow.objects.create(follower=self.reader, followed=self.author)
        for n in range(3):
            char = Char.objects.create(
                owner=self.author, name='Brume%d' % n, char_name='Brume%d' % n, char_class='Iop',
                char_build='Str', level=200, minimum_stats=b'', minimum_crits=b'',
                stats_weight=b'', options=b'', inclusions=b'', exclusions=b'',
                link_shared=True, minimal_solution=b'x')
            BuildVote.objects.create(user=self.reader, build=char, vote_type='like')
        BuildVote.objects.create(user=self.reader, build=char, vote_type='favorite')
        self.client.force_login(self.reader)

    def _shown(self, path):
        with CaptureQueriesContext(connection) as queries:
            page = self.client.get(path)
        self.assertEqual(
            [row['sql'] for row in queries
             if 'minimal_solution' in row['sql'].replace(HAS_A_SET, '') or 'LEFT OUTER JOIN "chardata_buildvote"' in row['sql']],
            [])
        return [(b['char'].name, b['like_count'], b['favorite_count'])
                for b in page.context['builds']]

    def test_both_show_the_latest_builds_with_their_votes(self):
        wanted = [('Brume2', 1, 1), ('Brume1', 1, 0), ('Brume0', 1, 0)]
        for path in ('/feed/', '/user/Aube/'):
            with self.subTest(path=path):
                self.assertEqual(self._shown(path), wanted)
