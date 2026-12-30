# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build reads the inventory folder of its owner and its version, and the rolls typed on the build win over it."""
import datetime
import json
import pickle
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.utils import timezone

from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.encoded_char_id import encode_char_id
from chardata.inventory_solver import (get_effective_stat_overrides, get_inventory_mode,
                                       get_inventory_solver_settings)
from chardata.lock_forbid import get_stat_overrides, set_item_stat_override
from chardata.models import Char, InventoryFolder, InventoryItem
from chardata.options import get_options, set_setup_choices
from chardata.solution import get_solution
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
from fashionistapulp.modelresult import ModelResultMinimal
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
                mode, folder = get_inventory_solver_settings(self.char)
                self.assertEqual(('only', None), (mode, folder.id))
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


class ACopyKeepsTheRollsOfTheWornPiecesTests(_WithAFolder):

    def setUp(self):
        super().setUp()
        folder = self.folder(self.owner)
        self.own(folder, {'vit': 11})
        self.not_worn = next(item.id for item in get_structure('dofus3').get_unique_items_by_type_and_level('Ring', 100)
                             if item.id != LOCKER)
        InventoryItem.objects.create(folder=folder, item_id=self.not_worn, custom_stats='{"vit": 5}')
        self.use(folder)
        slot = next(slot for slot, type_name in SLOT_NAME_TO_TYPE.items() if type_name == get_structure(
            'dofus3').get_type_name_by_id(get_structure('dofus3').get_item_by_id(LOCKER).type))
        set_item_stat_override(self.char, self.not_worn, self.wis, 3)
        self.char.minimal_solution = pickle.dumps(ModelResultMinimal(
            {slot: LOCKER}, {'options': {}, 'char_level': 120, 'base_stats_by_attr': {}}, {}))
        self.char.link_shared = True
        self.char.save()
        self.vitality = get_solution(self.char).get_stats_total()['vit']

    def copy_by(self, user, path, **fields):
        before = set(Char.objects.values_list('pk', flat=True))
        if user is not None:
            self.client.force_login(user)
        self.assertEqual(302, self.client.post(path, fields).status_code)
        return Char.objects.exclude(pk__in=before).get()

    def test_another_player_a_guest_and_a_sibling_version_get_the_same_vitality(self):
        shared = encode_char_id(self.char.pk)
        for who, user, path, fields in (
                ('guest', None, '/duplicatesomeonesproject/%s/' % shared, {}),
                ('other player', self.other, '/duplicatesomeonesproject/%s/' % shared, {}),
                ('owner on the beta', self.owner, '/copytoversion/%d/' % self.char.pk, {'version': 'beta'}),
                ('owner', self.owner, '/duplicatemyproject/%d/' % self.char.pk, {})):
            with self.subTest(who=who):
                copy = self.copy_by(user, path, **fields)
                set_current_game_version(copy.game_version)
                self.assertEqual(self.vitality, get_solution(copy).get_stats_total()['vit'])

    def test_a_repaired_piece_keeps_its_folder_roll_on_the_copy(self):
        structure = get_structure('dofus3')
        hat = next(item for item in structure.get_unique_items_by_type_and_level('Hat', 120)
                   if not item.removed and structure.items_dict_ankama.get(item.ankama_id) is item)
        InventoryItem.objects.create(folder=InventoryFolder.objects.get(user=self.owner),
                                     item_id=hat.id, custom_stats='{"vit": 23}')
        minimal = read_char_blob(self.char.minimal_solution, None, 'minimal_solution')
        minimal.item_per_slot = {'hat': 987654321}
        self.char.minimal_solution = pickle.dumps(minimal)
        self.char.save()
        with patch('chardata.legacy_ids.ankama_id_of_legacy', return_value=hat.ankama_id):
            copy = self.copy_by(self.other, '/duplicatesomeonesproject/%s/' % encode_char_id(self.char.pk))
        self.assertEqual({self.vit: 23}, get_stat_overrides(copy)[hat.id])
        self.assertEqual(self.char.minimal_solution, Char.objects.get(pk=self.char.pk).minimal_solution)

    def test_the_rolls_of_the_pieces_left_in_the_folder_stay_there(self):
        copy = self.copy_by(self.other, '/duplicatesomeonesproject/%s/' % encode_char_id(self.char.pk))
        self.assertEqual({LOCKER: {self.vit: 11}, self.not_worn: {self.wis: 3}}, get_stat_overrides(copy))
