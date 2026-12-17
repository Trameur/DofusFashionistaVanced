# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A continued search that counted damage only replaces the stored set with one worth more when each is read on itself."""
from unittest import mock

from django.test import TestCase

from chardata import presets
from chardata.models import SolutionGeneration
from chardata.options import set_options
from chardata.own_value import OwnValue
from chardata.tests_a_search_stopped_on_time_can_go_on import PROVEN, _FlowMixin, _outcome
from chardata.tests_the_set_worth_more_on_its_own_readings_is_returned import CHAOTIC_SCYTHE

STORED = OwnValue(1000.0, 100.0, 0, 0, 500)
LOWER_ON_BOTH = OwnValue(900.0, 400.0, 0, 0, 400)
HITS_PAY = OwnValue(900.0, 400.0, 0, 0, 600)


class AContinuedSearchKeepsTheSetWorthMoreTests(_FlowMixin, TestCase):

    def gone_on(self, stored, found, weights_only=False, **outcome):
        """The build once the search that stored hat goes on to other_hat, the two sets read as stored and found."""
        char = self.build()
        if weights_only:
            set_options(char, {presets.WEIGHTS_ONLY_OPTION: True})
            char.save()
        with mock.patch('chardata.fashion_action.weapon_hit_terms', return_value={CHAOTIC_SCYTHE: 50.0}):
            self.solve(char, *[_outcome(self.hat, 1000.0, 1050.0)] * 2)
        self.assertEqual(not weights_only, bool(self.minimal(char).search['item_terms']))
        self.generations = SolutionGeneration.objects.filter(char=char).count()
        with mock.patch('chardata.fashion_action.own_values', return_value=[stored, found]) as self.valued:
            self.search_on(char, _outcome(self.other_hat, 1001.0, start=1000.0, **outcome))
        return char

    def worn(self, char):
        return self.minimal(char).item_per_slot['hat']

    def test_a_set_lower_on_the_weights_and_on_the_turn_does_not_replace_the_stored_one(self):
        char = self.gone_on(STORED, LOWER_ON_BOTH, bound=1040.0)
        self.assertEqual(self.hat, self.worn(char))
        self.assertEqual(self.generations, SolutionGeneration.objects.filter(char=char).count())
        self.assertEqual([], self.memory.offered)

    def test_the_search_of_the_set_that_stays_can_go_on_from_it(self):
        search = self.minimal(self.gone_on(STORED, LOWER_ON_BOTH, bound=1040.0)).search
        self.assertEqual((1000.0, 1040.0, 1), (search['objective'], search['bound'], search['rounds']))

    def test_the_set_that_stays_is_not_called_proven_when_the_search_ends(self):
        char = self.gone_on(STORED, LOWER_ON_BOTH, proven=True)
        self.assertEqual(self.hat, self.worn(char))
        self.assertIs(False, self.minimal(char).proven)
        self.assertIsNone(self.minimal(char).search)
        self.assertNotIn(PROVEN, self.page(char))

    def test_a_set_whose_turn_pays_for_its_lost_weights_replaces_it(self):
        self.assertEqual(self.other_hat, self.worn(self.gone_on(STORED, HITS_PAY, bound=1040.0)))

    def test_both_sets_are_read_on_the_weights_alone(self):
        self.gone_on(STORED, HITS_PAY, bound=1040.0)
        (_char, (stored, found), plain), _rest = self.valued.call_args
        self.assertEqual([self.hat, self.other_hat], [one.item_per_slot['hat'] for one in (stored, found)])
        self.assertFalse(plain.item_terms or plain.crit_hinges or plain.range_hinges)

    def test_a_search_on_the_weights_alone_compares_nothing(self):
        char = self.gone_on(STORED, LOWER_ON_BOTH, weights_only=True, bound=1040.0)
        self.valued.assert_not_called()
        self.assertEqual(self.other_hat, self.worn(char))
