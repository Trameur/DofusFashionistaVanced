# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build keeping its exos global never shares a memory key with one placing them; a build without the key, or set to piece, keeps the key it had."""

from django.test import SimpleTestCase

from chardata.tests_a_build_asking_an_exo_where_it_is_placed_gets_a_new_memory_key import (
    AP_EXO_BEFORE, PLACING)
from chardata.tests_the_cache_key_strips_both_rune_options import key_input
from chardata.tests_the_runes_option_is_off_by_default import PINNED_DIGESTS, pinned_input
from fashionistapulp.structure import set_current_game_version


class AGlobalExoBuildHasItsOwnMemoryKeyTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_piece_and_global_get_different_keys(self):
        for version in PLACING:
            with self.subTest(version=version):
                set_current_game_version(version)
                piece = key_input(ap_exo=True, exo_placement='piece')
                kept = key_input(ap_exo=True, exo_placement='global')
                self.assertNotEqual(piece.cache_key(), kept.cache_key())
                self.assertNotEqual(hash(piece), hash(kept))

    def test_global_differs_from_piece_without_any_exo_asked(self):
        for version in PLACING:
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertNotEqual(key_input(exo_placement='piece').cache_key(),
                                    key_input(exo_placement='global').cache_key())

    def test_piece_keeps_the_key_of_a_build_without_the_option(self):
        for version in PLACING:
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertEqual(key_input(ap_exo=True).cache_key(),
                                 key_input(ap_exo=True, exo_placement='piece').cache_key())

    def test_a_build_without_the_option_keeps_its_pinned_digest(self):
        for version, digest in PINNED_DIGESTS.items():
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertEqual(digest, pinned_input().cache_key())

    def test_the_option_leaves_the_key_alone_where_exos_are_not_placed(self):
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                set_current_game_version(version)
                self.assertEqual(AP_EXO_BEFORE[version],
                                 key_input(ap_exo=True, exo_placement='global').cache_key())

    def test_reading_the_key_leaves_the_options_as_they_were(self):
        set_current_game_version('beta')
        model_input = key_input(ap_exo=True, exo_placement='global')
        model_input.cache_key()
        self.assertEqual('global', model_input.options['exo_placement'])
