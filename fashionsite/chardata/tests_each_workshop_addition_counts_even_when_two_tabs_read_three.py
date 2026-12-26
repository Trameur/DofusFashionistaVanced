from unittest.mock import patch

from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.test import TestCase

from chardata.models import Char, WorkshopItem
from chardata.tests_addsolution_mode_missing_leaves_quantities_unchanged import (
    _minimal_solution_blob, _three_items_in_distinct_slots)
from chardata.workshop_view import MAX_QUANTITY
from fashionistapulp.structure import get_current_game_version, set_current_game_version


class WorkshopAdditionsTests(TestCase):
    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')
        owner = User.objects.create_user('CrafterMica')
        self.client.force_login(owner)
        item = _three_items_in_distinct_slots()[0]
        self.card = WorkshopItem.objects.create(user=owner, item_id=item, quantity=3)
        char = Char.objects.create(owner=owner, name='Mica', char_name='Mica', char_class='Iop',
                                   level=200, link_shared=False, game_version='dofus3',
                                   minimal_solution=_minimal_solution_blob([item]))
        self.bulk = '/workshop/addsolution/%d/' % char.pk

    def overlap(self, url):
        original = QuerySet.get
        reads = []

        def read(query, *args, **kwargs):
            result = original(query, *args, **kwargs)
            if isinstance(result, WorkshopItem) and not reads:
                reads.append(result.quantity)
                WorkshopItem.objects.filter(pk=result.pk).update(quantity=4)
            return result

        with patch.object(QuerySet, 'get', read):
            response = self.client.post(url, {'item_id': self.card.item_id, 'mode': 'increment'})
        self.assertEqual(200, response.status_code)
        self.assertEqual([3], reads)
        self.card.refresh_from_db()
        self.assertEqual(5, self.card.quantity)
        return response.json()

    def test_one_more_after_another_tab_added_one_returns_five(self):
        self.assertEqual(5, self.overlap('/workshop/add/')['quantity'])

    def test_a_bulk_addition_counts_once_after_another_tab_added_one(self):
        self.assertEqual(1, self.overlap(self.bulk)['added'])

    def test_missing_skips_the_card_and_neither_path_exceeds_the_cap(self):
        self.assertEqual(0, self.client.post(self.bulk, {'mode': 'missing'}).json()['added'])
        self.card.refresh_from_db()
        self.assertEqual(3, self.card.quantity)
        result = self.client.post('/workshop/add/', {'item_id': self.card.item_id, 'quantity': MAX_QUANTITY})
        self.assertEqual(MAX_QUANTITY, result.json()['quantity'])
        self.assertEqual(0, self.client.post(self.bulk).json()['added'])
        self.card.refresh_from_db()
        self.assertEqual(MAX_QUANTITY, self.card.quantity)
