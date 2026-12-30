import json
import pickle
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from chardata import item_exchange
from chardata.dracorune_fixtures import piece
from chardata.models import InventoryFolder, InventoryItem
from chardata.tests_a_touch_weapon_that_cannot_crit_is_rated_on_its_normal_hit import _weapon
from chardata.tests_the_swap_list_ranks_the_best_dracorune_copy_that_scores_higher import a_char
from fashionistapulp.structure import get_structure, set_current_game_version


class ExchangePickerTests(TestCase):

    def setUp(self):
        set_current_game_version('beta')
        self.addCleanup(set_current_game_version, 'dofus3')
        cache.clear()
        self.addCleanup(cache.clear)
        owner = get_user_model().objects.create_user('cedar', password='workshop')
        self.client.force_login(owner)
        self.char = a_char(owner, {'vit': 1})
        self.folder = InventoryFolder.objects.create(user=owner, game_version='beta', name='Stock')
        self.char.options = pickle.dumps({'inventory_mode': 'mixed', 'inventory_folder': self.folder.pk})
        self.char.save(update_fields=['options'])
        self.structure = get_structure('beta')

    def catalogue(self, *pieces):
        for number, item in enumerate(pieces, 910020):
            item.id = number
            item.name = item.or_name = 'Cedar piece %s' % number
            item.localized_names = {language: item.name for language in item.localized_names}
        items = patch.dict(self.structure.items_dict, {one.id: one for one in pieces})
        listing = patch.object(self.structure, 'get_unique_items_by_type_and_level',
                               return_value=list(pieces))
        for change in (items, listing):
            change.start()
            self.addCleanup(change.stop)

    def owned(self, ident, **rolls):
        return InventoryItem.objects.create(folder=self.folder, item_id=ident,
                                            custom_stats=json.dumps(rolls))

    def post(self, route, slot, **fields):
        return self.client.post('/beta/%s/%d/' % (route, self.char.pk),
                                {'slot': slot, **fields})

    def listed(self, slot, route='itemexchange', **fields):
        answer = self.post(route, slot, **fields)
        self.assertEqual(200, answer.status_code)
        return answer.json()

    def test_the_owned_filter_accepts_the_current_number_of_an_old_inventory_entry(self):
        owned, other = piece('Ring', {'vit': 20}), piece('Ring', {'vit': 30}, number=1)
        self.catalogue(owned, other)
        old = 910019
        self.owned(old)
        with patch.dict(self.structure.legacy_item_ids, {old: owned.id}):
            for route in ('itemadd', 'itemexchange'):
                with self.subTest(route=route):
                    answer = self.listed('ring1', route, inventory_only='true')
                    self.assertEqual([owned.id], [item['id'] for item in answer['items']])
                    self.assertTrue(answer['items'][0]['owned'])

    def test_hits_order_follows_the_displayed_rate_when_an_inventory_roll_changes(self):
        first, second = piece('Weapon', {'str': 20}), piece('Weapon', {'str': 10}, number=1)
        self.catalogue(first, second)
        roll = self.owned(first.id, str=20)
        weapon = _weapon(0)
        with patch.object(self.structure, 'get_weapon_for_item', return_value=None), \
                patch.object(item_exchange, '_weapon_of', return_value=weapon):
            before = self.listed('weapon', order_by_stat='false')
            InventoryItem.objects.filter(pk=roll.pk).update(custom_stats='{"str": 0}')
            after = self.listed('weapon', order_by_stat='false')
        self.assertEqual([first.id, second.id], [item['id'] for item in before['items']])
        self.assertEqual([second.id, first.id], [item['id'] for item in after['items']])
        ratings = after['weapon_info']
        self.assertEqual((11, 10), (ratings[str(second.id)]['rating'], ratings[str(first.id)]['rating']))

    def test_filters_use_the_rolls_on_the_cards_before_paging_and_after_a_roll_changes(self):
        high, low = piece('Hat', {'vit': 120}), piece('Hat', {'vit': 80}, number=1)
        self.catalogue(high, low)
        first = self.owned(high.id, vit=80)
        second = self.owned(low.id, vit=110)
        fields = {'stat_filters_json': '[{"key":"vit","min":90}]'}
        for route in ('itemadd', 'itemexchange'):
            with self.subTest(route=route):
                answer = self.listed('hat', route, **fields)
                self.assertEqual([(low.id, 110)],
                                 [(item['id'], item['stats']['vit']) for item in answer['items']])
                self.assertEqual(1, answer['max_page'])
        InventoryItem.objects.filter(pk__in=[first.pk, second.pk]).update(custom_stats='{"vit": 80}')
        for route in ('itemadd', 'itemexchange'):
            with self.subTest(route=route):
                answer = self.listed('hat', route, **fields)
                self.assertEqual(([], 0), (answer['items'], answer['max_page']))

    def test_a_filter_keeps_only_the_either_or_pieces_whose_card_meets_it(self):
        entry, first, second = (piece('Hat', {}), piece('Hat', {'vit': 40}, number=1),
                                piece('Hat', {'wis': 40}, number=2))
        self.catalogue(entry, first, second)
        self.structure.get_unique_items_by_type_and_level.return_value = [entry]
        self.owned(first.id, vit=10)
        self.owned(second.id, wis=60)
        with patch.dict(self.structure.or_items, {entry.name: [first, second]}):
            for route in ('itemadd', 'itemexchange'):
                for filters, kept in (([], [first.id, second.id]),
                                      ([{'key': 'wis', 'min': 50}], [second.id]),
                                      ([{'key': 'vit', 'min': 20}], [])):
                    with self.subTest(route=route, filters=filters):
                        answer = self.listed('hat', route, inventory_only='true',
                                             stat_filters_json=json.dumps(filters))
                        self.assertEqual(kept, sorted(item['id'] for item in answer['items']))

    def test_a_build_without_a_result_lists_weapons_and_refuses_an_edit(self):
        hat = piece('Hat', {'vit': 10})
        weapon = piece('Weapon', {'str': 10})
        self.catalogue(weapon)
        with patch.dict(self.structure.items_dict, {910021: hat}):
            hat.id = 910021
            self.char.minimal_solution = b''
            self.char.save(update_fields=['minimal_solution'])
            for order in ('true', 'false'):
                self.assertEqual([weapon.id], [item['id'] for item in self.listed(
                    'weapon', order_by_stat=order)['items']])
            self.assertEqual(400, self.post('exchange', 'hat', itemName=hat.id).status_code)
            self.assertEqual(400, self.post('remove', 'hat').status_code)
        self.char.refresh_from_db()
        self.assertFalse(self.char.minimal_solution)
