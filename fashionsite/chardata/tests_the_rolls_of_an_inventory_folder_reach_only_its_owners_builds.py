# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build reads the inventory folder of its owner and its version, and the rolls typed on the build win over it."""
import datetime
import json

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.utils import timezone

from chardata.coaching_view import create_build
from chardata.inventory_solver import (get_effective_stat_overrides, get_inventory_mode,
                                       get_inventory_solver_settings)
from chardata.lock_forbid import set_item_stat_override
from chardata.models import InventoryFolder, InventoryItem
from chardata.options import get_options, set_setup_choices
from fashionistapulp.structure import get_structure, set_current_game_version

LOCKER = 12623


class _WithAFolder(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('rollowner', 'rollowner@example.test', 'pw')
        self.other = User.objects.create_user('rollother', 'rollother@example.test', 'pw')
        request = RequestFactory().get('/')
        request.user = self.owner
        request.game_version = 'dofus3'
        self.char = create_build(request, 'Feca', 120, {'cha'}, 'dofus3')
        structure = get_structure('dofus3')
        self.vit = structure.get_stat_by_key('vit').id
        self.wis = structure.get_stat_by_key('wis').id

    def folder(self, user, version='dofus3'):
        return InventoryFolder.objects.create(user=user, name='Stock', game_version=version)

    def own(self, folder, rolls, days_ago=0):
        row = InventoryItem.objects.create(folder=folder, item_id=LOCKER,
                                           custom_stats=json.dumps(rolls))
        InventoryItem.objects.filter(pk=row.pk).update(
            added_time=timezone.now() - datetime.timedelta(days=days_ago))

    def use(self, folder, mode='mixed'):
        set_setup_choices(self.char, {'inventory_mode': mode, 'inventory_folder': folder.id})


class ABuildReadsItsOwnersFolderTests(_WithAFolder):

    def test_the_folder_of_the_owner_gives_its_rolls(self):
        folder = self.folder(self.owner)
        self.own(folder, {'vit': 11})
        self.use(folder)
        self.assertEqual({self.vit: 11}, get_effective_stat_overrides(self.char)[LOCKER])

    def test_the_folder_of_another_account_or_version_gives_nothing(self):
        for user, version in ((self.other, 'dofus3'), (self.owner, 'retro')):
            with self.subTest(user=user.username, version=version):
                folder = self.folder(user, version)
                self.own(folder, {'vit': 11})
                self.use(folder, 'only')
                self.assertEqual(('all', None), get_inventory_solver_settings(self.char))
                self.assertEqual({}, get_effective_stat_overrides(self.char))

    def test_the_options_page_stores_the_folder_of_its_owner_only(self):
        self.client.force_login(self.owner)
        for user, kept in ((self.other, None), (self.owner, 'own')):
            folder = self.folder(user)
            self.client.post('/optionspost/%d/' % self.char.id,
                             {'inventory_mode': 'mixed', 'inventory_folder': folder.id})
            self.char.refresh_from_db()
            self.assertEqual(folder.id if kept else None,
                             get_options(self.char).get('inventory_folder'))

    def test_an_old_build_with_a_folder_and_no_mode_wears_that_folder_only(self):
        self.assertEqual('only', get_inventory_mode({'inventory_folder': 4}))


class TheRightRollsWinTests(_WithAFolder):

    def test_the_last_copy_added_gives_its_rolls(self):
        folder = self.folder(self.owner)
        self.own(folder, {'vit': 20}, days_ago=0)
        self.own(folder, {'vit': 10}, days_ago=3)
        self.use(folder)
        self.assertEqual({self.vit: 20}, get_effective_stat_overrides(self.char)[LOCKER])

    def test_a_roll_typed_on_the_build_wins_and_leaves_the_others(self):
        folder = self.folder(self.owner)
        self.own(folder, {'vit': 20, 'wis': 8})
        self.use(folder)
        set_item_stat_override(self.char, LOCKER, self.vit, 33)
        self.assertEqual({self.vit: 33, self.wis: 8},
                         get_effective_stat_overrides(self.char)[LOCKER])
