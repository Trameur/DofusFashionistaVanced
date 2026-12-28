from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import workshop_view
from chardata.models import WorkshopItem, WorkshopStock
from chardata.tests_the_workshop_saves_stock_in_batches_without_changing_limits_or_undo import change
from chardata.tests_the_workshop_stock_endpoint_guards_its_owner import _post_stock


class WorkshopStockConflictsTests(TestCase):

    def setUp(self):
        self.player = User.objects.create_user('ore-gatherer')
        self.client.force_login(self.player)

    def test_a_stale_max_keeps_the_balance_left_by_crafting(self):
        card = WorkshopItem.objects.create(user=self.player, item_id=31, quantity=1)
        _post_stock(self.client, [change(4, 20)])
        with patch.object(workshop_view, '_per_unit_recipe_needs', return_value={(4, 'ore'): 10}):
            crafted = self.client.post('/workshop/craft/%d/' % card.pk)
        self.assertEqual({'4:ore': 10}, crafted.json()['stock'])

        response = _post_stock(self.client, [
            dict(change(4, 20), previous_owned=20),
            dict(change(9, 3), previous_owned=0),
        ])
        self.assertEqual(200, response.status_code)
        self.assertEqual({'4:ore': 10, '9:ore': 3}, response.json()['stock'])
        self.assertEqual(['4:ore'], response.json()['conflicts'])
        self.assertEqual(10, WorkshopStock.objects.get(ingredient_ankama_id=4).owned)

    def test_an_edit_based_on_a_removed_balance_does_not_recreate_it(self):
        _post_stock(self.client, [change(4, 20)])
        _post_stock(self.client, [change(4, 0)])
        response = _post_stock(self.client, [dict(change(4, 21), previous_owned=20)])
        self.assertEqual({'4:ore': 0}, response.json()['stock'])
        self.assertEqual(['4:ore'], response.json()['conflicts'])
        self.assertFalse(WorkshopStock.objects.exists())

    def test_the_row_limit_response_includes_the_stale_resources_balance(self):
        _post_stock(self.client, [change(4, 10)])
        with patch.object(workshop_view, 'MAX_STOCK_ROWS_PER_VERSION', 1):
            response = _post_stock(self.client, [
                dict(change(4, 20), previous_owned=20),
                dict(change(9, 3), previous_owned=0),
            ])

        self.assertEqual(400, response.status_code)
        self.assertEqual({'4:ore': 10}, response.json()['stock'])
        self.assertEqual(['4:ore'], response.json()['conflicts'])
        self.assertEqual(1, WorkshopStock.objects.count())

    def test_a_stale_tab_is_told_every_current_count(self):
        _post_stock(self.client, [change(4, 10), change(7, 6)])
        response = _post_stock(self.client, [dict(change(4, 21), previous_owned=20)])
        self.assertEqual({'4:ore': 10, '7:ore': 6}, response.json()['all_stock'])

    def test_a_page_without_a_previous_balance_can_still_replace_it(self):
        _post_stock(self.client, [change(4, 10)])
        response = _post_stock(self.client, [change(4, 20)])
        self.assertEqual({'success': True, 'stock': {'4:ore': 20}}, response.json())
        self.assertEqual(20, WorkshopStock.objects.get().owned)
