# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Rows on rings at different distances from one centre are alternatives: a target stands at one distance."""

from django.test import SimpleTestCase

from chardata.removal_marks import trap_rows
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spells_view import _create_spell_web_digest
from chardata.tests import itemscraper_module

VERSIONS = ('dofus3', 'beta', 'dofus2')
FRAGMENTATION_TRAP = 12941


def _trap(version):
    return next(spell for spell in get_damage_spells_for_version(version)['Sram']
                if spell.spell_id == FRAGMENTATION_TRAP)


def _groups(*zones):
    reader = itemscraper_module('get_spells')
    generator = itemscraper_module('generate_damage_spells')
    rows = [{'element': 'FIRE', 'ranges': ['%d-%d' % (10 * place, 10 * place + 4)],
             'situation': 'a,A|%s' % reader._zone_signature(reader._zone_from_text(zone))}
            for place, zone in enumerate(zones, 1)]
    return generator._build_situation_aggregates(rows, len(rows))


class RingsAtDifferentDistancesTests(SimpleTestCase):

    def test_each_row_of_the_trap_is_a_group_of_its_own(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual([('Trap damage', [0]), ('', [1]), ('', [2]), ('', [3])],
                                 _trap(version).aggregates)

    def test_the_page_counts_one_row_of_the_trap_and_shows_the_four(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                digest = _create_spell_web_digest(_trap(version), version)
                self.assertEqual({'0': [[0]]}, digest['scored']['non_crit'])
                self.assertEqual([[0], [1], [2], [3]], [group[1] for group in digest['aggregates']])

    def test_the_trap_bonuses_still_reach_the_four_rows(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual({0, 1, 2, 3}, set(trap_rows(_trap(version))))


class ZonesWrittenAsTextTests(SimpleTestCase):

    def test_the_shape_and_both_sizes_are_read(self):
        read = itemscraper_module('get_spells')._zone_from_text
        self.assertEqual({'shape': ord('C'), 'param1': 2, 'param2': 1}, read('C2,1,0,0'))
        self.assertEqual({'shape': ord('P'), 'param1': 1, 'param2': 0}, read('P1'))
        self.assertIsNone(read(''))
        self.assertIsNone(read(None))

    def test_a_disc_as_wide_as_its_hole_is_one_ring(self):
        self.assertEqual([('', [0]), ('', [1]), ('', [2]), ('', [3])],
                         _groups('P1', 'C1,1,0,0', 'C2,2,0,0', 'C3,3,0,0'))

    def test_discs_that_share_cells_still_add_up(self):
        self.assertIsNone(_groups('P1', 'C2'))
        self.assertIsNone(_groups('C1,1,0,0', 'C2,1,0,0'))
        self.assertIsNone(_groups('C2,2,0,0', 'O2'))
