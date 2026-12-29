# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two marks laid before the moves that set them off stay under the bound of the search."""
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spell_combo
from chardata.spell_combo import best_turn, castable_spells
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')


class WaitingMarksBoundTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _turn(self, version, trap, mover, ap, scores=spell_combo.CEILING_SCORES):
        caches['best_turn'].clear()
        stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
        stats.update({'trapdam': 11, 'str': 150, 'cha': 150, 'hp': 3300, 'ap': ap})
        spells = [spell for spell in castable_spells('Sram', 200, version) if spell.name in (trap, mover)]
        with mock.patch.object(spell_combo, 'CEILING_SCORES', scores):
            return best_turn(stats, spells, ap, game_version=version)

    def test_the_bounded_search_keeps_the_turn_the_whole_search_finds(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for trap, mover, ap in (('Lethal Trap', 'Fear', 10), ('Miry Trap', 'Perquisition', 10),
                                    ('Miry Trap', 'Waylaying', 12)):
                whole = self._turn(version, trap, mover, ap, -1)
                bounded = self._turn(version, trap, mover, ap)
                with self.subTest(version=version, trap=trap):
                    self.assertEqual([trap, trap, mover, mover], [name for name, _damage in whole[1]])
                    self.assertEqual([name for name, _damage in whole[1]], [name for name, _damage in bounded[1]])
                    self.assertAlmostEqual(whole[0], bounded[0], places=6)
