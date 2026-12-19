# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro turn tells the damage over turns from the cast's own, keeps a critical-only row off the plain hit and reads every fixed buff."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, best_turn, castable_spells

VERSIONS = ('retro', 'retrobeta')
WATER_HIT, FIXED_DAMAGE, FIXED_CRITICAL, STRENGTH_STEAL = 96, 112, 115, 271

#: Their damage rows carry a duration, and their cards say "plusieurs tours" or name a poison
OVER_TURNS = {119, 164, 196, 181, 66}

#: {spell id: {stat: value at the last rank}}
FIXED_BUFFS = {180: {'dam': 60}, 104: {'ch': 10}, 75: {'ch': 10}, 99: {'dam': 10}, 447: {'dam': 8},
               145: {'dam': 3}, 701: {'dam': 11, 'ch': 11},
               8: {'str': 20}, 68: {'str': 25, 'agi': 25}, 432: {'agi': 20}}
#: Amplification, Compulsion, Guide de Bravoure and Perception roll theirs, Boite de Pandore draws it
ROLLED = (148, 144, 147, 113, 47)

REKOP, CRITICAL_SHOT = 114, 162

_STATS = {'str': 0, 'int': 400, 'cha': 0, 'agi': 0, 'pow': 0, 'dam': 0, 'cridam': 0, 'heals': 0,
          'perspedam': 0, 'perweadam': 0, 'permedam': 0, 'perrandam': 0, 'earthdam': 0,
          'firedam': 0, 'waterdam': 0, 'airdam': 0, 'neutdam': 0, 'ch': 0, 'final': 0,
          'negfinal': 0, 'pshdam': 0, 'ap': 8}


def _spells(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
            for spell in spells}


def _reader():
    from chardata.tests import itemscraper_module
    return itemscraper_module('get_spells_retro')


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _row(effect, dice='0d0+7', chance=0, duration=0):
    return [dice, None, None, chance, duration, 'P', effect]


class TheReaderTests(SimpleTestCase):

    def _decoded(self, normal, critical=()):
        return _reader().decode_level([list(critical), list(normal)])

    def test_a_row_only_the_critical_list_has_does_not_land_on_a_plain_hit(self):
        decoded = self._decoded([_row(127)], [_row(WATER_HIT)])
        self.assertEqual({'water': (None, (7, 7))}, decoded)

    def test_a_level_with_no_plain_list_keeps_its_critical_rows_on_both(self):
        self.assertEqual({'water': ((7, 7), (7, 7))}, self._decoded([], [_row(WATER_HIT)]))

    def test_a_damage_row_with_a_duration_lands_over_turns(self):
        reader = _reader()
        self.assertEqual({'water'}, reader._over_turns([[[], [_row(WATER_HIT, duration=3)]]], 1))
        self.assertEqual(set(), reader._over_turns([[[], [_row(WATER_HIT)]]], 1))
        with self.assertRaises(SystemExit):
            reader._over_turns([[[], [_row(WATER_HIT)]], [[], [_row(WATER_HIT, duration=3)]]], 1)

    def test_a_fixed_buff_is_one_the_game_neither_rolls_nor_draws(self):
        reader = _reader()
        for row, rolled in ((_row(FIXED_DAMAGE), set()),
                            (_row(FIXED_DAMAGE, dice='1d5+0'), {'buff_dam'}),
                            (_row(FIXED_CRITICAL, chance=50), {'buff_ch'})):
            with self.subTest(row=row):
                self.assertEqual(rolled, reader._rolled_buffs([[[], [row]]]))

    def test_a_characteristic_steal_raises_its_caster(self):
        self.assertEqual({'buff_str': ((7, 7), (7, 7))}, self._decoded([_row(STRENGTH_STEAL)]))


class TheRetroTablesTests(SimpleTestCase):

    def test_damage_over_turns_is_told_apart_from_the_hit_of_the_cast(self):
        for version in VERSIONS:
            late = {spell_id: spell for spell_id, spell in _spells(version).items()
                    if 'later_turn' in spell.delayed.values()}
            self.assertEqual(OVER_TURNS, set(late), version)
            for spell in late.values():
                for rank in range(6):
                    with self.subTest(version=version, spell=spell.name, rank=rank):
                        castable = Castable(spell, rank, crit=False)
                        self.assertEqual({id(hit) for hit in castable.hits},
                                         set(castable.late_by_effect)
                                         & {id(hit) for hit in castable.hits})
                        self.assertEqual({'later_turn'}, set(castable.late_by_effect.values()))

    def test_the_fixed_buffs_reach_the_caster_and_the_rolled_ones_stay_out(self):
        for version in VERSIONS:
            spells = _spells(version)
            for spell_id, gained in FIXED_BUFFS.items():
                with self.subTest(version=version, spell=spell_id):
                    deltas = Castable(spells[spell_id], 5, crit=False).buff_deltas(1)
                    self.assertEqual(gained, {stat: deltas.get(stat) for stat in gained})
            for spell_id in ROLLED:
                with self.subTest(version=version, spell=spell_id):
                    tokens = spells[spell_id].effects.elements if spell_id in spells else []
                    self.assertFalse({'buff_dam', 'buff_ch'} & set(tokens))

    def test_critical_shots_power_comes_with_a_critical_alone(self):
        for version in VERSIONS:
            shot = _spells(version)[CRITICAL_SHOT]
            with self.subTest(version=version):
                self.assertNotIn('pow', Castable(shot, 5, crit=False).buff_deltas(1))
                self.assertEqual(50, Castable(shot, 5, crit=True).buff_deltas(1)['pow'])

    def test_a_hit_only_a_critical_lands_is_worth_its_odds(self):
        for version in VERSIONS:
            _in_version(self, version)
            rekop, landed = (next(castable for castable in castable_spells(
                'Ecaflip', 200, version, crit=crit) if castable.spell_id == REKOP)
                for crit in (False, True))
            with self.subTest(version=version):
                self.assertEqual([[]], rekop.plain_alternatives)
                sure = best_turn(_STATS, [landed], landed.cost, crit=True,
                                 game_version=version)[0]
                mean = best_turn(_STATS, [rekop], rekop.cost, game_version=version)[0]
                self.assertGreater(sure, 0)
                self.assertTrue(rekop.lands_on_a_critical_only)
                self.assertEqual(2, rekop.crit_rate, 'a critical one time in two')
                self.assertAlmostEqual(0.5, mean / sure, 2)
