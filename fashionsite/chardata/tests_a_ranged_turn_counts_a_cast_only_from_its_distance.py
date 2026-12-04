# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Ranged turn counts a cast only when it reaches the build's minimum distance, the range stat lengthening the spells the game lets it."""
import copy
import pickle
from types import SimpleNamespace

from django.core.cache import caches
from django.test import SimpleTestCase

import chardata.spell_combo as spell_combo
from chardata.spell_combo import WeaponCastable, best_turn, castable_spells
from chardata.spell_modifiers import item_modifiers_by_spell
from chardata.spell_reference import reference_by_spell_id
from chardata.turn_reach import (DISTANCE_OPTION, MELEE, MIN_DISTANCE, MIXED, OPTION, RANGED,
                                 deals_damage, in_reach, is_melee, longest_distance,
                                 read_distance, turn_distance, within_reach)
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version

ROUGH_TONGUE = 12855
PLAYFUL_CLAW = 12849
ARCHAIC_BOW = 11756
DISTANCE = 10
AP = 12
WHOLE_MAP = 63
SLEEPHAIRS = 8664
CAPE_ANAMA = 8646
FELINE_SPIRIT = 'Feline Spirit'


def _stats(range_total=0):
    stats = {stat.key: 0 for stat in get_structure('dofus3').get_stats_list()}
    stats.update({'str': 100, 'agi': 900, 'int': 100, 'cha': 100, 'pow': 100, 'dam': 30,
                  'airdam': 40, 'ch': 30, 'hp': 4000, 'range': range_total})
    return stats


def _stripped(castable):
    """The cast as the turn read it before the minimum distance: its range never lengthened."""
    plain = copy.copy(castable)
    plain.modifiable_range = False
    return plain


def _char(options, game_version='dofus3'):
    return SimpleNamespace(id=1, game_version=game_version, options=pickle.dumps(options))


