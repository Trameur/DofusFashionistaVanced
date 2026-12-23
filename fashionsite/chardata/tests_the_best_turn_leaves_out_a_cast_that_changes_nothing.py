# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A cast that deals nothing is in the best turn only when the turn is worth less without it: a mask or a drink is cast for a later cast that asks for the state it leaves, never for a boost no hit reads."""
from types import SimpleNamespace

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata.spell_combo import WeaponCastable, best_turn, castable_spells
from fashionistapulp.dofus_constants import NEUTRAL, BaseDamage
from fashionistapulp.structure import set_current_game_version

STATS = dict.fromkeys(
    ('str', 'int', 'cha', 'agi', 'pow', 'dam', 'cridam', 'heals', 'perspedam', 'perweadam', 'permedam',
     'perrandam', 'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'ch', 'final', 'negfinal',
     'pshdam'), 0)
# The Dofus 2 masks that raise % melee, % ranged or pushback damage, which no hit of these turns reads
MASKS = {13388, 13406, 13414}
RETRO = ('retro', 'retrobeta')
DRUNK = 1
PICOLE, LAIT_DE_BAMBOU = 686, 699
BLADE = 'Test Blade'


def _blade():
    return WeaponCastable(SimpleNamespace(
        name=BLADE, ap=4, crit_chance=0, element_maged=None,
        non_crit_hits={NEUTRAL: [BaseDamage(200, 300, 'earth')]},
        crit_hits={NEUTRAL: [BaseDamage(200, 300, 'earth')]}))


def _turns(version, char_class, weapon=False):
    """(stat, ap, castables, order) of the best turn of each of a few characters of this class."""
    set_current_game_version(version)
    spells = castable_spells(char_class, 200, version) + ([_blade()] if weapon else [])
    for stat in ('str', 'int', 'cha', 'agi'):
        for ap in range(6, 13):
            turn = best_turn(dict(STATS, **{stat: 600}), spells, ap, game_version=version, caster_level=200)
            yield stat, ap, spells, [name for name, _damage in turn[1]]


class TheBestTurnLeavesOutACastThatChangesNothingTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def test_a_dofus_2_mask_is_not_cast_for_its_boost_at_mixed_reach_without_pushback(self):
        set_current_game_version('dofus2')
        masks = [spell for spell in castable_spells('Masqueraider', 200, 'dofus2') if spell.spell_id in MASKS]
        self.assertTrue(masks)
        for ap in range(5, 13):
            total, order = best_turn(dict(STATS, str=600), masks + [_blade()], ap, game_version='dofus2',
                                     caster_level=200)
            with self.subTest(ap=ap):
                self.assertGreater(total, 0)
                self.assertEqual({BLADE}, {name for name, _damage in order})

    def test_a_dofus_2_mask_is_cast_only_for_a_later_cast_its_state_lets_through(self):
        cast = set()
        for stat, ap, spells, order in _turns('dofus2', 'Masqueraider', weapon=True):
            by_name = {spell.name: spell for spell in spells}
            for place, name in enumerate(order):
                mask = by_name[name]
                if not mask.is_spell or mask.alternatives or not (mask.gives_states or mask.takes_states):
                    continue
                cast.add(name)
                later = [by_name[other] for other in order[place + 1:] if by_name[other].is_spell]
                with self.subTest(stat=stat, ap=ap, order=order, cast=name):
                    self.assertTrue(any(mask.gives_states & other.needs_states
                                        or mask.takes_states & other.forbids_states for other in later))
        self.assertTrue(cast)

    def test_a_retro_pandawa_with_one_ap_to_spare_does_not_drink(self):
        for version in RETRO:
            set_current_game_version(version)
            spells = castable_spells('Pandawa', 200, version) + [_blade()]
            total, order = best_turn(dict(STATS, str=600), spells, 9, game_version=version, caster_level=200)
            with self.subTest(version=version):
                self.assertGreater(total, 0)
                self.assertEqual([BLADE, BLADE], [name for name, _damage in order])

    def test_a_retro_pandawa_changes_state_only_for_a_later_cast(self):
        for version in RETRO:
            for stat, ap, spells, order in _turns(version, 'Pandawa', weapon=True):
                by_name = {spell.name: spell for spell in spells}
                for place, name in enumerate(order):
                    spell = by_name[name]
                    if spell.spell_id not in (PICOLE, LAIT_DE_BAMBOU):
                        continue
                    later = [by_name[other] for other in order[place + 1:] if by_name[other].is_spell]
                    with self.subTest(version=version, stat=stat, ap=ap, order=order, cast=name):
                        if spell.spell_id == PICOLE:
                            self.assertTrue(any(DRUNK in other.needs_states for other in later))
                        else:
                            self.assertTrue(any(DRUNK in other.forbids_states for other in later))
