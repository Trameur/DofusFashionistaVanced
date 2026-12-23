# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll above what smithmagic reaches is refused by the inventory, and a roll already saved is kept."""
import json
import math

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.forgemagie_data import OVER_WEIGHT_CAP, get_fm_stat
from chardata.models import InventoryFolder, InventoryItem
from chardata.roll_limits import encyclopedia_ranges, smithmagic_limits
from fashionistapulp import dracorune_terms
from fashionistapulp.model import readable_runes
from fashionistapulp.structure import get_structure

VERSIONS = {'dofus3': '', 'touch': '/touch', 'retro': '/retro'}


def _over(version, key):
    return int(math.floor(OVER_WEIGHT_CAP / get_fm_stat(version, key)['density']))


class TheInventoryRefusesARollSmithmagicCannotReachTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('roller', 'roller@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _plain_item(self, structure):
        runes = readable_runes(structure.game_version)
        return next(item for item in structure.get_items_list()
                    if encyclopedia_ranges(structure, item).get('str', (0, 0))[1] > 0
                    and not (runes and dracorune_terms.is_eligible(item, structure, runes)))

    def _folder(self, version):
        return InventoryFolder.objects.create(user=self.owner, name=version, game_version=version)

    def test_the_highest_roll_is_the_listed_one_plus_the_over_of_the_version(self):
        for version, prefix in VERSIONS.items():
            with self.subTest(version=version):
                structure = get_structure(version)
                item = self._plain_item(structure)
                highest = encyclopedia_ranges(structure, item)['str'][1] + _over(version, 'str')
                folder = self._folder(version)
                url = prefix + '/inventory/add/'
                data = {'folder_id': folder.id, 'item_id': item.id}
                answer = self.client.post(url, dict(data, stats=json.dumps({'str': highest})))
                self.assertEqual(200, answer.status_code)
                answer = self.client.post(url, dict(data, stats=json.dumps({'str': highest + 1})))
                self.assertEqual(400, answer.status_code)
                self.assertEqual({'str': highest}, answer.json()['limits'])
                self.assertIn(str(highest), answer.json()['message'])
                self.assertEqual(1, folder.items.count())

    def test_a_refused_roll_leaves_no_new_folder(self):
        item = self._plain_item(get_structure('dofus3'))
        self.client.post('/inventory/add/', {
            'new_folder_name': 'mine', 'item_id': item.id, 'stats': '{"str": 99999}'})
        self.assertFalse(InventoryFolder.objects.exists())

    def test_a_roll_saved_before_is_kept_and_a_new_one_is_refused(self):
        item = self._plain_item(get_structure('dofus3'))
        row = InventoryItem.objects.create(
            folder=self._folder('dofus3'), item_id=item.id, custom_stats='{"str": 99999}')
        answer = self.client.post('/inventory/update/', {
            'id': row.id, 'stats': '{"str": 99999, "vit": 5}'})
        self.assertEqual(200, answer.status_code)
        answer = self.client.post('/inventory/update/', {'id': row.id, 'stats': '{"str": 99998}'})
        self.assertEqual(400, answer.status_code)
        row.refresh_from_db()
        self.assertEqual({'str': 99999, 'vit': 5}, json.loads(row.custom_stats))

    def test_the_editor_gets_the_listed_range_of_each_line(self):
        structure = get_structure('dofus3')
        item = self._plain_item(structure)
        row = InventoryItem.objects.create(folder=self._folder('dofus3'), item_id=item.id)
        lines = self.client.get('/inventory/').context['editor_data'][str(row.id)]['rows']
        shown = {line['key']: (line['low'], line['high']) for line in lines}
        self.assertEqual(encyclopedia_ranges(structure, item), shown)

    def test_a_dracorune_can_bring_a_line_the_item_is_not_listed_with(self):
        structure = get_structure('dofus3')
        runes = readable_runes('dofus3')
        if not runes:
            self.skipTest('no dracorune in this version')
        item = next(item for item in structure.get_items_list()
                    if dracorune_terms.is_eligible(item, structure, runes)
                    and encyclopedia_ranges(structure, item).get('str', (0, 0))[1] > 30
                    and 'int' not in encyclopedia_ranges(structure, item)
                    and 'firedam' not in encyclopedia_ranges(structure, item))
        limits = smithmagic_limits(structure, item, ['str', 'int'])
        self.assertEqual(limits['str'], limits['int'])
