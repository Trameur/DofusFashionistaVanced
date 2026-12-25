# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The shared page of a build shows a roll changed in the inventory folder at once, not when its cached copy ends."""
import json
import pickle
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata.inventory_solver import get_inventory_stat_overrides
from chardata.models import Char, InventoryFolder, InventoryItem
from chardata.solution_view import shared_build_path
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure


class ASharedPageFollowsTheRollsOfTheFolderTests(TestCase):

    def test_the_vitality_moves_with_the_roll(self):
        cache.clear()
        owner = User.objects.create_user('rollowner', 'rollowner@example.test', 'pw')
        hat = next(item for item in get_structure('dofus3').get_unique_items_by_type_and_level('Hat', 200)
                   if not item.removed and item.ankama_id)
        folder = InventoryFolder.objects.create(user=owner, name='Stock', game_version='dofus3')
        owned = InventoryItem.objects.create(folder=folder, item_id=hat.id, custom_stats='{"vit": 100}')
        char = Char.objects.create(
            name='Rolls', char_name='Rolls', char_class='Iop', char_build='build', level=200, owner=owner,
            link_shared=True, game_version='dofus3', minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            inclusions=b'', exclusions=b'',
            options=pickle.dumps({'inventory_mode': 'mixed', 'inventory_folder': folder.id}),
            minimal_solution=pickle.dumps(ModelResultMinimal(
                {'hat': hat.id}, {'options': {}, 'char_level': 200, 'base_stats_by_attr': {}}, {})))

        def vitality():
            page = self.client.get(shared_build_path(char))
            return json.loads(page.context['stats_total_json'])['vit']

        def change_after_read(folder):
            rolls = get_inventory_stat_overrides(folder)
            owned.custom_stats = '{"vit": 110}'
            owned.save()
            return rolls

        with patch('chardata.inventory_solver.get_inventory_stat_overrides',
                   side_effect=change_after_read) as read:
            before = vitality()
        self.assertEqual(1, read.call_count)
        self.assertEqual(before + 10, vitality())
        owned.custom_stats = '{"vit": 117}'
        owned.save()
        self.assertEqual(before + 17, vitality())
