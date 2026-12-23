# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch row gated on the caster's Bellaphone lineage is not counted for every Bellaphone."""
import re

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_reference import get_spell_reference

VERSIONS = ('touch', 'touchbeta')
NOGDRA = 13769
# Its spell damage goes to every lineage
EXALTATION = 13335
NAMES_A_LINEAGE = re.compile(r'(?<![a-zà-ÿ])lignée')


def _reader():
    from chardata.tests import itemscraper_module
    return itemscraper_module('get_spells_touch')


def _row(effect_id, low, high, mask='a,A'):
    return {'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'value': 0,
            'targetMask': mask, 'triggers': 'I', 'delay': 0, 'duration': 0, 'random': 0,
            'rawZone': 'P', 'isPreview': False}


def _best_element_rows(mask='a,A'):
    return [_row(1200, 20, 24, mask)]


class TheTouchReaderLeavesOutALineageGatedRowTests(SimpleTestCase):

    def test_a_power_row_on_one_lineage_is_not_counted(self):
        rows = _reader().collect_damage([_row(98, 10, 14), _row(138, 80, 0, 'C,*Bl2')])
        self.assertEqual({'air'}, set(rows))

    def test_the_same_power_row_with_no_lineage_is_counted(self):
        rows = _reader().collect_damage([_row(98, 10, 14), _row(138, 80, 0, 'C')])
        self.assertEqual({'air', 'buff_pow'}, set(rows))

    def test_a_damage_row_on_one_lineage_stops_the_run(self):
        with self.assertRaises(SystemExit):
            _reader().collect_damage([_row(98, 10, 14), _row(96, 6, 8, 'a,A,*Bl1')])

    def test_a_best_element_row_on_one_lineage_stops_the_run(self):
        with self.assertRaises(SystemExit):
            _reader().collect_damage(_best_element_rows('a,A,*Bl3'), best_element_rows=True)

    def test_nogdras_lineage_rows_leave_its_best_element_hit_alone(self):
        lineage_rows = [_row(effect_id, 2, 0, 'a,A,*Bl%d' % lineage)
                        for lineage, effect_id in ((1, 2850), (2, 1080), (3, 3007),
                                                   (4, 2913), (5, 950), (6, 1075))]
        rows = _reader().collect_damage(_best_element_rows() + lineage_rows,
                                        best_element_rows=True)
        self.assertEqual(set(_reader().BEST_ELEMENT_TOKENS), set(rows))


class TheShippedTouchTablesCountNoLineageRowTests(SimpleTestCase):

    def test_nogdra_is_the_only_spell_whose_text_names_a_lineage(self):
        for version in VERSIONS:
            named = [entry.get('id') for entries in get_spell_reference(version).values()
                     for entry in entries
                     if NAMES_A_LINEAGE.search(((entry.get('description') or {}).get('fr')
                                                or '').lower())]
            with self.subTest(version=version):
                self.assertEqual([NOGDRA], named)

    def test_no_bellaphone_entry_but_the_exaltation_carries_a_buff(self):
        for version in VERSIONS:
            for spell in get_damage_spells_for_version(version).get('Bellaphone') or []:
                with self.subTest(version=version, spell=spell.name):
                    self.assertEqual(['buff_perspedam'] if spell.spell_id == EXALTATION else [],
                                     [element for element in spell.effects.elements
                                      if str(element).startswith('buff')])

    def test_nogdra_counts_only_its_best_element_hit(self):
        for version in VERSIONS:
            nogdra = next(spell for spell in get_damage_spells_for_version(version)['Bellaphone']
                          if spell.spell_id == NOGDRA)
            with self.subTest(version=version):
                self.assertEqual(4, len(nogdra.effects.elements))
                self.assertEqual(['Hit in best element', '', '', ''],
                                 [label for label, _rows in nogdra.aggregates])
