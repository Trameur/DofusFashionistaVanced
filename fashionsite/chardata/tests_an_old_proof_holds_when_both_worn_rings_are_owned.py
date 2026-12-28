from django.test import TestCase

from chardata.proof import HOLDS, proof_scope, settings_key
from chardata.tests_a_search_older_than_the_solver_rules_is_not_trusted_where_they_bite import (
    _OldSearch)
from chardata.tests_a_search_stopped_on_time_can_go_on import _outcome


class TwoWornRingsTests(_OldSearch, TestCase):

    def test_a_pair_worn_from_two_owned_copies_keeps_its_proof(self):
        char = self.owning(2)
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        minimal = self.minimal(char)
        minimal.item_per_slot.update(self.twice())
        minimal.settings_key = settings_key(char, copies=False)
        del minimal.rules
        self.assertEqual(HOLDS, proof_scope(char, minimal))
