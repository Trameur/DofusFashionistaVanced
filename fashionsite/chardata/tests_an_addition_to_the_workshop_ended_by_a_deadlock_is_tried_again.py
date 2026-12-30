"""An addition MySQL ends on a deadlock is sent again a few times, unless a transaction around it was lost with it."""
from collections import Counter
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.db import OperationalError, transaction
from django.db.models import QuerySet
from django.test import TransactionTestCase

from chardata import workshop_view
from chardata.account_deletion_fixtures import a_build
from chardata.models import WorkshopItem

ITEM = 31
OTHER_ITEM = 32
LOCK_WAIT_TIMEOUT = 1205


class AdditionEndedByADeadlockTests(TransactionTestCase):

    def setUp(self):
        self.player = User.objects.create_user('crafter')
        self.client.force_login(self.player)

    def post(self, address, form=None, failures=1, code=workshop_view.MYSQL_DEADLOCK, inserts=None):
        """The answer when the first insertions of the item fail; inserts is how many it sends in all."""
        original = QuerySet.create
        sent = []

        def create(query, **kwargs):
            if query.model is WorkshopItem and kwargs['item_id'] == ITEM:
                sent.append(ITEM)
                if len(sent) <= failures:
                    raise OperationalError(code, 'refused')
            return original(query, **kwargs)

        structure = SimpleNamespace(
            get_set_by_id=lambda _set_id: SimpleNamespace(items=[OTHER_ITEM, ITEM]),
            get_item_by_id=lambda item_id: SimpleNamespace(id=item_id))
        with (mock.patch.object(QuerySet, 'create', create),
              mock.patch.object(workshop_view, 'get_structure', return_value=structure),
              mock.patch.object(workshop_view, 'workshop_breakdown',
                                return_value={'items': {OTHER_ITEM: [1], ITEM: [1]}}),
              mock.patch.object(workshop_view, '_solution_item_counts',
                                return_value=Counter({OTHER_ITEM: 1, ITEM: 2}))):
            try:
                return self.client.post(address, form)
            finally:
                self.assertEqual(inserts or failures + 1, len(sent))

    def held(self):
        return dict(WorkshopItem.objects.filter(user=self.player).values_list('item_id', 'quantity'))

    def test_one_item(self):
        answer = self.post('/workshop/add/', {'item_id': ITEM, 'quantity': 3})
        self.assertEqual({'success': True, 'created': True, 'quantity': 3, 'workshop_count': 1}, answer.json())
        self.assertEqual({ITEM: 3}, self.held())

    def test_a_set(self):
        self.assertEqual(2, self.post('/workshop/addset/11/').json()['added'])
        self.assertEqual({OTHER_ITEM: 1, ITEM: 1}, self.held())

    def test_a_build_in_both_modes(self):
        address = '/workshop/addsolution/%d/' % a_build(self.player).pk
        for mode in ('increment', 'missing'):
            with self.subTest(mode=mode):
                WorkshopItem.objects.all().delete()
                self.assertEqual(3, self.post(address, {'mode': mode}).json()['added'])
                self.assertEqual({OTHER_ITEM: 1, ITEM: 2}, self.held())

    def test_a_deadlock_at_every_try_stays_an_error(self):
        with self.assertRaises(OperationalError):
            self.post('/workshop/add/', {'item_id': ITEM}, failures=workshop_view.CARD_TRIES,
                      inserts=workshop_view.CARD_TRIES)
        self.assertEqual({}, self.held())

    def test_another_database_error_is_not_tried_again(self):
        with self.assertRaises(OperationalError):
            self.post('/workshop/add/', {'item_id': ITEM}, code=LOCK_WAIT_TIMEOUT, inserts=1)

    def test_a_deadlock_inside_an_open_transaction_is_not_tried_again(self):
        with self.assertRaises(OperationalError), transaction.atomic():
            self.post('/workshop/add/', {'item_id': ITEM}, inserts=1)
