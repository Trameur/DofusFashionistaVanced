"""The most voted order ranks the voted builds from their votes and lets the others follow by date."""
import datetime
import pickle

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Q
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata.models import BuildVote, Char
from chardata.shared_builds_view import MostVotedFirst, _shared_chars
from fashionistapulp.modelresult import ModelResultMinimal

GALLERY = '/sharedbuilds/'


class TheMostVotedOrderTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        stored = pickle.dumps(ModelResultMinimal({}, {
            'options': {}, 'origin': 'generated', 'char_level': 200,
            'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                                   'Intelligence': 0, 'Chance': 0, 'Agility': 0},
            'locked_equips': {}}, {}))
        Char.objects.bulk_create([
            Char(name='Aube %d' % n, char_name='Aube%d' % n, char_class='Iop' if n % 3 else 'Cra',
                 char_build='Str', level=200, minimum_stats=b'', minimum_crits=b'',
                 stats_weight=b'', options=b'', inclusions=b'', exclusions=b'',
                 link_shared=True, minimal_solution=stored)
            for n in range(60)])
        cls.builds = list(Char.objects.order_by('id'))
        for rank, char in enumerate(cls.builds):
            Char.objects.filter(pk=char.pk).update(
                modified_time=now - datetime.timedelta(hours=(rank * 7) % 60))
        cls.readers = User.objects.bulk_create(
            [User(username='reader%d' % n) for n in range(4)])
        BuildVote.objects.bulk_create([
            BuildVote(user=reader, build=cls.builds[n], vote_type='like')
            for n in range(0, 60, 2) for reader in cls.readers[:n % 4 + 1]] + [
            BuildVote(user=cls.readers[0], build=cls.builds[n], vote_type='favorite')
            for n in range(1, 60, 5)])

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _by_a_join(self, builds, vote_type):
        return list(builds.annotate(votes=Count('buildvote', filter=Q(buildvote__vote_type=vote_type)))
                    .order_by('-votes', '-modified_time', '-created_time', '-id')
                    .values_list('id', flat=True))

    def test_every_page_holds_what_the_join_would_give(self):
        for vote_type in ('like', 'favorite'):
            for builds in (_shared_chars('dofus3'),
                           _shared_chars('dofus3').filter(char_class='Cra')):
                wanted = self._by_a_join(builds, vote_type)
                ranked = MostVotedFirst(builds.order_by('-modified_time', '-created_time', '-id'),
                                        vote_type)
                self.assertEqual(ranked.count(), len(wanted))
                for size in (7, 24):
                    for start in range(0, len(wanted), size):
                        stop = min(start + size, len(wanted))
                        with self.subTest(vote_type=vote_type, start=start, size=size):
                            self.assertEqual(ranked[start:stop], wanted[start:stop])

    def test_the_gallery_shows_the_most_liked_first_with_its_count(self):
        page = self.client.get(GALLERY, {'order_by': 'likes'})
        likes = [entry['like_count'] for entry in page.context['builds']]
        self.assertEqual(likes, sorted(likes, reverse=True))
        self.assertEqual(likes[0], 3)

    def test_no_order_joins_the_votes_to_the_gallery(self):
        for order in ('likes', 'favorites', 'created'):
            with self.subTest(order=order), CaptureQueriesContext(connection) as queries:
                self.client.get(GALLERY, {'order_by': order})
            self.assertEqual(
                [row['sql'] for row in queries if 'LEFT OUTER JOIN "chardata_buildvote"' in row['sql']],
                [])

    def test_the_liked_builds_of_a_reader_are_counted_once(self):
        self.client.force_login(self.readers[1])
        page = self.client.get(GALLERY, {'show_liked': '1', 'order_by': 'likes'})
        mine = set(BuildVote.objects.filter(user=self.readers[1], vote_type='like')
                   .values_list('build_id', flat=True))
        self.assertEqual({entry['char'].id for entry in page.context['builds']}, mine)
        self.assertEqual(page.context['page_obj'].paginator.count, len(mine))
        self.assertTrue(all(entry['user_liked'] for entry in page.context['builds']))
