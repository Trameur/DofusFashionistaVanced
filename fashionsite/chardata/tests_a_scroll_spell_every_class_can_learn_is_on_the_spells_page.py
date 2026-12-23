# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Retro and Touch show each common spell a scroll teaches, and the best turn of a class leaves it out."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from chardata.spell_reference import reference_by_spell_id
from chardata.tests import itemscraper_module

RETRO, TOUCH = ('retro', 'retrobeta'), ('touch', 'touchbeta')
PIE, BOOMERANG, HAMMER, CAWWOT, RELEASE, LIGHTNING = 350, 364, 366, 367, 368, 369
ARACHNEE, CHAFERFU, CAPTURE, TAMING = 370, 373, 413, 414
HEALING, CONVERSION = 362, 363
HITTING = {PIE, BOOMERANG, HAMMER, LIGHTNING}
RANDOM = 'Hit in one random element'


def _shared(version):
    return {spell.spell_id: spell for spell in get_damage_spells_for_version(version)['default']}


class TheReaderTests(SimpleTestCase):

    def test_a_touch_common_spell_is_read_only_when_an_item_teaches_one_of_its_levels(self):
        reader = itemscraper_module('get_spells_touch')
        row = {'effectId': 99, 'diceNum': 2, 'diceSide': 4, 'value': 0, 'targetMask': 'a,A', 'triggers': 'I',
               'rawZone': 'P', 'duration': 0}
        spells = {str(key): {'id': key, 'nameId': 'S%d' % key, 'typeId': kind, 'spellLevels': [key * 10, key * 10 + 1]}
                  for key, kind in ((1, 21), (2, 21), (3, 7))}
        levels = {str(level): {'spellId': level // 10, 'minPlayerLevel': 0, 'apCost': 2, 'range': 3,
                               'effects': [row], 'criticalEffect': []} for level in (10, 11, 20, 21, 30, 31)}
        items = {'5': {'possibleEffects': [{'effectId': 604, 'value': 11}]},
                 '6': {'possibleEffects': [{'effectId': 604, 'value': 30}, {'effectId': 118, 'value': 20}]}}
        self.assertEqual([1], reader.common_spell_ids(spells, levels, items))
        self.assertEqual([1], [entry['id'] for entry in reader.common_spells(spells, levels, items)])

    def test_a_retro_scroll_for_one_class_is_not_a_common_spell(self):
        reader = itemscraper_module('get_spells_retro')
        level = [0] * 19 + [None, [['0d0+4', True, '', 0, 0, None, None, 4, 99]]]
        spells = {'1': {'n': 'A', 'l1': [16] + level}, '2': {'n': 'B', 'l1': [17] + level},
                  '3': {'n': 'C', 'l1': [18] + level}}
        items = {'u': {'7': {'n': 'scroll'}, '8': {'n': 'scroll of a class', 'c': 'PG=6'}}}
        taught = reader.taught_spells(spells, items, {'7': '25c#0#0#10', '8': '25c#0#0#11', '9': '25c#0#0#12'})
        self.assertEqual({1: '', 2: 'PG=6'}, taught)
        self.assertEqual([1], reader.common_spell_ids(spells, taught))


class TheSharedTablesTests(SimpleTestCase):

    def test_each_version_lists_what_its_scrolls_teach(self):
        for versions, silent in ((RETRO, {CAWWOT, RELEASE, ARACHNEE, CHAFERFU, CAPTURE, TAMING}),
                                 (TOUCH, {CAWWOT, RELEASE, CAPTURE, TAMING})):
            for version in versions:
                with self.subTest(version=version):
                    hitting = {key for key, spell in _shared(version).items() if not spell.weapon_boost}
                    self.assertEqual(HITTING, hitting)
                    listed = set(reference_by_spell_id(version, 'default'))
                    self.assertEqual(HITTING | silent, listed - {key for key, spell in _shared(version).items()
                                                                 if spell.weapon_boost})
                    self.assertFalse({HEALING, CONVERSION} & listed)

    def test_the_boomerang_lands_one_of_its_four_elements(self):
        for version in RETRO + TOUCH:
            with self.subTest(version=version):
                self.assertEqual([(RANDOM, [0]), ('', [1]), ('', [2]), ('', [3])],
                                 [(label, list(rows)) for label, rows in _shared(version)[BOOMERANG].aggregates])

    def test_the_turn_of_a_class_casts_none_of_them(self):
        for version in RETRO + TOUCH:
            with self.subTest(version=version):
                self.assertFalse(HITTING & {spell.spell_id for spell in castable_spells('Iop', 200, version)})
