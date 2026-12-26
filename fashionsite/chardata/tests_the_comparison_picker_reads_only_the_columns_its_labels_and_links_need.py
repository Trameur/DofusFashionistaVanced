import pickle

from django.contrib.auth.models import User
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from chardata import compare_sets_view as picker
from chardata.models import BuildVote, CHAR_BLOBS
from chardata.tests_the_site_stats_cost_two_grouped_queries_once_an_hour import _char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import make_char


class PickerTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('picker')
        self.request = RequestFactory().get('/choose_compare_sets/')
        self.request.user = self.user

    def vote(self, char):
        for kind in ('favorite', 'like'):
            BuildVote.objects.create(user=self.user, build=char, vote_type=kind)

    def sections(self, version, expected):
        self.request.game_version = version
        with translation.override('en'), CaptureQueriesContext(connection) as queries:
            sections = picker._build_compare_picker_sections(self.request)
        self.assertEqual(3, len(queries))
        for query in queries:
            columns = query['sql'].split(' FROM ')[0]
            loaded = {field for field in CHAR_BLOBS if connection.ops.quote_name(field) in columns}
            self.assertEqual(expected, loaded)
        return [section['builds'] for section in sections]

    def dofus_builds(self):
        own = _char(self.user, 'dofus3')
        public = _char(None, 'dofus3', shared=True)
        for char in (own, public):
            char.minimal_solution = b'gear'
            char.save()
        self.vote(public)
        return own, public

    def test_owned_and_voted_dofus_entries_need_no_binary_columns(self):
        self.dofus_builds()
        self.sections('dofus3', set())

    def test_all_three_sections_match_entries_from_complete_rows(self):
        own, public = self.dofus_builds()
        sections = picker._build_compare_picker_sections(self.request)
        self.assertEqual(['owned', 'favorites', 'likes'], [s['key'] for s in sections])
        for section, char in zip(sections, (own, public, public)):
            self.assertEqual(picker._compare_picker_entries(self.request, [char]),
                             section['builds'])

    def test_wakfu_keeps_both_the_saved_set_and_the_fallback_role(self):
        with wakfu_flag(True):
            char = make_char(self.user, preset='tank')
            char.minimal_solution = pickle.dumps(None)
            char.save()
            self.vote(char)
            groups = self.sections('wakfu', {'minimal_solution', 'options'})
        for entries in groups:
            self.assertEqual('Tank', entries[0]['build'])
            self.assertEqual('/wakfu/solution/%d/' % char.pk, entries[0]['link'])
