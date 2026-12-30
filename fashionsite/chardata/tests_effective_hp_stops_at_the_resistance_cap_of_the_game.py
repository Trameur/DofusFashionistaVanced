# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The effective HP a page shows counts no % resist above the game's cap; the floor the solver gets keeps its own count."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata import presets, transcendence_result
from fashionistapulp.model import EFFECTIVE_HP_MINIMUM
from fashionistapulp.structure import set_current_game_version

HP = 1000
CAPS = {'dofus3': 50, 'beta': 50, 'dofus2': 50, 'touch': 35, 'retro': 50}


def _totals(percent, hp=HP):
    return dict(dict.fromkeys(presets.PERCENT_RESIST_KEYS, percent), hp=hp)


class ShownEffectiveHpTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _reading(self, totals, kind='effective_hp'):
        solution = SimpleNamespace(get_stats_total=lambda: totals)
        with mock.patch('chardata.solution.get_solution_from_minimal', return_value=solution):
            return presets.guard_reading(None, None, kind)

    def test_each_game_stops_at_its_own_cap(self):
        for version, cap in CAPS.items():
            set_current_game_version(version)
            at_cap = HP / (1 - cap / 100.0)
            with self.subTest(version=version):
                self.assertAlmostEqual(at_cap, self._reading(_totals(cap))['value'])
                self.assertAlmostEqual(at_cap, self._reading(_totals(cap + 3))['value'])
                self.assertAlmostEqual(at_cap, presets.cross_reading(
                    None, {'totals': _totals(cap + 3)}, 'turn'))

    def test_a_resist_above_the_cap_makes_up_for_no_other_element(self):
        set_current_game_version('dofus3')
        totals = dict(_totals(0), fireresper=53)
        self.assertAlmostEqual(HP / 0.9, self._reading(totals)['value'])

    def test_a_weakness_counts_in_full(self):
        set_current_game_version('dofus3')
        self.assertAlmostEqual(HP / 1.2, self._reading(_totals(-20))['value'])

    def test_the_solver_floor_counts_the_resists_as_the_solver_does(self):
        set_current_game_version('dofus3')
        guarded = presets.guard_minimums({}, 'effective_hp', 10, self._reading(_totals(53)), {'str'})
        self.assertAlmostEqual(0.9 * HP / 0.47, guarded[EFFECTIVE_HP_MINIMUM])

    def test_runes_that_only_pass_the_cap_meet_no_floor(self):
        set_current_game_version('dofus3')
        bare, runed = _totals(50), _totals(53)
        guard = {'kind': 'effective_hp', 'percent': 0, 'balanced': HP / 0.48, 'floors': {}}
        named = self._named(guard, runed, bare)
        self.assertEqual([], named)
        guard['balanced'] = HP / 0.5
        self.assertEqual(1, len(self._named(guard, _totals(53), _totals(47))))

    def _named(self, guard, totals, bare):
        minimal = SimpleNamespace(guard=guard)
        return transcendence_result._floors_met_only_with(
            minimal, SimpleNamespace(get_stats_total=lambda: totals),
            SimpleNamespace(get_stats_total=lambda: bare))
