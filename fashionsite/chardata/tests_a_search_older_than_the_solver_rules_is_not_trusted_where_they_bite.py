# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search stored before the solver's rules changed keeps its proof, its bound and its set only where the new rules cannot say otherwise."""
import pickle
from unittest import mock

from django.test import RequestFactory, TestCase
from django.utils import timezone

from chardata import long_search
from chardata.closest_set import (SESSION_KEY, current_input, input_mark, read_failure,
                                  remember_failure)
from chardata.fashion_action import settings_changed_since_the_set
from chardata.min_stats import set_max_stats, set_min_stats
from chardata.models import InventoryFolder, InventoryItem, LongSearch
from chardata.options import get_options, set_options
from chardata.presets import PERCENT_RESIST_KEYS
from chardata.proof import HOLDS, UNKNOWN, proof_scope, settings_key
from chardata.solver_rules import rules_are_current, rules_widened, set_may_be_refused
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_ring_owned_once_is_worn_once import _setless_rings
from chardata.tests_a_roll_on_a_stat_an_item_lists_twice_counts_once import repeated_rows
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome
from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION
from fashionistapulp.structure import get_structure


class _OldSearch(_FlowMixin):
    """Builds that ask for no % resistance below 0 and no exo, which the later rules leave alone."""
    version = 'dofus2'
    prefix = '/dofus2'

    def build(self, priority=None):
        char = super().build(priority)
        structure = get_structure(self.version)
        set_min_stats(char, {structure.get_stat_by_key(key).name: 0 for key in PERCENT_RESIST_KEYS})
        set_options(char, dict(get_options(char), ap_exo=False, mp_exo=False, range_exo=False))
        char.save()
        return char

    def owning(self, copies):
        """A build choosing from a folder with that many copies of self.ring."""
        self.ring = _setless_rings(self.version)[0].id
        char = self.build()
        folder = InventoryFolder.objects.create(user=self.owner, name='f', game_version=self.version)
        for _copy in range(copies):
            InventoryItem.objects.create(folder=folder, item_id=self.ring)
        set_options(char, dict(get_options(char), inventory_mode='only', inventory_folder=folder.id))
        char.save()
        return char

    def aged(self, char, worn=None):
        """The build's set as the solver of before the rules stored it."""
        minimal = self.minimal(char)
        del minimal.rules
        minimal.item_per_slot.update(worn or {})
        asked = current_input(self.request(char), char)
        asked.single_copies = ()
        if getattr(minimal, 'search', None):
            minimal.search = dict(minimal.search, key=asked.cache_key(0))
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        return char

    def request(self, char):
        return long_search._stand_in(char)

    def twice(self):
        return {'ring1': self.ring, 'ring2': self.ring}


