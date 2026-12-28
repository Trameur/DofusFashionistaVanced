# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set proven before an exo could go on a malus keeps its proof when the sets that need it are worth less, and loses it where that cannot be told."""
import pickle
from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata.dracorune_fixtures import OPTIONS
from chardata.malus_exos import most_on_a_malus, pieces_of
from chardata.options import get_options
from chardata.proof import HOLDS, UNKNOWN, proof_scope
from chardata.solver_rules import rules_widened
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_search_older_than_the_exos_on_a_malus_is_read_under_its_own_rules import (
    NO_EXO, _BeforeTheExosOnAMalus)
from chardata.tests_a_search_stopped_on_time_can_go_on import _outcome
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import (EXO_LOCKS, TRANSCENDENCE_LOCKS, TRANSCENDENCE_OPTION, Model,
                                   ModelInput)
from fashionistapulp.structure import get_structure, set_current_game_version

EXOS = {'ap_exo': True, 'mp_exo': True, 'range_exo': False}


class AProofWeighedAgainstTheSetsOnAMalusTests(_BeforeTheExosOnAMalus, TestCase):

    def scope(self, char, worth=10 ** 9):
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        minimal = self.aged(char)
        with mock.patch('chardata.own_value.weights_value', return_value=worth):
            return proof_scope(char, minimal)

    def test_a_set_worth_more_than_any_of_them_keeps_its_proof(self):
        self.assertEqual(HOLDS, self.scope(self.asking(EXOS)))

    def test_a_set_one_of_them_might_beat_loses_it(self):
        self.assertEqual(UNKNOWN, self.scope(self.asking(EXOS), worth=1))

    def test_what_the_weights_do_not_tell_loses_it(self):
        for name, options in (('runes', {TRANSCENDENCE_OPTION: 1}), ('dracorunes', {'dracorunes': 1}),
                              ('a locked rune', {TRANSCENDENCE_LOCKS: {'hat': 1}}),
                              ('a locked exo', {EXO_LOCKS: {'hat': 'ap'}}), ('TemporiX', {'temporix': True})):
            with self.subTest(name):
                char = self.asking(EXOS)
                char.options = pickle.dumps(dict(get_options(char), **options))
                self.assertTrue(rules_widened(char, 2, 10 ** 9))
        char = self.asking(EXOS)
        self.assertFalse(rules_widened(char, 2, 10 ** 9))
        for name in ('chardata.inventory_solver.get_effective_stat_overrides',
                     'chardata.proof.counts_more_than_the_weights'):
            with self.subTest(name), mock.patch(name, return_value={1: {1: 1}}):
                self.assertTrue(rules_widened(char, 2, 10 ** 9))

    def test_a_negative_weight_on_a_capped_stat_loses_it(self):
        char = self.asking(EXOS)
        set_stats_weights(char, dict(get_stats_weights(char), range=-5))
        self.assertTrue(rules_widened(char, 2, 10 ** 9))

    def test_a_stopped_search_keeps_a_bound_none_of_them_passes(self):
        char = self.asking(EXOS)
        self.solve(char, _outcome(self.hat, 100.0, 10.0 ** 9))
        self.aged(char)
        self.search_on(char, _outcome(self.hat, 100.0, 10.0 ** 10, start=100.0))
        self.assertEqual(10.0 ** 9, self.minimal(char).search['bound'])


class TheMostOnAMalusTests(SimpleTestCase):

    def tearDown(self):
        set_current_game_version('dofus3')

    def test_it_is_no_less_than_a_set_that_needs_the_exo_on_a_malus(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version):
                set_current_game_version(version)
                structure, model = get_structure(version), Model()
                forbidden = {piece.id for piece in pieces_of(structure)
                             if 'mp' in piece.without or piece.lines.get('mp', 0) > 0}
                asked = ModelInput(200, {name: 0 for name, _key in STATS_NAMES}, {}, {}, forbidden,
                                   {'mp': 100, 'vit': 1}, dict(OPTIONS, ap_exo=False, mp_exo=True), 'Iop', 0)
                every = model.exo_candidates
                worth = []
                for candidates in ({}, every):
                    model.exo_candidates = candidates
                    model.setup(asked)
                    model.run()
                    self.assertTrue(model.solution_is_proven())
                    worth.append(model.problem.objective_value)
                self.assertLess(worth[0], worth[1])
                self.assertGreaterEqual(most_on_a_malus(structure, asked, ['mp']), worth[1])

    def test_a_real_optimum_is_worth_more(self):
        set_current_game_version('dofus2')
        structure, model = get_structure('dofus2'), Model()
        base = {name: 0 for name, _key in STATS_NAMES}
        base.update({'AP': 7, 'MP': 3})
        asked = ModelInput(200, base, {}, {}, set(), {'ap': 300, 'mp': 200, 'str': 3, 'vit': 1, 'pow': 2},
                           dict(OPTIONS, **EXOS), 'Iop', 995)
        model.setup(asked)
        model.run()
        self.assertTrue(model.solution_is_proven())
        self.assertLess(most_on_a_malus(structure, asked, ['ap', 'mp']), model.problem.objective_value)
