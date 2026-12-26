from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from chardata.management.commands import reindex_builds_by_item as reindex
from chardata.models import Char, ItemInSharedBuild, ItemPopularity, SiteSetting


class ReindexTests(TestCase):
    def setUp(self):
        Char.objects.bulk_create([
            Char(pk=41, level=30, link_shared=True, minimal_solution=b'old'),
            Char(pk=73, level=40, link_shared=False, minimal_solution=b'private'),
        ])
        self.old = ItemInSharedBuild.objects.create(char_id=41, ankama_id=500)
        self.count = ItemPopularity.objects.create(ankama_id=500, builds=9, eligible=10)
        self.date = SiteSetting.objects.create(key='item_popularity_computed_at', value='2020-03-01')

    def rebuild(self, **options):
        item = SimpleNamespace(ankama_id=15)
        result = SimpleNamespace(item_list=[item, item, SimpleNamespace(ankama_id=16)])
        with patch.object(reindex, 'get_solution', return_value=result), patch(
                'fashionistapulp.structure.get_structure', return_value=None):
            call_command('reindex_builds_by_item', stdout=StringIO(), **options)

    def assert_original(self):
        self.assertEqual(list(ItemInSharedBuild.objects.all()), [self.old])
        self.assertEqual(list(ItemPopularity.objects.all()), [self.count])
        self.date.refresh_from_db()
        self.assertEqual(self.date.value, '2020-03-01')

    def test_limit_is_read_only_even_if_it_covers_every_shared_build(self):
        for shared in (False, True):
            with self.subTest(shared=shared):
                self.rebuild(limit=1, shared_only=shared)
                self.assert_original()

    def test_an_error_after_the_first_batch_rolls_back_the_replacement(self):
        self.more_builds()
        insert = ItemInSharedBuild.objects.bulk_create
        sizes = []

        def fail_second(rows, **kwargs):
            sizes.append(len(rows))
            if len(sizes) == 2:
                raise RuntimeError('disk full')
            return insert(rows, **kwargs)

        with patch.object(ItemInSharedBuild.objects, 'bulk_create', side_effect=fail_second):
            with self.assertRaisesRegex(RuntimeError, 'disk full'):
                self.rebuild()
        self.assertEqual(sizes, [1000, 4])
        self.assert_original()

    def more_builds(self):
        Char.objects.bulk_create([
            Char(pk=100 + i * 2, level=50, link_shared=True, minimal_solution=b'set')
            for i in range(501)
        ])

    def test_pages_keep_sparse_ids_and_count_private_wearers_once(self):
        self.more_builds()
        self.rebuild()
        self.assertEqual(ItemInSharedBuild.objects.count(), 1004)
        self.assertFalse(ItemInSharedBuild.objects.filter(char_id=73).exists())
        self.assertEqual(ItemInSharedBuild.objects.filter(char_id=1100).count(), 2)
        self.assertEqual(list(ItemPopularity.objects.order_by('ankama_id').values_list(
            'ankama_id', 'builds', 'eligible')), [(15, 503, 503), (16, 503, 503)])

    def test_shared_only_keeps_the_counts(self):
        self.rebuild(shared_only=True)
        self.assertEqual(ItemInSharedBuild.objects.count(), 2)
        self.assertEqual(list(ItemPopularity.objects.all()), [self.count])
        self.date.refresh_from_db()
        self.assertEqual(self.date.value, '2020-03-01')
