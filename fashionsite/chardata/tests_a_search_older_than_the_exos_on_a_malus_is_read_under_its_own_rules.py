# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set searched before an exo could cancel a malus and before each copy of a ring kept its lock stays as it is, with no proof where those rules may change it."""
import pickle
from types import SimpleNamespace

from django.test import TestCase

from chardata.fashion_action import settings_changed_since_the_set, starts_afresh
from chardata.lock_forbid import set_exclusions_list_and_check_inclusions, set_item_included
from chardata.options import get_options, set_options
from chardata.proof import HOLDS, UNKNOWN, proof_scope
from chardata.malus_exos import pieces_of
from chardata.solver_rules import rules_are_current, rules_widened, set_may_be_refused
from chardata.tests_a_ring_owned_once_is_worn_once import _setless_rings
from chardata.tests_a_search_older_than_the_solver_rules_is_not_trusted_where_they_bite import _OldSearch
from chardata.tests_a_search_stopped_on_time_can_go_on import PROVEN, _outcome
from chardata.closest_set import current_input
from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION
from fashionistapulp.structure import get_structure

NO_EXO = {'ap_exo': False, 'mp_exo': False, 'range_exo': False}
RANGE = dict(NO_EXO, range_exo=True)
SETTINGS_CHANGED = 'The build or the items of the game changed'


class _BeforeTheExosOnAMalus(_OldSearch):

    def asking(self, options):
        char = self.build()
        set_options(char, dict(get_options(char), **options))
        char.save()
        return char

    def aged(self, char, **fields):
        """The build's set as the solver of the rules before these stored it."""
        minimal = self.minimal(char)
        minimal.rules = 2
        for name, value in fields.items():
            setattr(minimal, name, value)
        if getattr(minimal, 'search', None):
            minimal.search = dict(minimal.search,
                                  key=current_input(self.request(char), char).cache_key(2))
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        return minimal


class AnExoThatMayCancelAMalusTests(_BeforeTheExosOnAMalus, TestCase):

    def scope(self, char):
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.assertEqual(HOLDS, proof_scope(char, self.minimal(char)))
        return proof_scope(char, self.aged(char))

    def test_only_a_placed_exo_the_build_asks_for_withdraws_the_proof_of_a_poor_set(self):
        for options, expected in ((RANGE, UNKNOWN), (dict(NO_EXO, ap_exo=True), UNKNOWN),
                                  (NO_EXO, HOLDS), (dict(NO_EXO, mp_exo='gelano'), HOLDS),
                                  (dict(RANGE, **{EXO_PLACEMENT_OPTION: EXO_GLOBAL}), HOLDS)):
            with self.subTest(options=options):
                self.assertEqual(expected, self.scope(self.asking(options)))

    def test_a_build_that_can_wear_no_such_piece_keeps_it(self):
        char = self.asking(RANGE)
        removing = {piece.id for piece in pieces_of(get_structure(self.version)) if 'range' in piece.malus}
        self.assertTrue(rules_widened(char, 2))
        set_exclusions_list_and_check_inclusions(char, sorted(removing))
        self.assertFalse(rules_widened(char, 2))
        young = self.asking(RANGE)
        young.level = 1
        self.assertFalse(rules_widened(young, 2))

    def test_the_page_says_neither_proven_nor_changed_and_keeps_the_set(self):
        char = self.asking(RANGE)
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.assertIn(PROVEN, self.page(char))
        self.aged(char)
        stored = bytes(char.minimal_solution)
        page = self.page(char)
        for sentence in ('Proven optimum', 'without a negative %', SETTINGS_CHANGED):
            self.assertNotIn(sentence, page)
        char.refresh_from_db()
        self.assertEqual(stored, bytes(char.minimal_solution))

    def test_a_stopped_search_goes_on_without_its_bound(self):
        char = self.asking(RANGE)
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char)
        self.assertFalse(settings_changed_since_the_set(self.request(char), char))
        self.search_on(char, _outcome(self.other_hat, 110.0, 120.0, start=100.0))
        found = self.minimal(char)
        self.assertEqual((self.other_hat, 120.0), (found.item_per_slot['hat'], found.search['bound']))
        self.assertTrue(rules_are_current(found))
        self.assertFalse(settings_changed_since_the_set(self.request(char), char))

    def test_a_stopped_search_without_an_exo_keeps_its_bound(self):
        char = self.asking(NO_EXO)
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char)
        self.search_on(char, _outcome(self.hat, 100.0, 120.0, start=100.0))
        self.assertEqual(105.0, self.minimal(char).search['bound'])


class ALockLostOnACopyTests(_BeforeTheExosOnAMalus, TestCase):

    def locking(self, locks, name='exo_locks', slots=('ring1', 'ring2')):
        self.ring = _setless_rings(self.version)[0].id
        char = self.build()
        for slot in slots:
            self.assertTrue(set_item_included(char, self.ring, slot, True))
        set_options(char, dict(get_options(char), **{name: locks}))
        char.save()
        return char

    def test_a_set_missing_the_lock_of_one_copy_may_be_refused(self):
        char = self.locking({'ring1': 'ap', 'ring2': 'mp'})
        ap, mp = (self.ring, 'ap'), (self.ring, 'mp')
        for placed, expected in (({'ring1': ap}, True), ({'ring2': mp}, True), (None, True),
                                 ({'ring1': ap, 'ring2': mp}, False),
                                 ({'ring1': mp, 'ring2': ap}, False)):
            with self.subTest(placed=placed):
                minimal = SimpleNamespace(rules=2, placed_exos=placed, transcendences=None,
                                          item_per_slot={'ring1': self.ring, 'ring2': self.ring})
                self.assertIs(expected, set_may_be_refused(char, minimal))
                minimal.rules = 3
                self.assertFalse(set_may_be_refused(char, minimal))

    def test_a_lock_on_the_only_copy_is_left_alone(self):
        char = self.locking({'ring1': 'ap'}, slots=('ring1',))
        minimal = SimpleNamespace(rules=2, placed_exos=None, transcendences=None,
                                  item_per_slot={'ring1': self.ring})
        self.assertFalse(set_may_be_refused(char, minimal))

    def test_its_stopped_search_starts_again_and_its_settings_have_not_changed(self):
        char = self.locking({'ring1': 'ap', 'ring2': 'mp'})
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char, placed_exos={'ring1': (self.ring, 'ap')})
        self.assertFalse(settings_changed_since_the_set(self.request(char), char))
        self.assertTrue(starts_afresh(char, self.minimal(char)))

    def test_locks_alone_ask_the_memory_for_another_answer(self):
        char = self.locking({'ring1': 'ap', 'ring2': 'mp'})
        asked = current_input(self.request(char), char)
        self.assertNotEqual(asked.cache_key(2), asked.cache_key())
        plain = current_input(self.request(self.asking(NO_EXO)), self.asking(NO_EXO))
        self.assertEqual(plain.cache_key(2), plain.cache_key())
