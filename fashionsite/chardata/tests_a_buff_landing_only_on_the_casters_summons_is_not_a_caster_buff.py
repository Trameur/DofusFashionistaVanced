# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A characteristic buff whose target mask names only the caster's own summons is not the caster's."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import best_turn, castable_spells
from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY

HIGH_ENERGY_SHOT = 12554
FAVOURITISM = 12618
NATURE_PRESERVE = 18656
ANIMAL_TANDEM = 18535
SUMMONING_CLAW = 12856
INEBRIATION = 12826


def _scraper(name):
    from chardata.tests import itemscraper_module
    return itemscraper_module(name)


def _effect(characteristic, mask, description='#1{{~1~2 to }}#2 Power'):
    return {'effect_id': 138, 'dice': {'min': 50, 'max': 0}, 'target_mask': mask,
            'triggers': 'I', 'duration': 1, 'delay': 0, 'order': 1, 'flags': 79,
            'effect_metadata': {'category': 0, 'characteristic': characteristic, 'bonus_type': 1,
                                'description': {'en': description}}}


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _by_id(version):
    return {spell.spell_id: spell
            for spells in get_damage_spells_for_version(version).values() for spell in spells}


def _buff_rows(spell):
    return [str(element) for element in spell.effects.elements if str(element).startswith('buff')]


class TheGeneratorReadsTheOwnSummonsMaskTests(SimpleTestCase):

    def test_p_with_ally_or_summon_letters_is_not_a_caster_buff(self):
        generator = _scraper('generate_damage_spells')
        self.assertIsNone(generator._stat_buff_token(
            _effect(107, 'a,P', 'Increases final damage inflicted by #1%')))
        self.assertIsNone(generator._stat_buff_token(_effect(25, 'i,P,F5789,F5790,*E1661')))
        self.assertIsNone(generator._stat_buff_token(_effect(25, 'a,P,U')))

    def test_p_with_h_is_the_summoner_and_stays_a_caster_buff(self):
        generator = _scraper('generate_damage_spells')
        self.assertEqual('buff_pow', generator._stat_buff_token(_effect(25, 'h,P')))
        self.assertEqual('buff_pow', generator._stat_buff_token(_effect(25, 'P,h')))

    def test_masks_without_p_are_unchanged(self):
        generator = _scraper('generate_damage_spells')
        for mask in ('C', 'a', 'C,a', 'a,p', 'A,a,p'):
            self.assertEqual('buff_pow', generator._stat_buff_token(_effect(25, mask)), mask)


class TheShippedDofus2TableTests(SimpleTestCase):

    def test_the_osamodas_summon_buffs_are_gone(self):
        _in_version(self, 'dofus2')
        by_id = _by_id('dofus2')
        for spell_id in (HIGH_ENERGY_SHOT, FAVOURITISM, NATURE_PRESERVE):
            self.assertNotIn(spell_id, by_id)

    def test_the_buffs_that_land_on_the_caster_stay(self):
        _in_version(self, 'dofus2')
        by_id = _by_id('dofus2')
        for spell_id in (ANIMAL_TANDEM, SUMMONING_CLAW, INEBRIATION):
            self.assertIn('buff_pow', _buff_rows(by_id[spell_id]), spell_id)

    def test_high_energy_shot_is_not_in_the_osamodas_200_turn(self):
        _in_version(self, 'dofus2')
        spells = castable_spells('Osamodas', 200, 'dofus2')
        self.assertNotIn('High-Energy Shot', [spell.name for spell in spells])
        stats = dict.fromkeys(STAT_NAME_TO_KEY.values(), 0)
        stats.update({'int': 1000, 'pow': 100, 'ap': 12})
        _total, order = best_turn(stats, spells, 12, game_version='dofus2', caster_level=200)
        self.assertTrue(order)
        self.assertNotIn('High-Energy Shot', [name for name, _damage in order])
