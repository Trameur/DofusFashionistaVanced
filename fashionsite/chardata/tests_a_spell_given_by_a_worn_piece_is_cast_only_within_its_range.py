# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell a worn piece gives carries the range of its client row, so a Melee or Ranged turn counts it only from where it can be cast."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spells_view
from chardata.given_casts import given_spells
from chardata.spell_combo import castable_spells
from chardata.turn_reach import MELEE, MELEE_REACH, RANGED, in_reach
from fashionistapulp import given_spells as stored
from fashionistapulp.structure import get_structure, set_current_game_version

CURSED_VAMPIRE = 466
STATS = dict.fromkeys(('str', 'int', 'cha', 'agi', 'pow', 'dam', 'cridam', 'heals', 'final', 'negfinal', 'perspedam',
                       'perweadam', 'permedam', 'perrandam', 'powweap', 'neutdam', 'earthdam', 'firedam', 'waterdam',
                       'airdam', 'pshdam', 'ch', 'range'), 0)
STATS.update({'hp': 500, 'ap': 6})


class _Version(SimpleTestCase):
    version = 'dofus3'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.version)
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.structure = get_structure(self.version)
        self.table = stored.given_spell_table(self.version)
        self.pieces = next(item_set for item_set in self.structure.sets_dict.values()
                           if item_set.ankama_id == CURSED_VAMPIRE).items

    def worn(self, pieces):
        items = [self.structure.get_item_by_id(item_id) for item_id in self.pieces[:pieces]]
        return SimpleNamespace(get_stats_total=lambda: dict(STATS), items={}, sets=[], item_list=[
            SimpleNamespace(id=item.id, name=item.name, localized_name=item.name, item_added=True) for item in items])

    def turn(self, pieces, reach, distance):
        char = SimpleNamespace(char_class='nobody', level=200, game_version=self.version)
        with mock.patch('chardata.spells_view.turn_reach', return_value=reach), \
                mock.patch('chardata.spells_view.turn_distance', return_value=distance), \
                mock.patch('chardata.spell_combo.combat_ap', return_value=8):
            return spells_view._best_combo(char, self.worn(pieces), self.version, note_without_buffs=False)


class TheRangeOfAGivenSpellTests(_Version):

    def test_each_given_spell_is_counted_from_where_its_client_row_lets_it_be_cast(self):
        seen = 0
        for pieces, keys in sorted(self.table['sets'][str(CURSED_VAMPIRE)].items()):
            entry = self.table['spells'][keys[0]]
            for castable in castable_spells('nobody', 200, self.version,
                                            given=given_spells(self.worn(int(pieces)), self.version)):
                seen += 1
                longest = entry['range'][1]
                with self.subTest(spell=entry['name']['en']):
                    self.assertEqual(longest, castable.reach)
                    self.assertEqual(longest <= MELEE_REACH, in_reach(castable, MELEE))
                    for distance in (2, 5, 9, 13):
                        self.assertEqual(longest >= distance, in_reach(castable, RANGED, distance, 0))
        self.assertGreaterEqual(seen, 4)

    def test_a_range_the_client_lets_grow_follows_the_range_of_the_build(self):
        seen = set()
        for pieces, keys in sorted(self.table['sets'][str(CURSED_VAMPIRE)].items()):
            entry = self.table['spells'][keys[0]]
            for castable in castable_spells('nobody', 200, self.version,
                                            given=given_spells(self.worn(int(pieces)), self.version)):
                grows = entry['modifiable_range']
                seen.add(grows)
                with self.subTest(spell=entry['name']['en']):
                    self.assertIs(grows, bool(getattr(castable, 'modifiable_range', False)))
                    self.assertEqual(grows, in_reach(castable, RANGED, entry['range'][1] + 3, 3))
                    self.assertTrue(in_reach(castable, RANGED, entry['range'][1], 3))
        self.assertTrue(seen)

    def test_a_ranged_turn_from_too_far_does_not_cast_it(self):
        (key,) = self.table['sets'][str(CURSED_VAMPIRE)]['4']
        entry = self.table['spells'][key]
        longest = entry['range'][1]
        near = self.turn(4, RANGED, longest)
        self.assertEqual([entry['name']['en']], [cast['name'] for cast in near['casts']])
        self.assertIsNone(self.turn(4, RANGED, longest + 1))

    def test_a_melee_turn_does_not_cast_a_spell_of_long_range(self):
        (key,) = self.table['sets'][str(CURSED_VAMPIRE)]['2']
        self.assertGreater(self.table['spells'][key]['range'][1], MELEE_REACH)
        self.assertIsNone(self.turn(2, MELEE, 2))


class TheBetaRangeOfAGivenSpellTests(TheRangeOfAGivenSpellTests):
    version = 'beta'
