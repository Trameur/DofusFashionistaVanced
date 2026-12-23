# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The % spell, melee and ranged damage and the Touch pushback damage a spell puts on its caster count in the turn: effects 2812, 2800, 2804 and 414 of the client."""
import copy
from unittest import mock

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, best_turn, boostable_stats, castable_spells
from chardata.tests import itemscraper_module
from chardata.turn_reach import HIT_REACH, MELEE, RANGED

# {version: {spell id: what its last rank adds to its caster}}
RAISED = {
    'dofus2': {13087: {'perspedam': 20}, 12743: {'perspedam': 10}, 13388: {'permedam': 10},
               13406: {'perrandam': 10}},
    'dofus3': {32475: {'perrandam': 20}, 13388: {'permedam': 10}, 13406: {'perrandam': 10},
               31113: {'permedam': 5}},
    'touch': {7117: {'perspedam': 3}, 3202: {'dam': 25, 'pshdam': 40},
              6097: {'pshdam': 40}},
}
RAISED['touchbeta'] = RAISED['touch']
RAISED['beta'] = RAISED['dofus3']
DOFUS_3 = ('dofus3', 'beta')
SENTINEL, POLTROON_MASK, EXALTATION = 13087, 13406, 7117
PSYCHOPATH_MASK, FANGS_OF_BOOWOLF, DOFUS_3_SENTINEL, BERSERK, EBONY_DOFUS = 13388, 31113, 32475, 12743, 18645
MASKS = {13388, 13406, 13414}
CARNAVALO = 18651
NEW_CHARACTERISTICS = {120: 'buff_perrandam', 123: 'buff_perspedam', 125: 'buff_permedam'}
STATS = dict({key: 0 for key in (
    'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam', 'permedam', 'perrandam',
    'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'pshdam')},
    str=800, int=100, cha=100, agi=100, dam=30, ch=20, hp=3500)


def _spells(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
            for spell in spells}


def _turn(char_class, reach=None, without=(), version='dofus2', ap=12, unmasked=()):
    stats = dict(STATS, **({HIT_REACH: reach} if reach else {}))
    spells = [_without_mask(spell) if spell.spell_id in unmasked else spell
              for spell in castable_spells(char_class, 200, version) if spell.spell_id not in without]
    return best_turn(stats, spells, ap, game_version=version, caster_level=200,
                     **({'reach': reach} if reach else {}))[0]


def _without_mask(castable):
    """The cast at the hit it lands whatever mask its caster wears."""
    plain = copy.copy(castable)
    plain.held_views = {}
    return plain


def _without_buffs(castable):
    bare = copy.copy(castable)
    bare.buffs = bare.every_buff = []
    return bare


class TheBoostsOfTheTablesTests(SimpleTestCase):

    def test_each_spell_raises_what_its_client_rows_say(self):
        for version, by_spell in RAISED.items():
            spells = _spells(version)
            for spell_id, raised in by_spell.items():
                spell = spells[spell_id]
                with self.subTest(version=version, spell=spell.name):
                    castable = Castable(spell, len(spell.level_req) - 1, crit=False)
                    self.assertEqual(raised, castable.buff_deltas(1))

    def test_a_boost_cast_once_a_fight_never_stacks(self):
        self.assertEqual(1, _spells('touch')[EXALTATION].stacks)

    def test_an_ally_can_raise_the_spell_damage_where_a_spell_does(self):
        for version in ('dofus2', 'touch', 'touchbeta'):
            self.assertIn('perspedam', boostable_stats(version))
        self.assertNotIn('perspedam', boostable_stats('retro'))


    def test_the_dofus_3_sentinel_stands_once_though_its_loss_per_mp_used_stacks_ten_times(self):
        for version in DOFUS_3:
            with self.subTest(version=version):
                self.assertEqual(1, _spells(version)[DOFUS_3_SENTINEL].stacks)

    def test_the_ebony_dofus_boosts_the_reach_not_attacked_with_so_its_poison_adds_no_row(self):
        for version in DOFUS_3:
            with self.subTest(version=version):
                self.assertFalse({'buff_permedam', 'buff_perrandam'}
                                 & set(_spells(version)[EBONY_DOFUS].effects.elements))

    def test_berserk_is_counted_with_the_life_of_its_caster_alone(self):
        for version in DOFUS_3:
            with self.subTest(version=version):
                self.assertNotIn(BERSERK, _spells(version))


class TheTurnTests(SimpleTestCase):

    def test_a_dofus_3_percent_boost_counts_at_its_own_reach_alone(self):
        for version in DOFUS_3:
            for char_class, spell_id, ap, counted, unmasked in (
                    ('Cra', DOFUS_3_SENTINEL, 10, RANGED, ()),
                    ('Masqueraider', POLTROON_MASK, 12, RANGED, {CARNAVALO}),
                    ('Masqueraider', PSYCHOPATH_MASK, 8, MELEE, ())):
                for reach in (MELEE, RANGED):
                    with self.subTest(version=version, spell=spell_id, reach=reach):
                        gained = (_turn(char_class, reach, version=version, ap=ap, unmasked=unmasked)
                                  - _turn(char_class, reach, {spell_id}, version, ap, unmasked))
                        self.assertEqual(reach == counted, gained > 0.01)

    def test_the_boost_of_fangs_of_boowolf_leaves_its_own_hit_alone(self):
        stats = dict(STATS, **{HIT_REACH: MELEE})
        for version in DOFUS_3:
            with self.subTest(version=version):
                fangs = [spell for spell in castable_spells('Osamodas', 200, version)
                         if spell.spell_id == FANGS_OF_BOOWOLF]
                one = best_turn(stats, fangs, fangs[0].cost, game_version=version, reach=MELEE)[0]
                self.assertAlmostEqual(
                    one, best_turn(dict(stats, permedam=0), [_without_buffs(fangs[0])], fangs[0].cost,
                                   game_version=version, reach=MELEE)[0])

    def test_sentinel_opens_a_strength_cra_turn(self):
        self.assertGreater(_turn('Cra'), _turn('Cra', without={SENTINEL}))

    def test_the_ranged_mask_counts_in_a_ranged_turn_and_not_in_a_melee_one(self):
        for reach, counts in ((RANGED, True), (MELEE, False)):
            with self.subTest(reach=reach):
                gained = (_turn('Masqueraider', reach, ap=10, unmasked={CARNAVALO})
                          - _turn('Masqueraider', reach, {POLTROON_MASK}, ap=10, unmasked={CARNAVALO}))
                self.assertEqual(counts, gained > 0.01)

    def test_a_ranged_turn_gains_more_from_the_carnavalo_of_a_psychopath_mask_than_from_the_ranged_mask(self):
        for version, ap in (('dofus3', 12), ('beta', 12), ('dofus2', 10)):
            with self.subTest(version=version):
                self.assertGreater(_turn('Masqueraider', RANGED, {POLTROON_MASK}, version, ap),
                                   _turn('Masqueraider', RANGED, version=version, ap=ap, unmasked={CARNAVALO}))

    def test_a_turn_puts_on_one_mask_since_each_ends_the_boost_of_the_one_before(self):
        masks = [spell for spell in castable_spells('Masqueraider', 200, 'dofus2') if spell.spell_id in MASKS]
        self.assertEqual(MASKS, {spell.spell_id for spell in masks})
        for first in masks:
            for then in masks:
                with self.subTest(first=first.name, then=then.name):
                    self.assertTrue(first.gives_states & then.forbids_states)


class TheReadersTests(SimpleTestCase):

    def test_the_dofus_2_reader_takes_them_on_the_caster_alone(self):
        generator = itemscraper_module('generate_damage_spells')

        def token(characteristic, mask):
            return generator._stat_buff_token({'target_mask': mask, 'effect_metadata': {
                'characteristic': characteristic, 'bonus_type': 1, 'description': {'en': '#1% damage'}}})

        table = generator.CASTER_BUFF_CHARACTERISTICS_BY_VERSION
        with mock.patch.object(generator, 'CASTER_BUFF_CHARACTERISTICS', table['dofus2']):
            for characteristic, expected in NEW_CHARACTERISTICS.items():
                with self.subTest(characteristic=characteristic):
                    self.assertEqual(expected, token(characteristic, 'C'))
                    self.assertIsNone(token(characteristic, 'a'))

    def test_the_touch_reader_takes_them_on_the_caster_alone(self):
        reader = itemscraper_module('get_spells_touch')

        def read(effect, mask):
            return reader.collect_damage([{'effectId': effect, 'diceNum': 10, 'diceSide': 0, 'value': 0,
                                           'targetMask': mask, 'rawZone': 'P', 'triggers': 'I'}])

        for effect, token in ((414, 'buff_pshdam'), (2800, 'buff_permedam'), (2804, 'buff_perrandam'),
                              (2812, 'buff_perspedam')):
            with self.subTest(effect=effect):
                self.assertEqual({token: (10, 10, None)}, read(effect, 'C'))
                self.assertEqual({}, read(effect, 'a'))
