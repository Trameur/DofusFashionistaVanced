"""A build added while one of its cards is crafted away still adds every copy, within the cap of a card."""
from collections import Counter
from unittest import mock

from django.contrib.auth.models import User
from django.db.models import QuerySet
from django.test import TestCase

from chardata.account_deletion_fixtures import a_build
from chardata.models import WorkshopItem
from chardata.workshop_view import CARD_TRIES, MAX_QUANTITY

RING, HAT = 31, 32


class BuildAddedWhileACardGoesTests(TestCase):

    def setUp(self):
        self.player = User.objects.create_user('crafter')
        self.client.force_login(self.player)
        self.address = '/workshop/addsolution/%d/' % a_build(self.player).pk

    def add(self, meanwhile, times=1):
        """What the answer says was added when meanwhile happens to the ring just after it is read."""
        original = QuerySet.get
        reads = []

        def read(query, *args, **kwargs):
            card = original(query, *args, **kwargs)
            if isinstance(card, WorkshopItem) and card.item_id == RING and len(reads) < times:
                reads.append(card.pk)
                meanwhile(WorkshopItem.objects.filter(pk=card.pk))
            return card

        with (mock.patch.object(QuerySet, 'get', read),
              mock.patch('chardata.workshop_view._solution_item_counts',
                         return_value=Counter({RING: 2, HAT: 1}))):
            answer = self.client.post(self.address, {'mode': 'increment'})
        self.assertEqual(200, answer.status_code)
        self.assertEqual(times, len(reads))
        return answer.json()['added']

    def cards(self, ring, hat):
        for item_id, quantity in ((RING, ring), (HAT, hat)):
            WorkshopItem.objects.create(user=self.player, item_id=item_id, quantity=quantity)

    def held(self):
        return dict(WorkshopItem.objects.filter(user=self.player).values_list('item_id', 'quantity'))

    def test_a_card_crafted_away_is_made_again(self):
        self.cards(5, 5)
        self.assertEqual(3, self.add(lambda ring: ring.delete()))
        self.assertEqual({RING: 2, HAT: 6}, self.held())

    def test_a_card_filled_meanwhile_stays_at_the_cap(self):
        self.cards(5, 5)
        self.assertEqual(2, self.add(lambda ring: ring.update(quantity=MAX_QUANTITY - 1)))
        self.assertEqual({RING: MAX_QUANTITY, HAT: 6}, self.held())

    def test_full_cards_add_nothing(self):
        self.cards(5, MAX_QUANTITY)
        self.assertEqual(0, self.add(lambda ring: ring.update(quantity=MAX_QUANTITY)))
        self.assertEqual({RING: MAX_QUANTITY, HAT: MAX_QUANTITY}, self.held())

    def test_a_card_gone_at_every_try_is_not_counted(self):
        self.cards(5, 5)

        def replaced(ring):
            ring.delete()
            WorkshopItem.objects.create(user=self.player, item_id=RING)

        self.assertEqual(1, self.add(replaced, times=CARD_TRIES))
        self.assertEqual({RING: 1, HAT: 6}, self.held())
