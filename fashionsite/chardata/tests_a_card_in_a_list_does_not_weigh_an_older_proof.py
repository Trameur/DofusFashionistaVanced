# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The card of a build in a list never works out what the exos on a malus are worth: it claims the proof only where the build's own page need not weigh it."""
from unittest import mock

from django.test import TestCase

from chardata.proof import stated_proof
from chardata.shared_builds_view import _open_build
from chardata.tests_a_search_older_than_the_exos_on_a_malus_is_read_under_its_own_rules import (
    NO_EXO, _BeforeTheExosOnAMalus)
from chardata.tests_a_search_stopped_on_time_can_go_on import _outcome


class ACardInAListTests(_BeforeTheExosOnAMalus, TestCase):

    def older(self, options):
        char = self.asking(options)
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.aged(char)
        return char

    def card(self, char):
        with mock.patch('chardata.solver_rules.most_on_a_malus') as bound, \
                mock.patch('chardata.own_value.weights_value') as worth:
            meta = _open_build(char)
        self.assertFalse(bound.called or worth.called)
        return meta['solver_proven']

    def test_a_proof_only_the_bound_could_keep_is_left_to_the_page(self):
        char = self.older(dict(NO_EXO, ap_exo=True))
        self.assertIsNone(self.card(char))
        with mock.patch('chardata.own_value.weights_value', return_value=10 ** 9):
            self.assertIs(True, stated_proof(char, self.minimal(char))[0])

    def test_a_proof_no_exo_can_touch_stays_on_the_card(self):
        self.assertIs(True, self.card(self.older(NO_EXO)))
