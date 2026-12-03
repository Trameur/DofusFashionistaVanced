# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A buff row gated on one Bellaura lineage is not the caster's on every Bellaphone."""

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import buffs_in_force, castable_spells
from chardata.spell_reference import get_spell_reference
from chardata.tests import itemscraper_module

OVATION = 33238

LINEAGES = (11, 12, 13, 14, 15, 16)


def _power_row(mask):
    return {'effect_id': 138, 'target_mask': mask, 'dice': {'min': 80, 'max': 0},
            'triggers': 'I', 'order': 2,
            'effect_metadata': {'characteristic': 25, 'bonus_type': 1,
                                'description': {'en': '#1{{~1~2 to }}#2 Power'}}}


def _probe(power_mask, other_masks):
    effects = [_power_row(power_mask)]
    effects += [{'effect_id': 752, 'target_mask': mask, 'dice': {'min': 40, 'max': 0},
                 'triggers': 'I', 'order': 3 + index, 'effect_metadata': {}}
                for index, mask in enumerate(other_masks)]
    return {'ankama_id': 1, 'levels': [{'effects': effects, 'critical_effects': []}]}


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


class OneLineageBuffTests(SimpleTestCase):

    def test_a_power_row_on_one_aura_among_six_is_dropped(self):
        module = itemscraper_module('generate_damage_spells')
        others = ['a,HCH{%d}' % aura for aura in LINEAGES if aura != 14]
        spell = _probe('a,HCH{14}', others)
        self.assertEqual([], module._extract_stat_buff_rows(spell, 1))

    def test_a_power_row_on_every_aura_the_spell_names_is_kept(self):
        module = itemscraper_module('generate_damage_spells')
        every = 'a,HCH{%s}' % ','.join(str(aura) for aura in LINEAGES)
        spell = _probe(every, ['a,A,ICH{%s}' % ','.join(str(aura) for aura in LINEAGES)])
        self.assertEqual(['buff_pow'], [row['token'] for row in
                                        module._extract_stat_buff_rows(spell, 1)])

    def test_a_power_row_without_an_aura_gate_is_kept(self):
        module = itemscraper_module('generate_damage_spells')
        spell = _probe('C', ['a,HCH{11}'])
        self.assertEqual(['buff_pow'], [row['token'] for row in
                                        module._extract_stat_buff_rows(spell, 1)])

    def test_ovation_power_is_not_counted_on_the_beta(self):
        _in_version(self, 'beta')
        ids = {spell.spell_id for spells in get_damage_spells_for_version('beta').values()
               for spell in spells}
        self.assertNotIn(OVATION, ids)
        self.assertNotIn('Ovation', [castable.name for castable in
                                     castable_spells('Bellaphone', 200, 'beta')])
        self.assertEqual({}, buffs_in_force('Bellaphone', 200, 'beta', {'Ovation': 'n4'}))

    def test_ovation_still_says_it_applies_the_bellauras_effects(self):
        entry = next(entry for entries in get_spell_reference('beta').values()
                     for entry in entries if entry.get('id') == OVATION)
        self.assertIn("bellaura's effects", entry['description']['en'].lower())