class _DofusThree(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def spell(self, char_class, spell_id):
        return next(castable for castable in castable_spells(char_class, 200, 'dofus3')
                    if castable.spell_id == spell_id)

    def turn(self, castables, range_total, reach=RANGED, distance=MIN_DISTANCE):
        return best_turn(_stats(range_total), castables, AP, game_version='dofus3',
                         caster_level=200, reach=reach, distance=distance)


class TheRangeTheGameLetsLengthenTests(_DofusThree):

    def test_the_spell_reference_carries_the_flag_of_the_game_data(self):
        reference = reference_by_spell_id('dofus3', 'Ecaflip')
        self.assertTrue(reference[ROUGH_TONGUE]['modifiable_range'])
        self.assertTrue(all(reference[ROUGH_TONGUE]['modifiable_range']))
        self.assertNotIn('modifiable_range', reference[PLAYFUL_CLAW])

    def test_both_spells_have_a_longest_range_of_six(self):
        tongue = self.spell('Ecaflip', ROUGH_TONGUE)
        claw = self.spell('Ecaflip', PLAYFUL_CLAW)
        self.assertEqual((6, True), (tongue.reach, tongue.modifiable_range))
        self.assertEqual((6, False), (claw.reach, claw.modifiable_range))
        self.assertTrue(deals_damage(tongue) and deals_damage(claw))

    def test_at_ten_cells_a_modifiable_range_of_six_counts_only_with_four_range(self):
        tongue = self.spell('Ecaflip', ROUGH_TONGUE)
        for range_total in (0, 3):
            with self.subTest(range_total=range_total):
                self.assertFalse(in_reach(tongue, RANGED, DISTANCE, range_total))
                self.assertEqual((0, []), self.turn([tongue], range_total, distance=DISTANCE))
        for range_total in (4, 6):
            with self.subTest(range_total=range_total):
                self.assertTrue(in_reach(tongue, RANGED, DISTANCE, range_total))
                total, order = self.turn([tongue], range_total, distance=DISTANCE)
                self.assertGreater(total, 0)
                self.assertEqual({tongue.name}, {name for name, _damage in order})

    def test_at_ten_cells_a_fixed_range_of_six_never_counts(self):
        claw = self.spell('Ecaflip', PLAYFUL_CLAW)
        for range_total in (0, 4, 6, 63):
            with self.subTest(range_total=range_total):
                self.assertFalse(in_reach(claw, RANGED, DISTANCE, range_total))
                self.assertEqual((0, []), self.turn([claw], range_total, distance=DISTANCE))
        self.assertGreater(self.turn([claw], 0)[0], 0)

    def test_a_negative_range_shortens_a_modifiable_spell_down_to_its_shortest_range_only(self):
        tongue = self.spell('Ecaflip', ROUGH_TONGUE)
        self.assertTrue(in_reach(tongue, RANGED, 5, -1))
        self.assertFalse(in_reach(tongue, RANGED, 6, -1))
        self.assertTrue(in_reach(tongue, RANGED, 6, 0))

    def test_a_weapon_reaches_by_its_own_range_only(self):
        bow = WeaponCastable(ModelResultItem(get_structure('dofus3').get_item_by_id(ARCHAIC_BOW)))
        self.assertEqual(8, bow.reach)
        self.assertFalse(getattr(bow, 'modifiable_range', False))
        for range_total in (0, 6):
            with self.subTest(range_total=range_total):
                self.assertEqual([bow], within_reach([bow], RANGED, 8, range_total))
                self.assertEqual([], within_reach([bow], RANGED, 9, range_total))


class AtTwoCellsRangedGivesTheTurnOfBeforeTests(_DofusThree):

    def test_every_cast_counts_as_it_did_before(self):
        for char_class, worn in (('Cra', None), ('Ecaflip', None), ('Osamodas', None), ('Iop', None),
                                 ('Ecaflip', SLEEPHAIRS), ('Osamodas', CAPE_ANAMA)):
            modifiers = item_modifiers_by_spell('dofus3', worn, str(worn)) if worn else None
            spells = castable_spells(char_class, 200, 'dofus3', modifiers=modifiers)
            if worn:
                spells = [castable for castable in spells if castable.spell_id in modifiers]
                self.assertTrue(spells)
            for range_total in (-1, 0, 1, 3, 6):
                for castable in spells:
                    with self.subTest(char_class=char_class, item=worn, range_total=range_total,
                                      spell=castable.name):
                        self.assertEqual(is_melee(castable) is not True,
                                         in_reach(castable, RANGED, MIN_DISTANCE, range_total))

    def test_an_item_that_lengthens_a_melee_spell_lets_it_count_at_two_cells(self):
        modifiers = item_modifiers_by_spell('dofus3', SLEEPHAIRS, str(SLEEPHAIRS))
        plain, worn = (next(castable for castable in castable_spells('Ecaflip', 200, 'dofus3',
                                                                     modifiers=given)
                            if castable.name == FELINE_SPIRIT) for given in (None, modifiers))
        self.assertFalse(in_reach(plain, RANGED, MIN_DISTANCE, 0))
        self.assertTrue(in_reach(worn, RANGED, MIN_DISTANCE, 0))

    def test_the_turn_at_two_cells_is_the_turn_of_before(self):
        for char_class in ('Cra', 'Ecaflip'):
            spells = castable_spells(char_class, 200, 'dofus3')
            stats = _stats(3)
            before = spell_combo._search_best_turn(
                stats, within_reach([_stripped(castable) for castable in spells], RANGED), AP,
                game_version='dofus3', caster_level=200)
            with self.subTest(char_class=char_class):
                self.assertEqual(repr(before), repr(self.turn(spells, 3)))
                self.assertEqual(repr(before), repr(self.turn(spells, 3, distance=MIN_DISTANCE)))


class MixedAndMeleeIgnoreTheDistanceTests(_DofusThree):

    def test_mixed_keeps_every_cast(self):
        spells = castable_spells('Ecaflip', 200, 'dofus3')
        self.assertIs(spells, within_reach(spells, MIXED, DISTANCE, 0))
        self.assertEqual(repr(self.turn(spells, 0, MIXED)),
                         repr(self.turn(spells, 0, MIXED, DISTANCE)))

    def test_melee_keeps_the_same_casts_at_every_distance_and_range(self):
        spells = castable_spells('Ecaflip', 200, 'dofus3')
        plain = [(castable.name, deals_damage(castable)) for castable in within_reach(spells, MELEE)]
        for range_total in (0, 6):
            with self.subTest(range_total=range_total):
                self.assertEqual(plain, [(castable.name, deals_damage(castable)) for castable
                                         in within_reach(spells, MELEE, DISTANCE, range_total)])
        self.assertEqual(repr(self.turn(spells, 0, MELEE)),
                         repr(self.turn(spells, 0, MELEE, DISTANCE)))


class ABuildReadsItsDistanceTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_a_ranged_build_reads_its_stored_distance(self):
        self.assertEqual(DISTANCE, turn_distance(_char({OPTION: RANGED, DISTANCE_OPTION: DISTANCE})))

    def test_an_absent_or_unreadable_distance_reads_two(self):
        for stored in ({}, {DISTANCE_OPTION: None}, {DISTANCE_OPTION: 1}, {DISTANCE_OPTION: 999},
                       {DISTANCE_OPTION: True}, {DISTANCE_OPTION: 'far'}):
            with self.subTest(stored=stored):
                self.assertEqual(MIN_DISTANCE, turn_distance(_char(dict(stored, **{OPTION: RANGED}))))

    def test_mixed_and_melee_read_two_whatever_is_stored(self):
        for reach in (MIXED, MELEE, None):
            with self.subTest(reach=reach):
                self.assertEqual(MIN_DISTANCE,
                                 turn_distance(_char({OPTION: reach, DISTANCE_OPTION: DISTANCE})))

    def test_a_version_whose_search_does_not_seek_range_reads_two(self):
        self.assertEqual(MIN_DISTANCE, turn_distance(
            _char({OPTION: RANGED, DISTANCE_OPTION: DISTANCE}, 'retro')))

    def test_the_distance_is_bounded_by_the_longest_spell_range_of_the_data(self):
        longest = longest_distance('dofus3')
        self.assertEqual(WHOLE_MAP, longest)
        self.assertEqual(longest, read_distance(longest, 'dofus3'))
        self.assertEqual(longest, read_distance(str(longest), 'dofus3'))
        self.assertEqual(MIN_DISTANCE, read_distance(MIN_DISTANCE, 'dofus3'))
        for value in (MIN_DISTANCE - 1, longest + 1, '10.5', '010', '', None, 10.5, False):
            with self.subTest(value=value):
                self.assertIsNone(read_distance(value, 'dofus3'))
