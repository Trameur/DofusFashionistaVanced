# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A gallery card and the gallery filters read again the builds of a player who changed an inventory, and only those."""
import json
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import shared_builds_view
from chardata.inventory_changes import last_changes
from chardata.models import Char, InventoryFolder, InventoryItem, RateCounter
from chardata.rate_limit import STALE_AFTER, note_hit
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure


class TheGalleryFollowsTheRollsTests(TestCase):

    def setUp(self):
        for name in ('default', 'fights', 'best_turn'):
            caches[name].clear()
        self.hat = next(item for item in get_structure('dofus3').get_unique_items_by_type_and_level('Hat', 200)
                        if not item.removed and item.ankama_id
                        and any(stat == get_structure('dofus3').get_stat_by_key('vit').id
                                and value > 100 for stat, value in item.stats))
        self.owner = User.objects.create_user('rollowner', 'rollowner@example.test', 'pw')
        self.other = User.objects.create_user('rollother', 'rollother@example.test', 'pw')
        self.folder, self.owned, self.char = self.wear(self.owner, 'Rolls')
        _folder, _owned, self.neighbour = self.wear(self.other, 'Neighbour')
        self.client.force_login(self.owner)

    def wear(self, owner, name):
        folder = InventoryFolder.objects.create(user=owner, name='Stock', game_version='dofus3')
        owned = InventoryItem.objects.create(folder=folder, item_id=self.hat.id, custom_stats='{"vit": 100}')
        return folder, owned, Char.objects.create(
            name=name, char_name=name, char_class='Iop', char_build='build', level=200, owner=owner,
            link_shared=True, game_version='dofus3', minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            inclusions=b'', exclusions=b'',
            options=pickle.dumps({'inventory_mode': 'mixed', 'inventory_folder': folder.id}),
            minimal_solution=pickle.dumps(ModelResultMinimal(
                {'hat': self.hat.id}, {'options': {}, 'char_level': 200, 'base_stats_by_attr': {}}, {})))

    def vitality(self, query=''):
        builds = self.client.get('/sharedbuilds/' + query).context['builds']
        return {build['char'].name: chip['value'] for build in builds
                for chip in build['compact_stats'] if chip['key'] == 'vit'}

    def test_the_card_moves_with_each_change_of_the_folder(self):
        before = self.vitality()
        self.client.post('/inventory/update/', {'id': self.owned.id, 'stats': json.dumps({'vit': 90})})
        after = self.vitality()
        self.assertEqual(before['Rolls'] - 10, after['Rolls'])
        self.assertEqual(before['Neighbour'], after['Neighbour'])
        self.client.post('/inventory/update/', {'id': self.owned.id, 'stats': json.dumps({'vit': 80})})
        self.assertEqual(before['Rolls'] - 20, self.vitality()['Rolls'])
        self.client.post('/inventory/add/', {
            'folder_id': self.folder.id, 'item_id': self.hat.id, 'stats': json.dumps({'vit': 70})})
        self.assertEqual(before['Rolls'] - 30, self.vitality()['Rolls'])
        self.client.post('/inventory/remove/', {
            'id': self.folder.items.order_by('-id').first().id})
        self.assertEqual(before['Rolls'] - 20, self.vitality()['Rolls'])
        self.client.post('/inventory/folder/delete/', {'folder_id': self.folder.id})
        self.assertGreater(self.vitality()['Rolls'], before['Rolls'])

    def test_only_the_builds_of_that_player_are_opened_again(self):
        opened = []
        real = shared_builds_view._open_build

        def open_build(char, card=True, page=None):
            opened.append((char.name, card))
            return real(char, card, page)

        with mock.patch.object(shared_builds_view, '_open_build', open_build):
            for query in ('', '?hide_invalid=1'):
                self.vitality(query)
            opened.clear()
            for query in ('', '?hide_invalid=1'):
                self.vitality(query)
            self.assertEqual([], opened)
            self.client.post('/inventory/update/', {'id': self.owned.id, 'stats': json.dumps({'vit': 90})})
            self.vitality('?hide_invalid=1')
            self.assertEqual([('Rolls', False), ('Rolls', True)], opened)
            self.vitality('?hide_invalid=1')
            self.vitality()
            self.assertEqual(2, len(opened))

    def test_the_moment_of_the_change_is_read_once_a_page(self):
        for _copy in range(3):
            Char.objects.create(**{
                field.name: getattr(self.char, field.name) for field in Char._meta.concrete_fields
                if field.name != 'id'})
        for path in ('/sharedbuilds/', '/sharedbuilds/?hide_invalid=1', '/loadprojects/'):
            with self.subTest(path=path), CaptureQueriesContext(connection) as queries:
                self.assertEqual(200, self.client.get(path).status_code)
                self.assertEqual(1, sum('inventory-changed:' in query['sql'] for query in queries))

    def test_what_was_read_before_a_change_never_comes_back(self):
        self.vitality('?hide_invalid=1')
        self.client.post('/inventory/update/', {'id': self.owned.id, 'stats': json.dumps({'vit': 90})})
        self.neighbour.save()
        self.assertEqual({'Neighbour'}, set(self.vitality('?hide_invalid=1&search=Neighbour')))
        RateCounter.objects.update(window_start=timezone.now() - 2 * STALE_AFTER)
        with self.captureOnCommitCallbacks(execute=True):
            note_hit('another key', 60)
        self.assertFalse(last_changes('dofus3'))
        caches['default'].clear()
        opened = []
        real = shared_builds_view._open_build

        def open_build(char, card=True, page=None):
            opened.append((char.name, card))
            return real(char, card, page)

        with mock.patch.object(shared_builds_view, '_open_build', open_build):
            self.vitality('?hide_invalid=1')
        self.assertIn(('Rolls', False), opened)

    def test_a_build_without_a_saving_date_follows_too(self):
        Char.objects.filter(pk=self.char.pk).update(modified_time=None)
        before = self.vitality()['Rolls']
        self.client.post('/inventory/update/', {'id': self.owned.id, 'stats': json.dumps({'vit': 90})})
        self.assertEqual(before - 10, self.vitality()['Rolls'])
