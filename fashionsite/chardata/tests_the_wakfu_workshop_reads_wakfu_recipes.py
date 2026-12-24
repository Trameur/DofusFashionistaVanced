# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu workshop adds up the recipes of Wakfu."""

import contextlib

from chardata import wakfu_encyclopedia_data
from chardata.models import WorkshopItem, WorkshopStock
from chardata.solution import set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.structure import get_structure

GOBBOOTS, GOBBALL_SET, GOBBALL_WOOL = 2023, 41, 20605


class WakfuWorkshopTests(ResultPageCase):
    def add(self, item, prefix='/wakfu'):
        return self.client.post(prefix + '/workshop/add/', {'item_id': item})

    def needs(self):
        answer = self.client.get('/wakfu/workshop/ingredients/').json()
        return {one['ankama_id']: one['quantity'] for one in answer['ingredients']}

    def test_an_item_gives_the_ingredients_of_its_recipe_and_its_job(self):
        self.assertEqual(200, self.add(GOBBOOTS).status_code)
        self.assertEqual({20595: 1, GOBBALL_WOOL: 4, 2248: 2}, self.needs())
        page = self.text('/wakfu/workshop/')
        self.assertIn('Gobboots', page)
        self.assertIn('/wakfu/encyclopedia/item/equipment/%d-' % GOBBOOTS, page)
        self.assertIn('Gobball Set', page)
        self.assertNotIn('/wakfu/encyclopedia/set/', page)
        self.assertNotIn('/wakfu/encyclopedia/resource/', page)
        self.assertNotIn('Gelano', page)
        self.assertIn('ws-craft-job', page)

    def test_a_piece_without_a_recipe_is_said_not_to_be_craftable(self):
        with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
            pet = conn.execute(
                'SELECT id FROM items WHERE removed = 0 AND id NOT IN'
                ' (SELECT item FROM item_recipes) ORDER BY id LIMIT 1').fetchone()[0]
        self.add(pet)
        page = self.text('/wakfu/workshop/')
        self.assertIn('this piece cannot be crafted', page)
        self.assertNotIn('ws-card-bulk', page)
        self.add(GOBBOOTS)
        self.assertEqual(1, self.text('/wakfu/workshop/').count('ws-card-bulk'))

    def test_an_id_dofus_and_wakfu_share_is_read_in_the_game_of_the_page(self):
        dofus, wakfu = get_structure('dofus3'), get_structure('wakfu')
        shared = next(item for item in wakfu.get_available_items_list()
                      if item.id in dofus.items_dict
                      and dofus.items_dict[item.id].name != item.name)
        for prefix, structure, other in (('', dofus, wakfu), ('/wakfu', wakfu, dofus)):
            self.assertEqual(200, self.add(shared.id, prefix).status_code)
            names = {one['name'] for one in self.items(prefix)}
            self.assertEqual({structure.get_item_by_id(shared.id).name}, names)
            self.assertNotIn(other.get_item_by_id(shared.id).name, names)

    def items(self, prefix):
        answer = self.client.get(prefix + '/workshop/')
        return answer.context['workshop_items']

    def test_a_build_then_a_set_fill_the_workshop(self):
        added = self.client.post('/wakfu/workshop/addsolution/%d/' % self.char.id)
        self.assertEqual(len(self.stored.item_per_slot), added.json()['added'])
        self.client.post('/wakfu/workshop/clear/')
        added = self.client.post('/wakfu/workshop/addset/%d/' % GOBBALL_SET).json()
        self.assertGreater(added['craftable'], 3)
        self.assertEqual(added['craftable'], WorkshopItem.objects.filter(
            user=self.owner, game_version='wakfu').count())

    def test_the_page_of_a_build_lists_what_its_pieces_cost(self):
        self.stored.item_per_slot = {'LEGS': GOBBOOTS}
        set_minimal_solution(self.char, self.stored)
        answer = self.client.get('/wakfu/workshop/solutioningredients/%d/' % self.char.id).json()
        self.assertEqual({20595, GOBBALL_WOOL, 2248},
                         {one['ankama_id'] for one in answer['ingredients']})

    def test_the_stock_pays_for_a_craft(self):
        self.add(GOBBOOTS)
        updates = [{'ingredient_ankama_id': ident, 'subtype': 'resources', 'owned': count}
                   for ident, count in ((20595, 1), (GOBBALL_WOOL, 6), (2248, 2))]
        saved = self.client.post('/wakfu/workshop/stock/', {'updates': updates},
                                 content_type='application/json')
        self.assertEqual(200, saved.status_code)
        card = WorkshopItem.objects.get(user=self.owner)
        crafted = self.client.post('/wakfu/workshop/craft/%d/' % card.id).json()
        self.assertTrue(crafted['removed'])
        self.assertEqual({GOBBALL_WOOL: 2}, {
            row.ingredient_ankama_id: row.owned for row in WorkshopStock.objects.all()})

    def test_a_resource_names_the_monsters_that_drop_it(self):
        key = '%d:resources' % GOBBALL_WOOL
        answer = self.client.get('/wakfu/workshop/sources/?keys=' + key).json()
        monsters = answer['sources'][key]['monsters']
        self.assertEqual(3, len(monsters))
        self.assertEqual(100, monsters[0]['rate'])

    def test_the_search_offers_items_with_a_recipe_only(self):
        found = self.client.get('/wakfu/workshop/items/?q=gobboots').json()['items']
        self.assertIn(GOBBOOTS, [one['id'] for one in found])
        everything = self.client.get('/wakfu/inventory/items/?q=gobb').json()['items']
        craftable = self.client.get('/wakfu/workshop/items/?q=gobb').json()['items']
        self.assertTrue(all(one['image_url'] and one['name'] for one in everything))
        self.assertTrue(craftable)

    def test_an_item_page_adds_the_item_and_its_set(self):
        page = self.text('/wakfu/encyclopedia/item/equipment/%d-gobboots/' % GOBBOOTS)
        self.assertIn('action="/wakfu/workshop/add/"', page)
        self.assertIn('action="/wakfu/workshop/addset/%d/"' % GOBBALL_SET, page)
        self.client.logout()
        page = self.text('/wakfu/encyclopedia/item/equipment/%d-gobboots/' % GOBBOOTS)
        self.assertNotIn('/workshop/add/"', page)

    def test_the_workshop_answers_404_with_the_flag_off(self):
        with wakfu_flag(False):
            self.assertEqual(404, self.client.get('/wakfu/workshop/').status_code)
