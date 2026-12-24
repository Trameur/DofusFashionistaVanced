"""The inventory counts all its folders in one query."""
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.models import InventoryFolder, InventoryItem


class TheInventoryCountsItsFoldersAtOnceTests(TestCase):

    def setUp(self):
        self.player = User.objects.create(username='player')
        self.client.force_login(self.player)

    def _folders(self, first, last):
        for n in range(first, last):
            folder = InventoryFolder.objects.create(
                user=self.player, name='Aube%02d' % n, game_version='dofus3')
            InventoryItem.objects.bulk_create(
                [InventoryItem(folder=folder, item_id=1) for _unused in range(n)])

    def _queries(self, path):
        with CaptureQueriesContext(connection) as queries:
            answer = self.client.get(path)
        return answer, len(queries)

    def test_more_folders_ask_for_no_more_queries(self):
        self._folders(0, 2)
        self.client.get('/inventory/')
        few = [self._queries(path)[1] for path in ('/inventory/', '/inventory/folders/')]
        self._folders(2, 8)
        page, page_queries = self._queries('/inventory/')
        listing, listing_queries = self._queries('/inventory/folders/')
        self.assertEqual([page_queries, listing_queries], few)
        self.assertEqual([folder['count'] for folder in page.context['folders']], list(range(8)))
        self.assertEqual([folder['count'] for folder in listing.json()['folders']], list(range(8)))
