from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import WorkshopItem, WorkshopStock, WorkshopUndo
from fashionistapulp.structure import set_current_game_version


class WorkshopVersionTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        owner = User.objects.create_user('crafter')
        self.client.force_login(owner)
        self.card = WorkshopItem.objects.create(
            user=owner, game_version='dofus3', item_id=17, quantity=3)
        self.stock = WorkshopStock.objects.create(
            user=owner, game_version='dofus3', ingredient_ankama_id=23,
            ingredient_subtype='resources', owned=4)
        self.token = WorkshopUndo.objects.create(
            user=owner, game_version='dofus3', workshop_item_id=self.card.pk,
            item_id=self.card.item_id,
            stock_deltas=[{'ankama_id': 23, 'subtype': 'resources', 'per_unit': 2}])

    def check_refused(self, action, **fields):
        path = '/retro/workshop/%s/%d/' % (action, self.card.pk)
        self.assertEqual(404, self.client.post(path, fields).status_code)
        self.card.refresh_from_db()
        self.stock.refresh_from_db()
        self.assertEqual(3, self.card.quantity)
        self.assertEqual(4, self.stock.owned)
        self.assertTrue(WorkshopUndo.objects.filter(pk=self.token.pk).exists())

    def test_quantity_stays_with_its_version(self):
        self.check_refused('setqty', quantity=5)

    def test_removal_leaves_the_card_and_its_undo_token(self):
        self.check_refused('remove')

    def test_undo_leaves_the_stock_and_the_token(self):
        self.check_refused('uncraft')