class AnOldProofTests(_OldSearch, TestCase):

    def scope(self, char, worn=None):
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.assertEqual(HOLDS, proof_scope(char, self.minimal(char)))
        self.aged(char, worn)
        return proof_scope(char, self.minimal(char))

    def test_a_ring_owned_once_and_worn_twice_is_no_proof(self):
        char = self.owning(1)
        self.assertEqual(UNKNOWN, self.scope(char, self.twice()))
        self.assertEqual(self.ring, self.minimal(char).item_per_slot['ring2'])

    def test_the_same_ring_worn_once_keeps_the_proof(self):
        char = self.owning(1)
        self.assertEqual(HOLDS, self.scope(char, {'ring1': self.ring}))

    def test_an_absolute_maximum_a_tenth_of_agility_adds_to_withdraws_it(self):
        char = self.build()
        set_max_stats(char, {'Lock': {'value': 5, 'mode': 'absolute'}})
        self.assertEqual(UNKNOWN, self.scope(char))

    def test_other_maximums_keep_it(self):
        for maximums in ({'Strength': {'value': 500, 'mode': 'absolute'}},
                         {'Lock': {'value': 5, 'mode': 'truncate'}}, {}):
            with self.subTest(maximums=maximums):
                char = self.build()
                set_max_stats(char, maximums)
                self.assertEqual(HOLDS, self.scope(char))

    def test_a_piece_refused_above_some_ap_beside_a_global_exo(self):
        char = self.build()
        structure = get_structure(self.version)
        ap = structure.get_stat_by_key('ap').id
        refused = next(item.id for item in structure.get_available_items_list()
                       if any(stat_id == ap for stat_id, _value in item.max_stats_to_equip))
        minimal = _Worn(refused)
        for options, expected, widened in (
                ({'ap_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL}, True, False),
                ({'ap_exo': True}, False, True),
                ({'mp_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL}, False, False)):
            with self.subTest(options=options):
                char.options = pickle.dumps(options)
                self.assertIs(expected, set_may_be_refused(char, minimal))
                self.assertIs(widened, rules_widened(char))
        char.options = pickle.dumps({'ap_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL,
                                     'transcendence': 2})
        self.assertTrue(rules_widened(char))



class ARollOnALineItsPieceListsTwiceTests(_OldSearch, TestCase):
    version = 'touch'

    def test_only_a_roll_on_the_repeated_line_scores_otherwise(self):
        char = self.build()
        item, repeated, _total = repeated_rows(get_structure(self.version))[0]
        other = next(stat_id for stat_id, _value in item.stats if stat_id != repeated)
        for stat_id, expected in ((repeated, True), (other, False)):
            with mock.patch('chardata.inventory_solver.get_effective_stat_overrides',
                            return_value={item.id: {stat_id: 1}}):
                self.assertIs(expected, rules_widened(char))


class _Worn(object):

    def __init__(self, *item_ids):
        self.item_per_slot = dict(enumerate(item_ids))


class AnOldProofBesideTwoCopiesTests(_OldSearch, TestCase):

    def test_two_copies_owned_keep_the_proof(self):
        char = self.owning(2)
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        minimal = self.minimal(char)
        minimal.settings_key = settings_key(char, copies=False)
        del minimal.rules
        self.assertEqual(HOLDS, proof_scope(char, minimal))


class AnOldSearchGoesOnTests(_OldSearch, TestCase):

    def test_its_bound_is_dropped_where_the_rules_allow_more(self):
        char = self.build()
        set_max_stats(char, {'Lock': {'value': 5, 'mode': 'absolute'}})
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char)
        self.search_on(char, _outcome(self.other_hat, 110.0, 120.0, start=100.0))
        found = self.minimal(char)
        self.assertEqual(self.other_hat, found.item_per_slot['hat'])
        self.assertEqual((False, 120.0), (found.proven, found.search['bound']))
        self.assertTrue(rules_are_current(found))

    def test_its_bound_stays_elsewhere_and_its_set_is_never_lost(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char)
        self.search_on(char, _outcome(self.hat, 100.0, 120.0, start=100.0))
        found = self.minimal(char)
        self.assertEqual((self.hat, 105.0), (found.item_per_slot['hat'], found.search['bound']))

    def test_a_set_the_rules_refuse_is_searched_again_from_nothing(self):
        char = self.owning(1)
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char, self.twice())
        self.assertFalse(settings_changed_since_the_set(self.request(char), char))
        model, response = self.search_on(char, _outcome(self.other_hat, 90.0, 95.0))
        self.assertEqual([None], model.warm_starts)
        self.assertEqual('/dofus2/solution/%d/' % char.pk, response.url)
        self.assertEqual({'hat': self.other_hat}, self.minimal(char).item_per_slot)

    def queued(self, char):
        long_search.hold_lease('w')
        now = timezone.now()
        LongSearch.objects.create(char=char, level='standard', scale=1, visitor='x', kind='continue',
                                  created=now, seen=now)
        return long_search.claim_next()

    def ran(self, job, char, *outcomes):
        from chardata.tests_a_search_stopped_on_time_can_go_on import _StoppedModel
        model = _StoppedModel(outcomes)
        with self.solver(model):
            long_search.run(job)
        job.refresh_from_db()
        char.refresh_from_db()
        return model

    def test_a_job_left_waiting_says_found_only_after_a_search(self):
        char = self.owning(1)
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        self.aged(char, self.twice())
        job = self.queued(char)
        model = self.ran(job, char, _outcome(self.other_hat, 90.0, 95.0))
        self.assertEqual((1, LongSearch.FOUND), (len(model.inputs), job.state))
        self.assertEqual({'hat': self.other_hat}, self.minimal(char).item_per_slot)

    def test_a_job_whose_build_changed_says_so_and_keeps_the_set(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        job = self.queued(char)
        set_stats_weights(char, dict(get_stats_weights(char), vit=77))
        char.save()
        model = self.ran(job, char, _outcome(self.other_hat, 200.0))
        self.assertEqual(([], LongSearch.CHANGED), (model.inputs, job.state))
        self.assertEqual(self.hat, self.minimal(char).item_per_slot['hat'])


class AnOldFailureTests(_OldSearch, TestCase):

    def test_a_failure_of_the_old_rules_is_not_read(self):
        char = self.build()
        request = RequestFactory().get('/')
        request.user, request.game_version, request.session = self.owner, self.version, {}
        asked = current_input(request, char)
        remember_failure(request, char, asked.cache_key(), {'state': 'locks', 'cause': 'proof'})
        self.assertIsNotNone(read_failure(request, char, asked))
        entry = request.session[SESSION_KEY][str(char.id)]
        self.assertEqual(input_mark(char, asked),
                         [entry['key'], entry['data_version'], entry['rules']])
        del entry['rules']
        self.assertIsNone(read_failure(request, char, asked))
