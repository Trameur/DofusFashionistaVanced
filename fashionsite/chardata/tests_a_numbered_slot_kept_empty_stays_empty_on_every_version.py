# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A numbered slot kept empty stays empty and is shown so, its piece going to a free slot of the same kind."""
import pickle
from itertools import product

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata.coaching_view import create_build
from chardata.fashion_action import _model_input
from chardata.lock_forbid import get_empty_slots
from chardata.solution_result import SolutionResult
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, TYPE_NAME_TO_SLOT_NUMBER, slots_for
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
BASE = {name: 0 for name in ('Vitality', 'Wisdom', 'Strength', 'Intelligence', 'Chance', 'Agility')}


def numbered(version):
    return [slot for slot in slots_for(version) if TYPE_NAME_TO_SLOT_NUMBER[SLOT_NAME_TO_TYPE[slot]] > 1]


def pieces(version, slot, number):
    structure = get_structure(version)
    kind = SLOT_NAME_TO_TYPE[slot]
    return [item.id for item in structure.get_unique_items_by_type_and_level(kind, 200)
            if item.name not in structure.or_items and not item.removed][:number]


class ANumberedSlotKeptEmptyTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def read_back(self, version, items, empty, locked=None):
        entry = {'locked_equips': dict(locked or {}), 'empty_slots': [empty], 'options': {},
                 'base_stats_by_attr': dict(BASE), 'char_level': 200, 'origin': 'generated'}
        minimal = ModelResultMinimal.from_item_id_list(items, entry, None)
        return minimal, SolutionResult(model_result_from_minimal(minimal), locked or {}, [], [empty])

    def test_every_other_slot_of_the_kind_fills_and_the_page_shows_the_empty_lock(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for slot in numbered(version):
                with self.subTest(version=version, slot=slot):
                    others = [one for one in numbered(version)
                              if one != slot and SLOT_NAME_TO_TYPE[one] == SLOT_NAME_TO_TYPE[slot]]
                    items = pieces(version, slot, len(others))
                    minimal, page = self.read_back(version, items, slot)
                    self.assertEqual(dict(zip(others, items)), minimal.item_per_slot)
                    self.assertTrue(page.get_params()['item_per_slot'][slot].is_empty_locked)

    def test_a_piece_locked_in_a_slot_stays_there_beside_the_empty_one(self):
        for version, (empty, locked, free) in product(VERSIONS, (
                ('dofus1', 'dofus3', 'dofus2'), ('dofus2', 'dofus1', 'dofus3'))):
            with self.subTest(version=version, empty=empty):
                set_current_game_version(version)
                first, second = pieces(version, empty, 2)
                for order in ([first, second], [second, first]):
                    minimal, _page = self.read_back(version, order, empty, {locked: first})
                    self.assertEqual({locked: first, free: second}, minimal.item_per_slot)


class ASlotStoredBothEmptyAndLockedTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.request = RequestFactory().get('/')
        self.request.user = User.objects.create_user('emptier', 'emptier@example.test', 'pw')
        self.request.game_version = 'dofus3'
        self.char = create_build(self.request, 'Feca', 200, {'cha'}, 'dofus3')

    def test_the_search_keeps_the_piece_and_the_other_empty_slots(self):
        hat, = pieces('dofus3', 'hat', 1)
        self.char.inclusions = pickle.dumps({'hat': hat})
        self.char.empty_slots = pickle.dumps(['hat', 'ring1'])
        self.char.save()
        asked = _model_input(self.request, self.char, {'vit': 1})
        self.assertEqual(({'hat': hat}, ['ring1']), (asked.locked_equips, list(asked.empty_slot_types)))
        self.assertEqual(['hat', 'ring1'], get_empty_slots(self.char))
