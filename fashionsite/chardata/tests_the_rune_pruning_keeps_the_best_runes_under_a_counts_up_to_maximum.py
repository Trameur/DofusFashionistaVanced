# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The rune pruning loses no objective when a weighted stat has a Counts up to maximum, below it or above it."""

import itertools
from unittest import mock

from fashionistapulp import dracorune_terms
from fashionistapulp.model import MAXIMUM_TRUNCATE, TRUNCATED_PREFIX

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input, columns,
                                         piece, stat_id)

NAMES = {'cha': 'Chance', 'str': 'Strength', 'agi': 'Agility'}


def keep_every_variant(pool, _context, *_args, **_kwargs):
    return dict(pool), False


class TheRunePruningUnderACountsUpToMaximumTests(BetaModelTestCase):

    def solved(self, weights, key, cap, runes_allowed, prune=True):
        hat = piece('Hat', {'agi': 40, 'str': 20})
        cloak = piece('Cloak', {'str': 30, 'cha': 5})
        model = SmallModel([hat, cloak])
        model_input = build_input(weights, runes_allowed)
        model_input.maximum_stats = {NAMES[key]: (cap, MAXIMUM_TRUNCATE)}
        pruning = dracorune_terms.prune if prune else keep_every_variant
        with mock.patch.object(dracorune_terms, 'prune', pruning):
            self.solve(model, model_input)
        return model

    def test_the_pruned_runes_reach_the_objective_of_every_rune_below_and_above_the_maximum(self):
        for (weights, key, cap, runes_allowed) in itertools.product(
                ({'cha': 1, 'str': 1}, {'cha': 2, 'str': 3, 'agi': 0.5}, {'agi': 2, 'cha': 1}),
                ('cha', 'agi'), (3, 25, 45, 100), (1, 2)):
            if not weights.get(key):
                continue
            with self.subTest(weights=weights, maximum=(key, cap), runes=runes_allowed):
                pruned = self.solved(weights, key, cap, runes_allowed)
                every = self.solved(weights, key, cap, runes_allowed, prune=False)
                self.assertAlmostEqual(every.problem.pulp_lp.objective.value(),
                                       pruned.problem.pulp_lp.objective.value(), places=6)

    def test_a_rune_that_raises_the_stat_below_its_maximum_is_kept_and_scores(self):
        for cap, scored in ((25, 25), (100, 45)):
            with self.subTest(maximum=cap):
                model = self.solved({'cha': 1, 'str': 1}, 'cha', cap, 1)
                chosen = [name for name in columns(model)
                          if model.problem.pulp_vars[name].varValue > 0.5]
                self.assertEqual(1, len(chosen))
                self.assertTrue(chosen[0].endswith('_e_agi_cha'), chosen)
                self.assertAlmostEqual(scored, model.problem.pulp_vars[
                    '%s_%d' % (TRUNCATED_PREFIX, stat_id('cha'))].varValue, places=6)
                self.assertAlmostEqual(50 + scored, model.problem.pulp_lp.objective.value(),
                                       places=6)
