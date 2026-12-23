# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch Masqueraider turn at melee reach with a cast counted under the Psychopath mask gains the % melee damage the mask lends its caster for as long as it is on."""
from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.spell_combo import (best_turn, castable_spells, raised_by_assumed_states, relies_on_assumed_states,
                                  touch_spell_module)
from chardata.tests import itemscraper_module
from chardata.turn_reach import MELEE, MIXED, RANGED
from fashionistapulp.structure import set_current_game_version

VERSIONS = ('touch', 'touchbeta')
MASK, OTHER_MASKS = 6117, {6121, 6129}
FURIA, CAPER, SUPPORT = 6115, 6105, 6133
STATS = dict.fromkeys(('int', 'cha', 'str', 'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam',
                       'permedam', 'perrandam', 'neutdam', 'earthdam', 'firedam', 'waterdam', 'airdam', 'pshdam',
                       'ch'), 0)
STATS.update({'agi': 800, 'dam': 30, 'hp': 3500})


class TheMaskTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def _spells(self, version, level=200):
        set_current_game_version(version)
        return castable_spells('Masqueraider', level, version)

    def test_the_tables_carry_the_percent_of_each_rank_of_this_mask_alone(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual({MASK: {'levels_req': [85, 85, 85, 85, 135, 185],
                                         'lends': {'permedam': [4, 4, 6, 6, 8, 10]}}},
                                 touch_spell_module(version).TOUCH_ASSUMED_STATE_BOOSTS)

    def test_the_reader_takes_what_lasts_as_long_as_the_state_and_not_the_allies_share(self):
        reader = itemscraper_module('get_spells_touch')

        def row(effect, mask, **over):
            return dict({'effectId': effect, 'targetMask': mask, 'triggers': 'I', 'duration': -1, 'diceNum': 10,
                         'diceSide': 0, 'value': 0, 'rawZone': 'P'}, **over)

        books = {1: [row(950, 'C', value=5), row(2800, 'C'), row(2800, 'a,b14', duration=2),
                     row(2812, 'C', duration=2)],
                 2: [row(97, 'A'), row(112, 'C,*E5', duration=2)]}
        spells = {str(sid): {'id': sid, 'nameId': 'S', 'spellLevels': [sid]} for sid in books}
        levels = {str(sid): {'effects': rows, 'criticalEffect': [], 'minPlayerLevel': 1} for sid, rows in books.items()}
        breed = next(iter(reader.CLASS_ID_TO_NAME))
        self.assertEqual({1: {'levels_req': [1], 'lends': {'permedam': [10]}}}, reader.assumed_state_boosts(
            {str(breed): {'breedSpellsId': [1, 2]}}, spells, levels))

    def test_only_a_melee_turn_is_raised_and_once(self):
        for version in VERSIONS:
            spells = self._spells(version)
            for reach, gained in ((MELEE, 10), (RANGED, 0), (MIXED, 0)):
                with self.subTest(version=version, reach=reach):
                    raised = raised_by_assumed_states(STATS, spells, 200, version, reach)
                    self.assertEqual((gained, gained), (raised['perspedam'], raised['perweadam']))

    def test_the_percent_is_the_one_of_the_rank_the_character_knows(self):
        for level, gained in ((84, 0), (85, 6), (135, 8), (184, 8), (185, 10)):
            with self.subTest(level=level):
                raised = raised_by_assumed_states(STATS, self._spells('touch', level), level, 'touch', MELEE)
                self.assertEqual(gained, raised['perspedam'])

    def test_a_turn_without_a_cast_under_the_mask_does_not_rely_on_it(self):
        spells = self._spells('touch')
        names = {spell.spell_id: spell.name for spell in spells}
        for order, relies in (((SUPPORT,), False), ((SUPPORT, FURIA), False), ((FURIA, SUPPORT), True),
                              ((CAPER, CAPER), True)):
            with self.subTest(order=order):
                self.assertEqual(relies, relies_on_assumed_states(spells, [(names[spell], 1.0) for spell in order]))

    def test_no_turn_casts_a_mask(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertFalse(({MASK} | OTHER_MASKS) & {spell.spell_id for spell in self._spells(version)})

    def test_the_best_melee_turn_gains_the_percent(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                spells = self._spells(version)
                raised = raised_by_assumed_states(STATS, spells, 200, version, MELEE)
                totals = [best_turn(stats, spells, 12, game_version=version, caster_level=200, reach=MELEE)[0]
                          for stats in (STATS, raised)]
                self.assertAlmostEqual(1.1, totals[1] / totals[0], places=2)
