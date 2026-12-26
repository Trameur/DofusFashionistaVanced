from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import workshop_view
from chardata.models import WorkshopItem, WorkshopStock, WorkshopUndo
from chardata.tests_the_workshop_stock_endpoint_guards_its_owner import _post_stock


def change(key, owned, subtype='ore'):
    return {'ingredient_ankama_id': key, 'subtype': subtype, 'owned': owned}


class StockBatchTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('ore-counter')
        self.client.force_login(self.user)
        self.stock = WorkshopStock.objects.filter(user=self.user, game_version='dofus3')

    def test_a_full_batch_updates_and_deletes_in_groups_and_dates_the_surviving_rows(self):
        WorkshopStock.objects.bulk_create([
            WorkshopStock(user=self.user, ingredient_ankama_id=i, ingredient_subtype='ore', owned=3)
            for i in range(300)])
        before = timezone.now() - timedelta(days=1)
        self.stock.update(updated_time=before)
        updates = [change(i, i if i % 3 else 0) for i in range(300)]
        with CaptureQueriesContext(connection) as queries:
            response = _post_stock(self.client, updates)
        statements = [q['sql'] for q in queries if WorkshopStock._meta.db_table in q['sql']]
        self.assertLessEqual(len(statements), 6)
        expected = {'%d:ore' % i: i if i % 3 else 0 for i in range(300)}
        self.assertEqual({'success': True, 'stock': expected}, response.json())
        self.assertEqual({i: i for i in range(300) if i % 3},
                         dict(self.stock.values_list('ingredient_ankama_id', 'owned')))
        self.assertFalse(self.stock.filter(updated_time__lte=before).exists())

    def test_one_edit_does_not_read_the_whole_stock(self):
        _post_stock(self.client, [change(1, 2), change(2, 4)])
        with CaptureQueriesContext(connection) as queries:
            response = _post_stock(self.client, [change(1, 5)])
        self.assertEqual({'success': True, 'stock': {'1:ore': 5}}, response.json())
        for query in queries:
            sql = query['sql'].lower()
            if 'select' in sql and WorkshopStock._meta.db_table in sql:
                self.assertTrue('count(' in sql or 'ingredient_ankama_id' in sql.split('where')[-1], sql)

    def test_a_deletion_does_not_make_room_in_the_same_request_and_the_last_value_wins(self):
        _post_stock(self.client, [change(1, 3), change(1, 8, 'wood')])
        with patch.object(workshop_view, 'MAX_STOCK_ROWS_PER_VERSION', 2):
            refused = _post_stock(self.client, [change(1, 0), change(2, 7)])
            self.assertEqual(400, refused.status_code)
            self.assertEqual(3, self.stock.get(ingredient_subtype='ore').owned)
            response = _post_stock(self.client, [change(1, 6), change(1, 0), change(1, 9, 'wood')])
        self.assertEqual({'success': True, 'stock': {'1:ore': 0, '1:wood': 9}}, response.json())
        self.assertEqual(9, self.stock.get().owned)

    def test_subtypes_follow_the_database_collation_in_request_order(self):
        _post_stock(self.client, [change(1, 4)])
        same = self.stock.filter(ingredient_subtype='ORE').exists()
        response = _post_stock(self.client, [change(1, 7), change(1, 0, 'ORE')])
        self.assertEqual({'success': True, 'stock': {'1:ore': 7, '1:ORE': 0}}, response.json())
        self.assertEqual([] if same else [7], list(self.stock.values_list('owned', flat=True)))

    def test_undo_adds_the_consumed_amount_to_the_edited_stock_only_once(self):
        card = WorkshopItem.objects.create(user=self.user, item_id=31, quantity=2)
        WorkshopUndo.objects.create(
            user=self.user, workshop_item_id=card.pk, item_id=card.item_id,
            stock_deltas=[{'ankama_id': 3, 'subtype': 'ore', 'per_unit': 4}])
        _post_stock(self.client, [change(3, 10), change(4, 6)])
        _post_stock(self.client, [change(3, 15), change(4, 0)])
        url = '/workshop/uncraft/%d/' % card.pk
        self.assertEqual({'3:ore': 19}, self.client.post(url).json()['stock'])
        self.assertEqual(404, self.client.post(url).status_code)
        self.assertEqual(19, self.stock.get().owned)
