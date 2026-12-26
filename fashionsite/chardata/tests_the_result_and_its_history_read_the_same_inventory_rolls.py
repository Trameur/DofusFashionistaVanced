# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import pickle
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata import inventory_solver
from chardata.models import Char, InventoryFolder, InventoryItem, SolutionGeneration
from chardata.tests_the_solution_page_builds_the_solution_once import _a_solution
from fashionistapulp.structure import get_structure, set_current_game_version


class TheResultAndItsHistoryReadTheSameInventoryRollsTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        owner = User.objects.create_user('plum', 'plum@example.test', 'pw')
        self.client.force_login(owner)
        folder = InventoryFolder.objects.create(user=owner, name='Linen', game_version='dofus3')
        blob = _a_solution()
        minimal = pickle.loads(blob)
        self.hat = minimal.item_per_slot['hat']
        self.vit = get_structure('dofus3').get_stat_by_key('vit').id
        self.item = InventoryItem.objects.create(folder=folder, item_id=self.hat, custom_stats='{"vit": 100}')
        self.char = Char.objects.create(
            name='Bramble', char_name='Plum', char_class='Iop', char_build='Str', level=200, owner=owner,
            link_shared=False, game_version='dofus3', minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            inclusions=b'', exclusions=b'', minimal_solution=blob,
            options=pickle.dumps({'inventory_mode': 'mixed', 'inventory_folder': folder.id}))
        for slot in (None, 'amulet', 'cloak'):
            if slot:
                del minimal.item_per_slot[slot]
            self.past = SolutionGeneration.objects.create(
                char=self.char, game_version='dofus3', minimal_solution=pickle.dumps(minimal))

    def read_page(self, path, owned_ids=False):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(path)
        self.assertEqual(200, response.status_code)
        for model, count in ((InventoryFolder, 1), (InventoryItem, 1 + int(owned_ids))):
            table = 'FROM ' + connection.ops.quote_name(model._meta.db_table)
            self.assertEqual(count, sum(table in q['sql'] for q in queries), table)
        return response

    def test_the_owner_sees_a_changed_roll_on_the_next_request(self):
        path = '/solution/%d/' % self.char.pk
        before = self.client.get(path)
        original = inventory_solver.get_inventory_stat_overrides

        def change_after_read(folder):
            rolls = original(folder)
            self.item.custom_stats = '{"vit": 117}'
            self.item.save()
            return rolls

        with patch.object(inventory_solver, 'get_inventory_stat_overrides', side_effect=change_after_read) as read:
            during = self.read_page(path, owned_ids=True)
        self.assertEqual(1, read.call_count)
        for field in ('stats_total_json', 'share_text', 'stat_overrides_json', 'generation_history'):
            self.assertEqual(before.context[field], during.context[field])
        self.assertEqual(3, len(during.context['generation_history']))
        self.assertFalse(any(row['is_broken'] for row in during.context['generation_history']))
        self.assertContains(during, '+100 Vitality')
        after = self.client.get(path)
        self.assertContains(after, '+117 Vitality')
        self.assertEqual(json.loads(before.context['stats_total_json'])['vit'] + 17,
                         json.loads(after.context['stats_total_json'])['vit'])
        self.assertEqual(117, json.loads(after.context['stat_overrides_json'])[str(self.hat)][str(self.vit)])

    def test_a_past_set_and_its_score_each_read_the_folder_once(self):
        for route in ('solutiongeneration', 'generationscore'):
            path = '/%s/%d/%d/' % (route, self.char.pk, self.past.pk)
            with patch.object(inventory_solver, 'get_inventory_stat_overrides',
                              wraps=inventory_solver.get_inventory_stat_overrides) as read:
                self.read_page(path, owned_ids=route == 'solutiongeneration')
            self.assertEqual(1, read.call_count)

    def test_the_inventory_only_restriction_uses_the_same_rows_and_each_reader_has_its_own_rolls(self):
        self.char.options = pickle.dumps({'inventory_mode': 'only', 'inventory_folder': self.item.folder_id})
        with self.assertNumQueries(2):
            inventory_solver.read_solution_rolls(self.char)
            first = inventory_solver.get_effective_stat_overrides(self.char)
            first[self.hat][self.vit] = 0
            self.assertEqual(100, inventory_solver.get_effective_stat_overrides(self.char)[self.hat][self.vit])
            mode, folder = inventory_solver.get_inventory_solver_settings(self.char)
            self.assertEqual('only', mode)
            self.assertNotIn(self.hat, inventory_solver.apply_inventory_restriction(self.char, [], folder))
            inventory_solver.rings_by_copies(self.char, folder)
        self.char.options = pickle.dumps({'inventory_mode': 'all'})
        with self.assertNumQueries(0):
            inventory_solver.read_solution_rolls(self.char)
            self.assertEqual({}, inventory_solver.get_effective_stat_overrides(self.char))
