from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata import admin_stats as stats
from chardata.models import BuildComment, BuildVote, Char, CHAR_BLOBS
from chardata.tests_the_site_stats_cost_two_grouped_queries_once_an_hour import _char
from chardata.util import shared_build_path


class CommunityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('reader')
        self.leader = _char(self.user, 'dofus3', shared=True)
        self.leader.view_count = 30
        self.leader.name = 'Frost'
        self.leader.char_name = ''
        self.leader.save()
        other = _char(self.user, 'dofus3', shared=True)
        _char(self.user, 'dofus3', shared=True)
        for build in (self.leader, other, _char(self.user, 'dofus3'),
                      _char(self.user, 'dofus3', shared=True, deleted=True),
                      _char(self.user, 'dofus2', shared=True)):
            BuildVote.objects.create(user=self.user, build=build, vote_type='like')
        BuildVote.objects.create(user=self.user, build=self.leader, vote_type='favorite')
        for deleted in (False, False, True):
            BuildComment.objects.create(user=self.user, build=self.leader,
                                        content='A note', deleted=deleted)
        self.period = stats.resolve_period('7d')

    def snapshot(self):
        with mock.patch.object(stats, 'ROW_CAP', 1), \
                mock.patch.object(stats, 'counted_versions', return_value=['dofus3', 'dofus2']):
            return stats.community(self.period, 'dofus3')

    def test_one_light_ranking_and_two_independent_counts_use_shared_subqueries(self):
        with CaptureQueriesContext(connection) as queries:
            self.snapshot()
        self.assertEqual(6, len(queries))
        ranking = queries[0]['sql']
        self.assertIn('LIMIT 1', ranking)
        for field in CHAR_BLOBS:
            self.assertNotIn(connection.ops.quote_name(field), ranking)
        for model in (BuildComment, BuildVote):
            counts = [q['sql'] for q in queries if model._meta.db_table in q['sql']
                      and 'GROUP BY' in q['sql']]
            self.assertEqual(1, len(counts))
            self.assertIn(' IN (SELECT ', counts[0])
        self.assertFalse(any(BuildComment._meta.db_table in q['sql']
                             and BuildVote._meta.db_table in q['sql'] for q in queries))

    def test_the_leader_keeps_both_totals_and_the_bands_cover_unranked_builds(self):
        data = self.snapshot()
        self.assertEqual([{'name': 'Frost', 'version': stats.VERSION_LABELS['dofus3'],
                           'views': 30, 'comments': 2, 'votes': 2,
                           'url': shared_build_path(self.leader)}], data['top_builds'])
        self.assertEqual([('0', 1), ('1-2', 1), ('3-5', 1), ('6-10', 0), ('11+', 0)],
                         data['engagement'])

    def test_an_empty_version_has_no_bands(self):
        Char.objects.update(link_shared=False)
        data = self.snapshot()
        self.assertEqual([], data['top_builds'])
        self.assertEqual([], data['engagement'])
