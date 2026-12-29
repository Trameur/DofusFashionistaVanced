"""A card crafted away or removed between the two steps of an addition is added as a new one."""
from unittest import mock

from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.test import TestCase

from chardata.models import WorkshopItem
from chardata.tests_addsolution_mode_missing_leaves_quantities_unchanged import (
    _three_items_in_distinct_slots)
from fashionistapulp.structure import get_current_game_version, set_current_game_version


class CardGoneDuringARequestTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')
        self.owner = User.objects.create_user('crafter')
        self.client.force_login(self.owner)
        self.card = WorkshopItem.objects.create(
            user=self.owner, item_id=_three_items_in_distinct_slots()[0], quantity=1)

    def post(self, address, form):
        original = QuerySet.get
        gone = []

        def read(query, *args, **kwargs):
            found = original(query, *args, **kwargs)
            if isinstance(found, WorkshopItem) and not gone:
                gone.append(found.pk)
                WorkshopItem.objects.filter(pk=found.pk).delete()
            return found

        with mock.patch.object(QuerySet, 'get', read):
            return self.client.post(address, form), gone

    def test_the_addition_makes_a_new_card_and_says_so(self):
        answer, gone = self.post('/workshop/add/', {'item_id': self.card.item_id, 'quantity': 3})
        self.assertEqual([self.card.pk], gone)
        self.assertEqual({'success': True, 'created': True, 'quantity': 3, 'workshop_count': 1},
                         answer.json())
        self.assertEqual([(self.card.item_id, 3)], list(
            WorkshopItem.objects.filter(user=self.owner).values_list('item_id', 'quantity')))

    def test_a_new_quantity_is_only_confirmed_on_a_card_still_there(self):
        address = '/workshop/setqty/%d/' % self.card.pk
        answer, _gone = self.post(address, {'quantity': 4})
        self.assertEqual(200, answer.status_code)
        self.assertEqual(4, WorkshopItem.objects.get(pk=self.card.pk).quantity)
        self.card.delete()
        self.assertEqual(404, self.client.post(address, {'quantity': 4}).status_code)
