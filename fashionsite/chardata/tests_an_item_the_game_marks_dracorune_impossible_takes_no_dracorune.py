# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An item the game marks "Dracorune impossible" never takes a dracorune."""

import sqlite3

from django.test import SimpleTestCase

from fashionistapulp import dracorune_terms
from fashionistapulp.dracorunes import load_runes
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

BOREALIS_BAND = 12104


class AnItemMarkedDracoruneImpossibleTakesNoDracoruneTests(SimpleTestCase):

    def test_every_dracorune_flag_is_the_one_the_rule_reads(self):
        for version in ('dofus3', 'beta'):
            conn = sqlite3.connect(get_items_db_path(version))
            try:
                flags = {flag for (flag,) in conn.execute(
                    'SELECT DISTINCT flag FROM item_flags')}
            finally:
                conn.close()
            with self.subTest(version=version):
                self.assertEqual(
                    set(), {flag for flag in flags if 'dracorune' in flag.lower()}
                    - dracorune_terms.NO_DRACORUNE_FLAGS)

    def test_the_beta_and_dofus3_mark_eleven_items(self):
        for version in ('beta', 'dofus3'):
            structure = get_structure(version)
            marked = [item for item in structure.get_concatenated_items_lists()
                      if dracorune_terms.NO_DRACORUNE_FLAGS & set(item.flags)]
            with self.subTest(version=version):
                self.assertEqual(11, len(marked))

    def test_a_marked_ring_is_refused_while_another_ring_is_not(self):
        structure = get_structure('beta')
        runes = load_runes('beta')
        band = structure.get_item_by_id(BOREALIS_BAND)
        self.assertTrue(dracorune_terms.NO_DRACORUNE_FLAGS & set(band.flags))
        self.assertFalse(dracorune_terms.is_eligible(band, structure, runes))
        other = next(item for item in structure.get_concatenated_items_lists()
                     if item.type == band.type and not item.flags)
        self.assertTrue(dracorune_terms.is_eligible(other, structure, runes))

    def test_the_candidates_skip_the_marked_items(self):
        structure = get_structure('beta')
        runes = load_runes('beta')
        items = [item for item in structure.get_concatenated_items_lists()
                 if dracorune_terms.NO_DRACORUNE_FLAGS & set(item.flags)]
        found, _problems = dracorune_terms.candidates(items, runes, structure)
        self.assertEqual({}, found)
