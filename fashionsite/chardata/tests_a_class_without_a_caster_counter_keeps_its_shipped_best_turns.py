# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Carrying a caster counter through the turn leaves the best turns of the classes without one as shipped."""
from django.test import SimpleTestCase

from chardata.management.commands import store_default_elements as defaults
from chardata.spell_combo import castable_spells, turn_counters
from chardata.version_compat import classes_with_data
from fashionistapulp.dofus_constants import CHARACTER_CLASSES

VERSIONS = ('dofus3', 'beta')
TOP_LEVEL = 200
TURN_TOLERANCE = 0.05


def _classes(game_version):
    return classes_with_data(CHARACTER_CLASSES, game_version)


class OnlyAClassSteppingACounterCarriesOneTests(SimpleTestCase):

    def test_the_bellaphone_and_the_sram_alone_carry_a_caster_counter(self):
        for game_version in VERSIONS:
            carrying = {char_class for char_class in _classes(game_version)
                        if turn_counters(castable_spells(char_class, TOP_LEVEL, game_version))}
            with self.subTest(game_version=game_version):
                self.assertEqual({'Bellaphone', 'Sram'}, carrying)

    def test_the_sram_reads_its_trap_counters_on_pitfall_and_perfidy_alone(self):
        for game_version in VERSIONS:
            with self.subTest(game_version=game_version):
                self.assertEqual(['Perfidy', 'Pitfall'], sorted(
                    castable.name for castable in castable_spells('Sram', TOP_LEVEL, game_version)
                    if castable.counter or castable.counter_moves or getattr(castable, 'counter_views', None)))

    def test_no_other_class_casts_a_spell_reading_or_stepping_one(self):
        for game_version in VERSIONS:
            for char_class in _classes(game_version):
                if char_class in ('Bellaphone', 'Sram'):
                    continue
                with self.subTest(game_version=game_version, char_class=char_class):
                    self.assertEqual([], [castable.name for castable in
                                          castable_spells(char_class, TOP_LEVEL, game_version)
                                          if castable.counter or castable.counter_moves
                                          or getattr(castable, 'counter_views', None)])


class TheirBestTurnsAreTheShippedOnesTests(SimpleTestCase):

    def test_every_element_turn_at_the_top_level_matches_the_stored_table(self):
        for game_version in VERSIONS:
            stored = defaults.stored_table(game_version)['classes']
            gear = defaults.gear_line(game_version, TOP_LEVEL)
            for char_class in _classes(game_version):
                if char_class == 'Bellaphone':
                    continue
                turns = defaults.element_turns(game_version, char_class, gear, TOP_LEVEL)
                shipped = stored[char_class][str(TOP_LEVEL)]['turns']
                for element, (turn, _orders) in turns.items():
                    with self.subTest(game_version=game_version, char_class=char_class,
                                      element=element):
                        self.assertAlmostEqual(shipped[element], turn, delta=TURN_TOLERANCE)
