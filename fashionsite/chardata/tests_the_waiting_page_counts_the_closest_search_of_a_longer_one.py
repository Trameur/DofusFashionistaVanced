# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The waiting page of a High or Max search counts the time the closest search may add to it."""
from django.test import TestCase
from django.utils import timezone

from chardata import fashion_action
from chardata.long_search_view import _budget
from chardata.min_stats import set_max_stats, set_min_stats
from chardata.models import LongSearch
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _BuildMixin

LEVELS = (('standard', 1), ('high', 2), ('max', 4))


class TheWaitingPageCountsTheClosestSearchTests(_BuildMixin, TestCase):

    def budgets(self, char, kind='solve'):
        now = timezone.now()
        return [_budget(char, LongSearch(char=char, level=level, scale=scale, kind=kind, visitor='v',
                                         created=now, seen=now)) for level, scale in LEVELS]

    def plain(self):
        return [fashion_action.GUARD_BUDGET_SECONDS * scale for _level, scale in LEVELS]

    def longest(self):
        """The longest each level may take: a main search ending at its deadline, then the closest one."""
        ends = []
        for _level, scale in LEVELS:
            deadline = fashion_action.deadline_in(0)
            with fashion_action.longer_search(scale):
                more = max(0, round(fashion_action._closest_deadline(deadline) - deadline))
            ends.append(fashion_action.GUARD_BUDGET_SECONDS * scale + more)
        return ends

    def test_a_build_that_asks_a_minimum_or_a_maximum_counts_it(self):
        self.assertNotEqual(self.plain(), self.longest())
        char = self.build()
        self.assertEqual(self.longest(), self.budgets(char))
        set_min_stats(char, {})
        set_max_stats(char, {'Vitality': {'value': 1000, 'mode': 'absolute'}})
        self.assertEqual(self.longest(), self.budgets(char))

    def test_a_build_that_asks_none_has_no_closest_search_to_count(self):
        char = self.build()
        set_min_stats(char, {})
        self.assertEqual(self.plain(), self.budgets(char))

    def test_a_search_that_goes_on_has_none_either(self):
        self.assertEqual(self.plain(), self.budgets(self.build(), 'continue'))
