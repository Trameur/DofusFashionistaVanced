from collections import Counter
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db.models import F, QuerySet
from django.test import TestCase

from chardata.models import Char, WorkshopItem
from chardata.workshop_view import MAX_QUANTITY


class WorkshopAddedQuantityTests(TestCase):

    def test_a_second_tab_leaves_room_for_only_one_of_two_worn_copies(self):
        owner = User.objects.create_user('paper-gear-crafter')
        self.client.force_login(owner)
        char = Char.objects.create(owner=owner, name='Paper Set', level=65,
                                   link_shared=False)
        card = WorkshopItem.objects.create(user=owner, item_id=301, quantity=MAX_QUANTITY - 2)
        original_get = QuerySet.get
        quantities_read = []

        def get_after_another_addition(query, *args, **kwargs):
            result = original_get(query, *args, **kwargs)
            if isinstance(result, WorkshopItem) and not quantities_read:
                quantities_read.append(result.quantity)
                WorkshopItem.objects.filter(pk=result.pk).update(quantity=F('quantity') + 1)
            return result

        url = '/workshop/addsolution/%d/' % char.pk
        with patch('chardata.workshop_view._solution_item_counts', return_value=Counter({301: 2})):
            with patch.object(QuerySet, 'get', get_after_another_addition):
                response = self.client.post(url, {'mode': 'increment'})
            self.assertEqual(200, response.status_code)
            self.assertEqual([MAX_QUANTITY - 2], quantities_read)
            self.assertEqual(1, response.json()['added'])
            card.refresh_from_db()
            self.assertEqual(MAX_QUANTITY, card.quantity)
            self.assertEqual(0, self.client.post(url).json()['added'])
