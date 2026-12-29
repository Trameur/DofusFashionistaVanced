# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A trap or another mark set off in a turn takes no % melee or ranged, dealt or resisted, as on its spell card."""
from django.test import SimpleTestCase

from chardata.spell_combo import castable_spells, same_turn
from chardata.targets import Target
from chardata.turn_reach import DEALT_AT, MELEE, RANGED, at_reach
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
MARKERS = ('Sram', 'Cra', 'Enutrof', 'Rogue')


def _stats(version, **more):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update({'str': 350, 'int': 280, 'cha': 240, 'agi': 460, 'dam': 14, 'hp': 3600, 'ap': 12})
    stats.update(more)
    return stats


def _target(version, received):
    return Target(version=version, percent=(5, 10, 15, 20, 0), flat=(5, 0, 10, 0, 20), received=received,
                  is_player=True)


class MarksAndReachPercentsTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _damage(self, version, char_class, reach, percent, target=None):
        """({(mark, its mover): the damage the mark adds}, {mover: its own damage})."""
        spells = castable_spells(char_class, 200, version)
        stats = at_reach(_stats(version, **{DEALT_AT[reach]: percent}), reach, version)

        def last(*names):
            return same_turn(stats, spells, 40, [(name, 0) for name in names], game_version=version,
                             target=target)[-1][1]
        marked, direct = {}, {}
        for mark in spells:
            if not getattr(mark, 'mark', None):
                continue
            for mover in spells:
                if mover is mark or not (getattr(mover, 'removes', None) or {}).get(mark.mark['trigger']):
                    continue
                direct[mover.name] = last(mover.name)
                marked[mark.name, mover.name] = last(mark.name, mover.name) - direct[mover.name]
        return marked, direct

    def test_the_builds_percent_raises_the_move_and_not_what_it_sets_off(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for char_class in MARKERS:
                for reach in (MELEE, RANGED):
                    marked, direct = self._damage(version, char_class, reach, 0)
                    raised, faster = self._damage(version, char_class, reach, 30)
                    self.assertTrue(any(value > 1 for value in marked.values()))
                    for pair, value in marked.items():
                        with self.subTest(version=version, pair=pair, reach=reach):
                            self.assertAlmostEqual(value, raised[pair], places=6)
                    for name, value in direct.items():
                        with self.subTest(version=version, move=name, reach=reach):
                            self.assertAlmostEqual(value * 1.3, faster[name], places=6)

    def test_the_targets_melee_and_ranged_resistances_leave_it_whole(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for reach in (MELEE, RANGED):
                bare, _direct = self._damage(version, 'Sram', reach, 0, _target(version, (0, 0, 0)))
                tough, _direct = self._damage(version, 'Sram', reach, 0, _target(version, (40, 40, 0)))
                self.assertTrue(any(value > 1 for value in bare.values()))
                for pair, value in bare.items():
                    with self.subTest(version=version, pair=pair, reach=reach):
                        self.assertAlmostEqual(value, tough[pair], places=6)
