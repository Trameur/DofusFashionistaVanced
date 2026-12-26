from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.encyclopedia_view import _get_builds_using, _get_builds_using_set
from chardata.models import CHAR_BLOBS, ItemInSharedBuild
from chardata.tests_the_site_stats_cost_two_grouped_queries_once_an_hour import _char
from chardata.util import shared_build_path


class EncyclopediaBuildTests(TestCase):

    def setUp(self):
        self.popular = self.wear('Cedar', 80, 2)
        self.complete = self.wear('Pine', 40, 3)
        self.wear('Hidden', 90, 3, shared=False)
        self.wear('Gone', 100, 3, deleted=True)

    def wear(self, name, views, count, shared=True, deleted=False):
        char = _char(None, 'dofus3', shared, deleted)
        char.name, char.char_name, char.view_count = name, '', views
        char.minimal_solution = b'gear'
        char.save()
        for item in range(1, count + 1):
            ItemInSharedBuild.objects.create(char=char, ankama_id=item)
        return char

    def test_links_do_not_select_or_lazily_read_binary_fields(self):
        with CaptureQueriesContext(connection) as queries:
            _get_builds_using(1, 'dofus3')
            _get_builds_using_set([1, 2, 3], 'dofus3')
        self.assertEqual(3, len(queries))
        for query in queries:
            columns = query['sql'].split(' FROM ')[0]
            for field in CHAR_BLOBS:
                self.assertNotIn(connection.ops.quote_name(field), columns)

    def test_items_rank_by_views_and_sets_rank_by_pieces_before_views(self):
        links = [{'name': char.name, 'char_class': 'Iop', 'level': 200,
                  'views': char.view_count, 'url': shared_build_path(char)}
                 for char in (self.popular, self.complete)]
        self.assertEqual(links, _get_builds_using(1, 'dofus3'))
        self.assertEqual(links[::-1], _get_builds_using_set([1, 2, 3], 'dofus3'))
