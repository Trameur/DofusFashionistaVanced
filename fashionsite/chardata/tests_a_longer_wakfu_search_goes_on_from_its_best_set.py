# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What a High or Max Wakfu search does with its time: the Standard search, then more from its set."""

import types
from unittest import mock

from chardata import wakfu_search
from chardata.models import SolutionMemory
from chardata.wakfu_search import CRASH, INFEASIBLE, SEARCH_SECONDS, TIME, NoSet
from chardata.wakfu_solution import MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution

MAX = 4
FAR = 10000


class ALongerWakfuSearchGoesOnFromItsBestSetTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.now = 0.0
        self.calls = []
        self.tops = []

    def found(self, value, **facts):
        return make_solution(self.char, **{'value': value, 'settled': False,
                                           'totals': {'ap': value}, **facts})

    def searched(self, *outcomes, seconds=None, deadline=FAR, **options):
        """search() with each run giving the next outcome, a set or the cause of having none,
        after `seconds`, or on its clock."""
        script = list(outcomes)

        def run(_asked, _deadline, longest=SEARCH_SECONDS, point=None, damage_top=None):
            self.tops.append(damage_top)
            self.calls.append((longest, None if point is None else dict(point)))
            self.now += longest if seconds is None else seconds
            outcome = script.pop(0)
            if isinstance(outcome, str):
                raise NoSet(outcome)
            return outcome

        clock = types.SimpleNamespace(monotonic=lambda: self.now)
        with mock.patch.object(wakfu_search.Search, 'run', run), \
                mock.patch.object(wakfu_search, 'time', clock):
            found = wakfu_search.search(wakfu_search.Search(self.char), deadline, **options)
        self.assertEqual([], script)
        return found

    def test_a_max_search_is_the_standard_one_then_the_time_left_from_its_totals(self):
        found = self.searched(self.found(5), self.found(7), scale=MAX)
        self.assertEqual([(SEARCH_SECONDS, None), ((MAX - 1) * SEARCH_SECONDS, {'ap': 5})],
                         self.calls)
        self.assertEqual((7, MAX), (found.value, found.scale))

    def test_it_goes_on_while_a_better_set_comes_and_stops_at_the_first_that_is_not(self):
        found = self.searched(self.found(5), self.found(7), self.found(6), seconds=40, scale=MAX)
        self.assertEqual([None, {'ap': 5}, {'ap': 7}], [point for _longest, point in self.calls])
        self.assertEqual(7, found.value)

    def test_each_search_is_given_the_damage_top_of_the_best_set_so_far(self):
        self.searched(self.found(5, damage_top=1000), self.found(7, damage_top=1100),
                      self.found(6, damage_top=1050), seconds=40, scale=MAX)
        self.assertEqual([None, 1000, 1100], self.tops)

    def test_a_longer_search_never_gives_less_than_the_standard_one(self):
        self.assertEqual(5, self.searched(self.found(5), self.found(4), scale=2).value)
        for cause in (TIME, CRASH):
            with self.subTest(cause=cause):
                self.assertEqual(5, self.searched(self.found(5), cause, scale=MAX,
                                                  fresh=True).value)

    def test_a_standard_search_runs_once_whatever_time_it_leaves(self):
        self.searched(self.found(5), seconds=1)
        self.assertEqual([(SEARCH_SECONDS, None)], self.calls)

    def test_a_shorter_search_does_not_answer_for_a_standard_one(self):
        self.assertEqual(5, self.searched(self.found(5), scale=.6).value)
        self.assertEqual([(.6 * SEARCH_SECONDS, None)], self.calls)
        self.assertEqual(5, self.searched(scale=.6).value)
        self.assertEqual(5, self.searched(self.found(4)).value)
        self.assertEqual(1, MEMORY.get(wakfu_search.Search(self.char).key).scale)

    def test_a_shorter_search_without_a_set_uses_the_rest_of_the_standard_time(self):
        self.assertEqual(5, self.searched(TIME, self.found(5), deadline=95, scale=.6).value)
        self.assertEqual([.6 * SEARCH_SECONDS, 95 - .6 * SEARCH_SECONDS],
                         [longest for longest, _point in self.calls])

    def test_a_finished_set_ends_a_longer_search(self):
        self.searched(self.found(5, settled=True), seconds=1, scale=MAX)
        self.assertEqual(1, len(self.calls))

    def test_a_longer_search_starts_from_the_remembered_set_unless_it_is_asked_afresh(self):
        key = wakfu_search.Search(self.char).key
        MEMORY.keep_better(key, self.found(5))
        found = self.searched(self.found(4), scale=2)
        self.assertEqual([(2 * SEARCH_SECONDS, {'ap': 5})], self.calls)
        self.assertEqual((5, 2), (found.value, MEMORY.get(key).scale))
        self.calls.clear()
        self.searched(self.found(4), self.found(3), scale=2, fresh=True)
        self.assertEqual([None, {'ap': 4}], [point for _longest, point in self.calls])

    def test_a_standard_search_without_a_set_starts_again_on_the_time_left(self):
        found = self.searched(TIME, self.found(5), scale=MAX)
        self.assertEqual([(SEARCH_SECONDS, None), ((MAX - 1) * SEARCH_SECONDS, None)], self.calls)
        self.assertEqual(5, found.value)

    def test_a_search_without_a_set_gives_back_the_remembered_one_at_its_own_scale(self):
        key = wakfu_search.Search(self.char).key
        for scale, fresh, script in (
                (1, False, (TIME,)), (1, False, (CRASH,)), (1, True, (TIME,)),
                (.6, False, (TIME, TIME)), (.6, False, (CRASH,)), (MAX, True, (TIME, TIME))):
            with self.subTest(scale=scale, fresh=fresh, script=script):
                SolutionMemory.objects.all().delete()
                MEMORY.keep_better(key, self.found(5, scale=.5))
                found = self.searched(*script, scale=scale, fresh=fresh)
                self.assertEqual((5, .5), (found.value, found.scale))
                self.assertEqual(.5, MEMORY.get(key).scale)

    def test_a_longer_search_that_only_failed_does_not_count_as_one(self):
        key = wakfu_search.Search(self.char).key
        for cause in (TIME, CRASH):
            for script, kept in (((cause,), .6), ((self.found(5), cause), 1)):
                with self.subTest(cause=cause, remembered=len(script) == 1):
                    SolutionMemory.objects.all().delete()
                    if len(script) == 1:
                        MEMORY.keep_better(key, self.found(5, scale=.6))
                    found = self.searched(*script, scale=MAX)
                    self.assertEqual((5, kept), (found.value, found.scale))
                    self.assertEqual(kept, MEMORY.get(key).scale)
                    self.assertFalse(wakfu_search.answered(self.char, MAX))

    def test_a_longer_search_that_stops_after_a_better_set_counts_as_one(self):
        found = self.searched(self.found(5), self.found(7), TIME, seconds=40, scale=MAX)
        self.assertEqual((7, MAX), (found.value, found.scale))
        self.assertTrue(wakfu_search.answered(self.char, MAX))

    def test_a_proof_is_said_whatever_is_remembered(self):
        MEMORY.keep_better(wakfu_search.Search(self.char).key, self.found(5))
        with self.assertRaises(NoSet) as none:
            self.searched(INFEASIBLE, fresh=True)
        self.assertEqual(INFEASIBLE, none.exception.cause)

    def test_a_proof_that_no_set_exists_ends_a_longer_search(self):
        for cause in (INFEASIBLE, CRASH):
            with self.subTest(cause=cause), self.assertRaises(NoSet) as none:
                self.searched(cause, scale=MAX)
            self.assertEqual(cause, none.exception.cause)
