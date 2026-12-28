# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""At a cap of the game, the breakdown of a total has a row for what the cap takes, so its rows make the total."""

from types import SimpleNamespace

from django.utils import translation

from chardata.complete_build_fixtures import CompleteBuildTestCase
from chardata.solution import get_solution
from chardata.solution_result import stat_sources
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.structure import get_structure, set_current_game_version


class TheCapInTheBreakdownTests(CompleteBuildTestCase):

    def solution(self, wanted):
        """A build whose pieces and base make at least wanted MP before the cap."""
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        structure = get_structure('dofus3')
        stat = structure.get_stat_by_key('mp').id
        items, left = [], wanted - 3
        for kind in ('Boots', 'Cloak', 'Hat', 'Amulet', 'Belt', 'Shield'):
            found = next((item for item in structure.types[200][kind]
                          if dict(item.stats).get(stat, 0) == 1 and not item.removed and item.ankama_id), None)
            if found and left > 0:
                items.append(found)
                left -= 1
        self.assertLessEqual(left, 0, 'the catalogue has too few pieces with MP')
        char = self._build('dofus3', items, 'Iop', 200, {name: 0 for name, _key in STATS_NAMES}, {},
                           {'ap_exo': False, 'mp_exo': False, 'range_exo': False})
        return get_solution(char)

    def rows(self, result):
        with translation.override('en'):
            return stat_sources(result)['mp']

    def capped(self, cap):
        result = self.solution(5)
        whole = sum(row['value'] for row in self.rows(result))
        result.stat_caps = {'mp': {'cap': cap, 'over': max(0, whole - cap)}}
        return whole, self.rows(result)

    def test_the_rows_make_the_capped_total(self):
        whole, rows = self.capped(4)
        self.assertEqual(4, sum(row['value'] for row in rows))
        self.assertEqual({'label': 'Above the caps of the game', 'value': 4 - whole, 'kind': 'cap'}, rows[-1])

    def test_a_total_at_or_under_its_cap_has_no_such_row(self):
        for cap in (5, 12):
            with self.subTest(cap=cap):
                self.assertNotIn('cap', {row['kind'] for row in self.capped(cap)[1]})
