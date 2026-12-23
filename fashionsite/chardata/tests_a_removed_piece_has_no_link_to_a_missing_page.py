# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import html
import pickle
import re
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata.models import Char, CharBaseStats, ItemPopularity, WorkshopItem
from chardata.solution import set_minimal_solution
from chardata.transcendence_card_fixtures import minimal_with
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.structure import get_structure, set_current_game_version

REMOVED = {'touch': ('pet', 23853), 'touchbeta': ('cloak', 18555)}


class ARemovedPieceHasNoLinkToAMissingPageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(set_current_game_version, 'dofus3')
        self.user = User.objects.create_user('zed', password='pw-42-solid')
        self.client.force_login(self.user)

    def _pieces(self, version):
        structure = get_structure(version)
        slot, ankama_id = REMOVED[version]
        removed = structure.get_item_by_ankama_id(ankama_id)
        self.assertTrue(removed.removed)
        live = next(item for item in structure.get_available_items_list()
                    if structure.get_type_name_by_id(item.type) == 'Hat')
        return slot, removed, live

    def _assert_only_the_live_piece_is_linked(self, address, removed, live):
        response = self.client.get(address, follow=True)
        self.assertEqual(200, response.status_code)
        page = html.unescape(response.content.decode())
        self.assertIn(removed.name, page)
        links = re.findall(r'href="([^"]*/encyclopedia/item/[^"]*)"', page)
        self.assertEqual([], [link for link in links if '/%d-' % removed.ankama_id in link])
        own = [link for link in links if '/%d-' % live.ankama_id in link]
        self.assertTrue(own, address)
        self.assertEqual(200, self.client.get(own[0], follow=True).status_code)

    def _build(self, version, slot, removed, live, live_slot='hat'):
        set_current_game_version(version)
        char = Char.objects.create(
            owner=self.user, name='Worn', char_name='worn', char_class='Cra', char_build='', level=200,
            game_version=version, link_shared=True, minimum_stats=pickle.dumps({}), minimum_crits=b'',
            stats_weight=pickle.dumps({'vit': 1.0}))
        for stat, _label in STATS_NAMES:
            CharBaseStats.objects.create(char=char, stat=stat, total_value=0, scrolled_value=0)
        set_minimal_solution(char, minimal_with({slot: removed.id, live_slot: live.id}))
        return char

    def test_a_worn_piece(self):
        for version in REMOVED:
            with self.subTest(version=version):
                slot, removed, live = self._pieces(version)
                char = self._build(version, slot, removed, live)
                self._assert_only_the_live_piece_is_linked(
                    '/%s/solution/%d/' % (version, char.id), removed, live)

    def test_a_workshop_piece(self):
        for version in REMOVED:
            with self.subTest(version=version):
                _slot, removed, live = self._pieces(version)
                for item in (removed, live):
                    WorkshopItem.objects.create(user=self.user, item_id=item.id, game_version=version)
                self._assert_only_the_live_piece_is_linked(
                    '/%s/workshop/' % version, removed, live)

    def test_a_set_with_every_piece_removed(self):
        structure = get_structure('touchbeta')
        cloak, amulet = (structure.get_item_by_ankama_id(ankama_id) for ankama_id in (18555, 18557))
        name = structure.get_set_by_id(cloak.set).name
        self.assertEqual(404, self.client.get('/touchbeta/encyclopedia/set/%d-x/' % cloak.set).status_code)
        WorkshopItem.objects.create(user=self.user, item_id=cloak.id, game_version='touchbeta')
        char = self._build('touchbeta', 'cloak', cloak, amulet, live_slot='amulet')
        for address in ('/touchbeta/workshop/', '/touchbeta/solution/%d/' % char.id):
            page = html.unescape(self.client.get(address, follow=True).content.decode())
            self.assertIn(name, page)
            self.assertNotIn('/encyclopedia/set/%d-' % cloak.set, page)

    def test_the_most_used_ranking_leaves_it_out(self):
        structure = get_structure('dofus3')
        gone, live = [item for item in structure.get_available_items_list()
                      if structure.get_type_name_by_id(item.type) == 'Hat'][:2]
        for item in (gone, live):
            ItemPopularity.objects.create(
                ankama_id=item.ankama_id, game_version='dofus3', builds=900, eligible=1000)
        with mock.patch.object(gone, 'removed', True):
            page = html.unescape(self.client.get('/encyclopedia/most-used/').content.decode())
        self.assertIn('/%d-' % live.ankama_id, page)
        self.assertNotIn('/%d-' % gone.ankama_id, page)
