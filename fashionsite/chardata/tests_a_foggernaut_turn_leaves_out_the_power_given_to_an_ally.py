# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Evolution and Hypertension raise the Power of an ally the Foggernaut aims at from one cell away, so the caster's own turn never counts them."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from chardata.spell_reference import get_spell_reference
from chardata.tests import itemscraper_module

MODERN = ('dofus3', 'beta', 'dofus2')
EVOLUTION, HYPERTENSION = 13832, 13868


class AFoggernautsAllyBoostTests(SimpleTestCase):

    def test_the_game_gives_the_power_to_an_ally_from_one_cell_away(self):
        for version in MODERN:
            entries = {entry['id']: entry for entry in get_spell_reference(version)['Foggernaut']}
            for spell_id in (EVOLUTION, HYPERTENSION):
                with self.subTest(version=version, spell=spell_id):
                    self.assertRegex(entries[spell_id]['description']['fr'], r'(?i)sur un allié : augmente (sa|la) puissance')
                    self.assertEqual({1}, {low for low, _high in entries[spell_id]['range']})

    def test_no_table_and_no_turn_counts_either_as_the_casters(self):
        for version in MODERN:
            listed = {spell.spell_id for spell in get_damage_spells_for_version(version)['Foggernaut']}
            cast = {spell.spell_id for spell in castable_spells('Foggernaut', 200, version)}
            with self.subTest(version=version):
                self.assertFalse({EVOLUTION, HYPERTENSION} & (listed | cast))

    def test_the_generator_names_both_in_each_version(self):
        barred = itemscraper_module('generate_damage_spells').NOT_A_SELF_BUFF_BY_VERSION
        for version in MODERN:
            with self.subTest(version=version):
                self.assertLessEqual({EVOLUTION, HYPERTENSION}, set(barred[version]))
