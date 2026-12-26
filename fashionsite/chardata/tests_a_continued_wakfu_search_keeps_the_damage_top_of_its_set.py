import collections
import time
from unittest import mock

from django.test import SimpleTestCase

from chardata import tests_wakfu_damage_presets_keep_their_damage_within_the_floor as floors
from chardata import wakfu_search
from chardata.wakfu_solution import MEMORY, WakfuSolution, beats
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp import wakfu_value

FAR = 1000


class AContinuedWakfuSearchTakesOverTheDamageTopTests(ResultPageCase):
    def handed(self, search):
        """(point, damage top) the solver is given by one search, which then stops."""
        with mock.patch.object(wakfu_value, 'solve', side_effect=ValueError) as solved:
            try:
                search()
            except wakfu_search.NoSet:
                pass
        solved.assert_called_once()
        return solved.call_args.kwargs['point'], solved.call_args.kwargs['damage_top']

    def test_the_solver_is_given_the_totals_and_the_damage_top_of_the_set(self):
        asked = wakfu_search.Search(self.char)
        stored = make_solution(self.char, settled=False, damage=95.0, damage_top=100.0,
                               damage_floor=0.1)
        taken = collections.Counter(stored.totals), 100.0
        deadline = time.monotonic() + FAR
        for scale in (1, 4):
            self.assertEqual((None, None), self.handed(
                lambda: wakfu_search.search(asked, deadline, scale=scale)))
        self.assertEqual(taken, self.handed(
            lambda: wakfu_search.search_on(asked, stored, deadline)))
        MEMORY.keep_better(asked.key, stored)
        self.assertEqual(taken, self.handed(
            lambda: wakfu_search.search(asked, deadline, scale=4)))


class TheFloorOfAContinuedSearchTests(SimpleTestCase):
    """Scripted sets of (damage, value), under a floor of 5 %."""

    def setUp(self):
        self.script = floors.TheScriptedFloorSearchTests()
        self.script.setUp()
        self.addCleanup(self.script.doCleanups)
        self.script.given(V=(960, 5.0), D=(1000, 4.0), P=(990, 4.9), G=(1000, 3.0))

    def test_the_floor_stands_on_the_most_damage_of_both_searches(self):
        for given, top, kept in ((None, 1000, 'V'), (900, 1000, 'V'), (1040, 1040, 'P')):
            with self.subTest(given=given):
                found = self.script.plain('VDP', damage_top=given)
                self.assertEqual((top, {kept}), (found.damage_top, found.best.ids))

    def test_the_damage_top_is_kept_by_a_search_on_the_turn_of_a_class(self):
        self.script.given(V=(990, 5.0))
        turn = mock.Mock(damage=lambda totals: 1)
        for given, top in ((900, 1000), (1040, 1040)):
            with self.subTest(given=given):
                self.assertEqual(top, self.script.plain(
                    'VDPG', damage_top=given, turn=turn).damage_top)

    def test_the_set_it_gives_is_not_refused_for_its_damage(self):
        old = WakfuSolution(value=4.5, damage=1000, damage_top=1040, damage_floor=0.05)
        for given, better in ((None, False), (old.damage_top, True)):
            with self.subTest(given=given):
                found = self.script.plain('VDP', damage_top=given)
                self.assertIs(better, beats(WakfuSolution(
                    value=found.best.value, damage=found.best.totals['damage'],
                    damage_top=found.damage_top, damage_floor=found.damage_floor), old))
