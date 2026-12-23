# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro boost the game rolls raises its caster by the mean of its roll, on every spell that has one."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, castable_spells

VERSIONS = ('retro', 'retrobeta')

#: {spell id: (lowest, highest)} at rank 6 off a critical hit, the client's rows of effect 112
ROLLED = {148: (11, 12), 144: (9, 16), 147: (5, 10), 113: (6, 11)}


class ARetroRolledBoostTests(SimpleTestCase):

    def test_the_damage_boosts_count_the_mean_of_their_roll(self):
        for version in VERSIONS:
            spells = {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
                      for spell in spells}
            for spell_id, (low, high) in ROLLED.items():
                with self.subTest(version=version, spell=spell_id):
                    self.assertEqual((low + high) / 2.0,
                                     Castable(spells[spell_id], 5, crit=False).buff_deltas(1)['dam'])

    def test_the_turn_can_cast_each_of_them(self):
        for version in VERSIONS:
            cast = {castable.spell_id for char_class in ('Iop', 'Ecaflip')
                    for castable in castable_spells(char_class, 200, version)}
            self.assertLessEqual(set(ROLLED), cast, version)
