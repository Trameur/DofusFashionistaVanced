# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Retro Game-Masters Ring has no stat, no drop and no recipe: a new Retro or Retro Beta build forbids it."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.lock_forbid import get_default_exclusions
from fashionistapulp.structure import get_structure, set_current_game_version

GAME_MASTERS_RING = 8896


class GameMastersRingTests(SimpleTestCase):

    def test_both_versions_hold_it_and_forbid_it(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for version in ('retro', 'retrobeta'):
            set_current_game_version(version)
            ring = get_structure(version).get_item_by_ankama_id(GAME_MASTERS_RING)
            with self.subTest(version=version):
                self.assertIsNotNone(ring)
                self.assertEqual([], list(ring.stats))
                self.assertIn(ring.id, get_default_exclusions(SimpleNamespace()))
