# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Where an exo point is placed on a worn piece, a build asking one gets a new memory key, so no set solved when the option gave the point is served again; elsewhere the key is the one of before."""

from unittest import mock

from django.test import SimpleTestCase

from chardata.tests_the_cache_key_strips_both_rune_options import key_input
from fashionistapulp import model as model_module
from fashionistapulp.structure import set_current_game_version

AP_EXO_BEFORE = {'dofus3': 938593846095207800, 'beta': -7498362235956485846,
                 'dofus2': -8537167760543720693, 'retro': -8626287377307778636,
                 'touch': -1051068278782799423}
GELANO_BEFORE = {'dofus3': -6127450422904574081, 'beta': 5648687798089659626,
                 'dofus2': -2836741272742428806, 'retro': -3566622041892702999,
                 'touch': -3001496346530577257}
PLACING = ('dofus3', 'beta', 'dofus2')


class ABuildAskingAnExoWhereItIsPlacedGetsANewMemoryKeyTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_an_asked_exo_changes_the_key_where_it_is_placed(self):
        for version in PLACING:
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertNotEqual(AP_EXO_BEFORE[version], key_input(ap_exo=True).cache_key())

    def test_the_key_and_the_hash_follow_the_placement_revision(self):
        for version in PLACING:
            with self.subTest(version=version):
                set_current_game_version(version)
                built = key_input(ap_exo=True)
                key, hashed = built.cache_key(), hash(built)
                with mock.patch.object(model_module, 'EXO_PLACEMENT_KEY_REVISION',
                                       model_module.EXO_PLACEMENT_KEY_REVISION + 1):
                    self.assertNotEqual(key, built.cache_key())
                    self.assertNotEqual(hashed, hash(built))

    def test_the_key_is_the_one_of_before_where_the_option_gives_the_point(self):
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertEqual(AP_EXO_BEFORE[version], key_input(ap_exo=True).cache_key())

    def test_the_gelano_option_keeps_its_key(self):
        for version, before in GELANO_BEFORE.items():
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertEqual(before, key_input(mp_exo='gelano').cache_key())
