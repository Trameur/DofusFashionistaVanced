"""An addition refused by another request's card, gone before it can be read, is tried again a few times."""
from collections import Counter
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import QuerySet
from django.test import TestCase

from chardata import workshop_view
from chardata.account_deletion_fixtures import a_build
from chardata.models import WorkshopItem

ITEM = 31


class CardGoneBeforeItIsReadTests(TestCase):

    def setUp(self):
        self.player = User.objects.create_user('crafter')
        self.client.force_login(self.player)

    def post(self, address, form=None, refusals=1):
        original = QuerySet.create
        refused = []

        def create(query, **kwargs):
            if query.model is WorkshopItem and len(refused) < refusals:
                refused.append(kwargs['item_id'])
                original(query, **kwargs)
            return original(query, **kwargs)

        structure = SimpleNamespace(
            get_set_by_id=lambda _set_id: SimpleNamespace(items=[ITEM]),
            get_item_by_id=lambda item_id: SimpleNamespace(id=item_id))
        with (mock.patch.object(QuerySet, 'create', create),
              mock.patch.object(workshop_view, 'get_structure', return_value=structure),
              mock.patch.object(workshop_view, 'workshop_breakdown', return_value={'items': {ITEM: [1]}}),
              mock.patch.object(workshop_view, '_solution_item_counts', return_value=Counter({ITEM: 2}))):
            try:
                return self.client.post(address, form)
            finally:
                self.assertEqual(refusals, len(refused))

    def held(self):
        return list(WorkshopItem.objects.filter(user=self.player).values_list('item_id', 'quantity'))

    def test_one_item(self):
        answer = self.post('/workshop/add/', {'item_id': ITEM, 'quantity': 3})
        self.assertEqual({'success': True, 'created': True, 'quantity': 3, 'workshop_count': 1}, answer.json())
        self.assertEqual([(ITEM, 3)], self.held())

    def test_a_set(self):
        self.assertEqual(1, self.post('/workshop/addset/11/').json()['added'])
        self.assertEqual([(ITEM, 1)], self.held())

    def test_a_build_in_both_modes(self):
        address = '/workshop/addsolution/%d/' % a_build(self.player).pk
        for mode in ('increment', 'missing'):
            with self.subTest(mode=mode):
                WorkshopItem.objects.all().delete()
                self.assertEqual(2, self.post(address, {'mode': mode}).json()['added'])
                self.assertEqual([(ITEM, 2)], self.held())

    def test_a_card_gone_at_every_try_is_not_said_to_be_added(self):
        WorkshopItem.objects.create(user=self.player, item_id=ITEM)
        original = QuerySet.get

        def read(query, *args, **kwargs):
            card = original(query, *args, **kwargs)
            if isinstance(card, WorkshopItem):
                WorkshopItem.objects.filter(pk=card.pk).delete()
                WorkshopItem.objects.create(user=self.player, item_id=ITEM)
            return card

        with mock.patch.object(QuerySet, 'get', read):
            answer = self.post('/workshop/add/', {'item_id': ITEM, 'quantity': 3}, refusals=0)
        self.assertEqual(404, answer.status_code)
        self.assertEqual([(ITEM, 1)], self.held())

    def test_a_card_refused_every_time_stays_an_error(self):
        with self.assertRaises(IntegrityError):
            self.post('/workshop/add/', {'item_id': ITEM}, refusals=workshop_view.CARD_TRIES)
