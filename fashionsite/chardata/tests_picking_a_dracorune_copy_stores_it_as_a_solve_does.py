# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Picking a Dracorune copy in the swap list saves the rune as a solve saves it, a locked slot's rune follows, and the build's rune count stays."""

import pickle
from copy import deepcopy
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.dracorune_fixtures import OPTIONS, element_key, element_move, eligible_items, runes, structure
from chardata.lock_forbid import the_build_can_wear
from chardata.models import Char
from fashionistapulp import dracorune_terms
from fashionistapulp.dofus_constants import STATS_NAMES, slots_for
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

WEARER = SimpleNamespace(char_class='Iop', level=200, gender=0, char_name='picks')


class PickingADracoruneCopyTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('beta')
        self.owner = User.objects.create_user('rune-picks', 'rp@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.source, self.target = element_move()
        self.key = element_key(self.source, self.target)
        self.hat, self.other_hat = self.pieces('Hat')
        self.plain_hat = next(item for item in eligible_items('Hat')
                              if not dracorune_terms.item_variants(item, runes(), structure())
                              and self.wearable(item))

    def wearable(self, item):
        return (item.level <= 200 and structure().get_item_by_name(item.name).id == item.id
                and the_build_can_wear(WEARER, item))

    def pieces(self, type_name):
        found = [item for item in eligible_items(type_name)
                 if dracorune_terms.offers(item, self.key, structure(), runes()) and self.wearable(item)]
        self.assertGreaterEqual(len(found), 2)
        return found[:2]

    def char(self, worn=None, runes_on=None, options=None, inclusions=None):
        minimal = ModelResultMinimal(
            dict({slot: None for slot in slots_for('beta')}, **(worn or {})),
            {'options': dict(OPTIONS), 'char_level': 200,
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
        if runes_on:
            minimal.dracorunes = dict(runes_on)
        return Char.objects.create(
            name='Picks', char_name='picks', char_class='Iop', char_build='build', level=200,
            minimum_stats=pickle.dumps({}), minimum_crits=b'',
            stats_weight=pickle.dumps({}), options=pickle.dumps(options or {}),
            inclusions=pickle.dumps(inclusions or {}), exclusions=pickle.dumps([]),
            minimal_solution=pickle.dumps(minimal),
            owner=self.owner, link_shared=False, game_version='beta')

    def pick(self, char, item, key=None, slot='hat'):
        data = {'itemName': str(item.id), 'slot': slot}
        if key is not None:
            data['dracorune'] = key
        return self.client.post('/beta/exchange/%d/' % char.id, data)

    def saved(self, char):
        stored = Char.objects.get(id=char.id).minimal_solution
        return pickle.loads(stored)

    def options(self, char):
        return read_char_blob(Char.objects.get(id=char.id).options, {}, 'options')

    def test_the_copy_is_saved_as_a_solve_saves_its_rune(self):
        char = self.char()
        self.assertEqual(200, self.pick(char, self.hat, self.key).status_code)
        saved = self.saved(char)
        self.assertEqual(self.hat.id, saved.item_per_slot['hat'])
        solved = ModelResultMinimal(dict(saved.item_per_slot), {}, None)
        solved.place_dracorunes([(self.hat.id, self.key)])
        self.assertEqual(solved.dracorunes, saved.dracorunes)

    def test_a_plain_pick_saves_no_rune(self):
        char = self.char()
        self.assertEqual(200, self.pick(char, self.hat).status_code)
        self.assertFalse(self.saved(char).dracorunes)

    def test_a_key_the_piece_does_not_take_is_refused_and_nothing_is_saved(self):
        for item, key in ((self.hat, 'element:no>such'), (self.plain_hat, self.key),
                          (self.hat, 'resistance:nowhere>air')):
            with self.subTest(item=item.id, key=key):
                char = self.char()
                before = Char.objects.get(id=char.id).minimal_solution
                self.assertEqual(400, self.pick(char, item, key).status_code)
                self.assertEqual(before, Char.objects.get(id=char.id).minimal_solution)

    def test_a_piece_the_game_marks_impossible_is_refused(self):
        char = self.char()
        flagged = deepcopy(self.hat)
        flagged.flags = ['Dracorune impossible']
        found = structure()
        real = found.get_item_by_id
        with mock.patch.object(found, 'get_item_by_id',
                               side_effect=lambda item_id: flagged if item_id == self.hat.id else real(item_id)):
            self.assertEqual(400, self.pick(char, self.hat, self.key).status_code)
        self.assertFalse(self.saved(char).dracorunes)

    def test_a_version_without_a_runes_file_refuses_a_key(self):
        char = self.char()
        with mock.patch('chardata.item_exchange.readable_runes', return_value=None):
            self.assertEqual(400, self.pick(char, self.hat, self.key).status_code)

    def test_a_locked_slot_keeps_its_lock_and_the_lock_follows_the_new_rune(self):
        char = self.char(worn={'hat': self.hat.id}, inclusions={'hat': self.hat.id})
        self.assertEqual(200, self.pick(char, self.hat, self.key).status_code)
        self.assertEqual({'hat': self.key}, self.options(char)['dracorune_locks'])

    def test_a_plain_pick_on_a_locked_draconized_slot_drops_the_locked_rune(self):
        char = self.char(worn={'hat': self.hat.id}, runes_on={'hat': (self.hat.id, self.key)},
                         options={'dracorune_locks': {'hat': self.key}},
                         inclusions={'hat': self.hat.id})
        self.assertEqual(200, self.pick(char, self.hat).status_code)
        self.assertNotIn('dracorune_locks', self.options(char))

    def test_a_slot_locked_on_another_piece_gets_no_rune_lock(self):
        char = self.char(inclusions={'hat': self.other_hat.id})
        self.pick(char, self.hat, self.key)
        self.assertNotIn('dracorune_locks', self.options(char))

    def test_the_builds_rune_count_is_left_as_it_is(self):
        for options in ({}, {'dracorunes': 0}, {'dracorunes': 3}):
            with self.subTest(options=options):
                char = self.char(options=options, inclusions={'hat': self.hat.id})
                self.pick(char, self.hat, self.key)
                self.assertEqual(options.get('dracorunes'), self.options(char).get('dracorunes'))
