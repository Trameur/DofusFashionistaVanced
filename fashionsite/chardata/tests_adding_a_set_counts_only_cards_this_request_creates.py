from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import workshop_view
from chardata.models import WorkshopItem


class ConcurrentWorkshopSetTests(TestCase):

    def test_a_card_added_after_the_first_read_keeps_its_quantity(self):
        player = User.objects.create_user('set-crafter')
        self.client.force_login(player)
        structure = SimpleNamespace(
            get_set_by_id=lambda _set_id: SimpleNamespace(items=[31, 32]),
            get_item_by_id=lambda item_id: SimpleNamespace(id=item_id))

        def count_after_another_add(user, game_version):
            WorkshopItem.objects.create(user=user, game_version=game_version, item_id=31, quantity=4)
            return 1

        with (patch.object(workshop_view, 'get_structure', return_value=structure),
              patch.object(workshop_view, 'workshop_breakdown',
                           return_value={'items': {31: [1], 32: [1]}}),
              patch.object(workshop_view, '_card_count', side_effect=count_after_another_add)):
            response = self.client.post('/workshop/addset/11/')

        self.assertEqual(200, response.status_code)
        self.assertEqual({'success': True, 'craftable': 2, 'added': 1}, response.json())
        self.assertEqual({31: 4, 32: 1}, dict(WorkshopItem.objects.filter(user=player)
                                            .values_list('item_id', 'quantity')))
