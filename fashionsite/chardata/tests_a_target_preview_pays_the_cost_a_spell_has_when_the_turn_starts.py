# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The one cast shown on a target is the first cast of the spell, at the AP it costs where its counter starts."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells, first_cost, least_cost, one_cast_damage, same_turn
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta')


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update({'str': 300, 'int': 300, 'cha': 300, 'agi': 300, 'pow': 40, 'hp': 3500, 'ap': 12})
    return stats


class PreviewCostTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_a_spell_reading_a_counter_shows_its_first_cast(self):
        dearer = set()
        for version in VERSIONS:
            set_current_game_version(version)
            stats = _stats(version)
            for char_class in get_damage_spells_for_version(version):
                if char_class == 'default':
                    continue
                for castable in castable_spells(char_class, 200, version):
                    if not getattr(castable, 'counter_views', None):
                        continue
                    if first_cost(castable) > least_cost(castable):
                        dearer.add(version)
                    first = same_turn(stats, [castable], 40, [(castable.name, 0)], game_version=version)
                    with self.subTest(version=version, spell=castable.name):
                        self.assertAlmostEqual(first[0][1] if first else 0.0,
                                               sum(one_cast_damage(stats, castable, game_version=version)), places=6)
        self.assertLessEqual({'dofus3', 'beta'}, dearer)
