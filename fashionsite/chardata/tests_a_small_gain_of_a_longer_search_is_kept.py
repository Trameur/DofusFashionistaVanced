# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On scores in the millions, a longer search keeps a set better by one point and never lends its proof to the older set."""

from django.test import TestCase

from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome

BEFORE = 5000000.0


class ASmallGainOfALongerSearchIsKeptTests(_FlowMixin, TestCase):

    def after(self, objective):
        char = self.build()
        self.solve(char, _outcome(self.hat, BEFORE, BEFORE + 1000))
        self.search_on(char, _outcome(self.other_hat, objective, proven=True, start=BEFORE))
        found = self.minimal(char)
        return found.item_per_slot['hat'], found.proven

    def test_one_point_more_replaces_the_set(self):
        self.assertEqual((self.other_hat, True), self.after(BEFORE + 1))

    def test_one_point_less_proves_nothing_about_the_stored_set(self):
        self.assertEqual((self.hat, False), self.after(BEFORE - 1))

    def test_the_same_score_proves_the_stored_set(self):
        self.assertEqual((self.hat, True), self.after(BEFORE + 1e-4))
