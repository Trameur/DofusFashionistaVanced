# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Retro client labels level slot 8 "per turn" and slot 7 "per turn and per player"."""
import json
import os
import tempfile

from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells
from chardata.spell_modifiers import item_modifiers_by_spell, spell_modifier_table
from chardata.spell_reference import get_spell_reference
from chardata.tests import itemscraper_module
from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY

VERSIONS = ('retro', 'retrobeta')
SLOWDOWN = 81
BRAMBLE_ITEM, MULTIPLE_BRAMBLES = 8668, 191

# Xelor, Ralentissement, rank 6 of spells_fr.json
SLOWDOWN_RANK_6 = [
    3005, False, 101, [41, 19, 18, 3, 1], [], 'PaPaPa', 0, 1, 4, 0, True, False, True, False,
    100, 0, 9, 3, 1, None,
    [['0d0+1', True, '', 10, 0, None, None, 1, 120], [True, '', 90, 0, None, None, None, 666],
     ['0d0+3', True, '', 0, 1, None, None, 3, 101]]]


def _limits(entry):
    return entry.get('per_turn'), entry.get('per_target')


def _entries(version):
    return {entry['id']: entry for entries in get_spell_reference(version).values() for entry in entries}


class ARetroCapSitsInItsOwnSlotTests(SimpleTestCase):

    def test_the_damage_reader_takes_each_cap_from_its_slot(self):
        casting = itemscraper_module('get_spells_retro').decode_casting(SLOWDOWN_RANK_6)
        self.assertEqual((4, 1), _limits(casting))

    def test_the_reference_reader_takes_each_cap_from_its_slot(self):
        spells = {'S': {str(SLOWDOWN): {'n': 'Ralentissement', 'd': '', 'l1': SLOWDOWN_RANK_6}}}
        with tempfile.TemporaryDirectory() as folder:
            for name, content in (('spells_fr.json', spells), ('classes_fr.json', {'G': {'5': {'s': [SLOWDOWN]}}}),
                                  ('items_fr.json', {'I': {'u': {}}}), ('itemstats_fr.json', {'ISTA': {}})):
                with open(os.path.join(folder, name), 'w', encoding='utf-8') as handle:
                    json.dump(content, handle)
            found = itemscraper_module('store_spell_reference').read_retro(folder)
        self.assertEqual(([4], [1]), _limits(found['Xelor'][0]))

    def test_slowdown_is_cast_four_times_a_turn_and_once_a_target(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(([4] * 6, [1] * 6), _limits(_entries(version)[SLOWDOWN]))

    def test_an_item_raising_a_cap_names_a_spell_that_has_that_cap(self):
        for version in VERSIONS:
            entries = _entries(version)
            read = set()
            for item_id in spell_modifier_table(version)['items']:
                for spell_id, modifiers in item_modifiers_by_spell(version, item_id).items():
                    for modifier in modifiers:
                        if modifier.kind in ('per_turn', 'per_target') and spell_id in entries:
                            read.add((modifier.kind, spell_id))
                            with self.subTest(version=version, item=item_id, spell=spell_id):
                                self.assertTrue(entries[spell_id].get(modifier.kind))
            self.assertEqual({'per_turn', 'per_target'}, {kind for kind, _spell in read})

    def test_a_worn_item_adding_a_cast_a_turn_adds_it_to_the_best_turn(self):
        stats = dict({key: 0 for key in STAT_NAME_TO_KEY.values()}, str=700, dam=20)

        def casts(modifiers=None):
            spells = [spell for spell in castable_spells('Sadida', 200, 'retro', modifiers=modifiers)
                      if spell.spell_id == MULTIPLE_BRAMBLES]
            return len(best_turn(stats, spells, 12, game_version='retro')[1])

        self.assertEqual((1, 2), (casts(), casts(item_modifiers_by_spell('retro', BRAMBLE_ITEM))))
