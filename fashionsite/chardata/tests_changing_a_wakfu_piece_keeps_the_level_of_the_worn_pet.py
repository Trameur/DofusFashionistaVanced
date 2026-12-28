# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import time
from unittest import mock

from chardata import wakfu_build_options, wakfu_search, wakfu_solution
from chardata.tests_wakfu_pet_and_mount_levels_enter_every_total import (
    ACompanionCase, MOUNT_A, PET_A, PET_SMALL)
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import HELMET, LEVEL, item
from chardata.wakfu_solution_for_tests import make_char
from django.contrib.auth import get_user_model
from django.test import TestCase

FIRST_HELM, SECOND_HELM = 9501, 9502
BREED = 1


class ChangingAWakfuPieceKeepsTheLevelOfTheWornPetTests(ACompanionCase, TestCase):
    @classmethod
    def catalogue(cls):
        return super().catalogue() + [item(FIRST_HELM, HELMET, 'First Helm', hp=5),
                                      item(SECOND_HELM, HELMET, 'Second Helm', hp=6)]

    def setUp(self):
        patched = mock.patch.object(wakfu_search, 'get_structure', return_value=self.structure)
        patched.start()
        self.addCleanup(patched.stop)
        owner = get_user_model().objects.create_user('wakfu_owner', password='x')
        self.char = make_char(owner, level=LEVEL, **{
            'class_id': BREED, 'preset': 'mule', 'elements': (), 'aptitudes': 'none',
            'runes': 'none', 'sublimations': 'none', 'passives': 'none'})

    def changed(self, position='HEAD', item_id=SECOND_HELM, levels=None, **choices):
        stored = wakfu_solution.WakfuSolution(
            item_per_slot={'HEAD': FIRST_HELM, 'PET': PET_A, 'MOUNT': MOUNT_A}, level=LEVEL,
            class_id=BREED, preset='mule', levels=levels or {PET_A: 49, MOUNT_A: 30},
            origin=wakfu_solution.IMPORTED, key='before')
        if choices:
            wakfu_build_options.change(self.char, **choices)
        return wakfu_search.change_piece(wakfu_search.Search(self.char), stored, position,
                                         item_id, time.monotonic() + 60)

    def test_another_helmet_leaves_the_pet_and_the_mount_at_their_level(self):
        found = self.changed()
        self.assertEqual(SECOND_HELM, found.item_per_slot['HEAD'])
        self.assertEqual({PET_A: 49, MOUNT_A: 30}, found.levels)
        self.assertEqual(self.totals(
            {'HEAD': self.by_id(SECOND_HELM), 'PET': self.by_id(PET_A)}, pet=49)['hp'],
            found.totals['hp'])

    def test_the_level_the_setup_asks_wins(self):
        self.assertEqual({PET_A: 10, MOUNT_A: 30}, self.changed(pet_level=10).levels)
        self.assertEqual({PET_A: 7, MOUNT_A: 20}, self.changed(
            pet_level=10, mount_level=20, item_levels={PET_A: 7}).levels)

    def test_a_pet_put_in_takes_the_level_of_the_setup(self):
        self.assertEqual({PET_SMALL: 25, MOUNT_A: 30}, self.changed('PET', PET_SMALL).levels)

    def test_a_level_above_the_cap_of_today_is_read_at_the_cap(self):
        self.assertEqual({PET_A: 50, MOUNT_A: 30},
                         self.changed(levels={PET_A: 60, MOUNT_A: 30}).levels)

    def test_a_new_search_levels_the_pet_up(self):
        self.assertEqual({}, wakfu_search.Search(self.char).arguments['item_levels'])
