# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""When a proven closest set breaks a single limit, the failure page gives the value that limit can reach."""
from bs4 import BeautifulSoup
from django.test import SimpleTestCase, TestCase

from chardata.closest_set import end_of_the_only_missed_limit
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import ASKED_VITALITY
from chardata.tests_the_failure_page_moves_only_the_missed_limits_to_the_closest_set import (
    _ClosestMixin)
from fashionistapulp.model import MAXIMUM_ABSOLUTE

REACHED = {'AP': 7, 'MP': 3, 'HP': 100}


def row(asked, holds, **more):
    maximum = more.get('maximum')
    return dict({'stat': 'AP', 'name': 'AP', 'asked': asked, 'holds': holds, 'reached': holds,
                 'met': holds <= asked if maximum else holds >= asked}, **more)


class TheOnlyMissedLimitTests(SimpleTestCase):

    def test_one_missed_minimum_or_maximum_of_a_proven_set_is_the_answer(self):
        for missed in (row(12, 11), row(5, 7, maximum=True)):
            self.assertIs(missed, end_of_the_only_missed_limit([row(3, 6), missed], True))

    def test_nothing_is_claimed_without_a_proof_or_with_several_missed(self):
        self.assertIsNone(end_of_the_only_missed_limit([row(12, 11)], False))
        self.assertIsNone(end_of_the_only_missed_limit([row(12, 11), row(6, 5)], True))
        self.assertIsNone(end_of_the_only_missed_limit([row(12, 12)], True))

    def test_a_value_the_table_rounds_to_the_asked_one_is_not_called_missed(self):
        self.assertIsNone(end_of_the_only_missed_limit([row(100, 99, reached=100, met=True)], True))

    def test_a_minimum_no_set_brings_anything_of_gets_no_highest_value(self):
        self.assertIsNone(end_of_the_only_missed_limit([row(40, 0)], True))


class TheFailurePageTests(_ClosestMixin, TestCase):

    def line(self, char):
        page = BeautifulSoup(self.page(char), 'html.parser')
        return [' '.join(line.get_text().split()) for line in page.select('.infeasible-reach')]

    def test_the_highest_value_of_the_missed_minimum_is_the_one_in_the_table(self):
        char = self.failed(dict(REACHED, Vitality=ASKED_VITALITY))
        reached = self.rows(char)['Vitality']['reached']
        self.assertEqual(['The highest Vitality possible is {:,}, with your other settings '
                          'unchanged.'.format(reached)], self.line(char))

    def test_the_lowest_value_of_the_passed_maximum_is_given(self):
        char = self.failed(REACHED, {'Vitality': {'value': 5, 'mode': MAXIMUM_ABSOLUTE}})
        line, = self.line(char)
        self.assertTrue(line.startswith('The lowest Vitality possible is '), line)

    def test_two_missed_minimums_get_no_line(self):
        self.assertEqual([], self.line(self.failed(dict(REACHED, Vitality=ASKED_VITALITY, AP=12))))
