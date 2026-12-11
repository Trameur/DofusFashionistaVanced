# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a one-slot type, a lower rank of a stat the build only gains from cannot go on a piece a higher rank of it fits."""

import contextlib
import re
from unittest import mock

import pulp

from fashionistapulp.model import MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, piece, stat_id
from chardata.transcendence_fixtures import beta_rune, trans_input

SLOT_ROW = re.compile(r'trans_(t\d|fit)_\d+(_|$)')
LOCK_MINIMUM = {'Lock': 1, 'Vitality': 320}


class ALowerTranscendenceRankSkipsThePiecesAHigherRankFitsTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.pata, self.rata = beta_rune('lock', 2), beta_rune('lock', 3)
        # Rata 80 + 0 x 4 fits the plain cloak, only Pata 60 + 7 x 4 = 88 fits the locked one
        self.plain = piece('Cloak', {'vit': 320}, 0)
        self.locked = piece('Cloak', {'vit': 320, 'lock': 7}, 1)

    def model(self, weights, minimums=LOCK_MINIMUM, maximums=None, pieces=None):
        model = SmallModel(pieces or [self.plain, self.locked])
        model_input = trans_input(weights, 1, minimums=minimums)
        model_input.maximum_stats = dict(maximums or {})
        model.setup(model_input)
        self.last_input = model_input
        return model

    def rows_hold(self, model, worn, rune):
        """True when the slot rows accept rune on worn, the other cloak off and no other rune."""
        variables = model.problem.pulp_vars
        number, = [number for number, members in model.transcendence_classes.items()
                   if worn.id in members]
        for members in model.transcendence_classes.values():
            for item_id in members:
                variables['x_%s' % str(item_id).replace('-', '_')].varValue = int(item_id == worn.id)
        for name, pair in model.transcendence_columns.items():
            variables[name].varValue = int(pair == (number, rune['id']))
        rows = [row for name, row in model.problem.pulp_lp.constraints.items()
                if SLOT_ROW.match(name)]
        self.assertTrue(rows)
        return all(row.valid() for row in rows)

    def assert_both_ranks(self, model):
        runes = {rune for _number, rune in model.transcendence_columns.values()}
        self.assertLessEqual({self.pata['id'], self.rata['id']}, runes)

    def test_the_lower_rank_is_refused_on_the_piece_the_higher_one_fits(self):
        model = self.model({'lock': 60})
        self.assert_both_ranks(model)
        self.assertFalse(self.rows_hold(model, self.plain, self.pata))
        self.assertTrue(self.rows_hold(model, self.plain, self.rata))

    def test_the_lower_rank_stays_on_the_piece_only_it_fits(self):
        model = self.model({'lock': 60})
        self.assertTrue(self.rows_hold(model, self.locked, self.pata))
        self.assertFalse(self.rows_hold(model, self.locked, self.rata))

    def test_a_stat_weighing_zero_keeps_its_lower_rank_everywhere(self):
        model = self.model({'lock': 0, 'vit': 1}, {'Lock': 6, 'Vitality': 320})
        self.assert_both_ranks(model)
        self.assertTrue(self.rows_hold(model, self.plain, self.pata))

    def test_a_stat_weighing_below_zero_keeps_its_lower_rank_everywhere(self):
        model = self.model({'lock': -1, 'vit': 1}, {'Lock': 6, 'Vitality': 320})
        self.assert_both_ranks(model)
        self.assertTrue(self.rows_hold(model, self.plain, self.pata))

    def test_a_maximum_keeps_the_lower_rank_everywhere(self):
        for mode in (MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE):
            with self.subTest(mode=mode):
                model = self.model({'lock': 60}, maximums={'Lock': (7, mode)})
                self.assert_both_ranks(model)
                self.assertTrue(self.rows_hold(model, self.plain, self.pata))

    def test_a_maximum_also_bounds_the_stats_counted_toward_it(self):
        model = self.model({'lock': 60, 'agi': 1})
        self.assertEqual({'lock', 'agi'}, self.raisable(model))
        model = self.model({'lock': 60, 'agi': 1}, maximums={'Lock': (50, MAXIMUM_ABSOLUTE)})
        self.assertEqual(set(), self.raisable(model))

    def test_a_condition_capping_the_stat_keeps_the_lower_rank_everywhere(self):
        capped = piece('Belt', {'vit': 10}, 0)
        capped.max_stats_to_equip = [(stat_id('lock'), 20)]
        model = self.model({'lock': 60}, pieces=[self.plain, self.locked, capped])
        self.assertNotIn('lock', self.raisable(model))
        self.assertTrue(self.rows_hold(model, self.plain, self.pata))

    def raisable(self, model):
        context = model.dracorune_context(self.last_input, model.items_list)
        return set(model._transcendence_raisable(context))

    def test_the_proven_optimum_is_the_same_with_and_without_the_pruning(self):
        pieces = [self.plain, self.locked,
                  piece('Cloak', {'vit': 250, 'lock': 3}, 2),
                  piece('Cloak', {'vit': 200, 'lock': 12, 'agi': 30}, 3),
                  piece('Hat', {'vit': 100, 'lock': 6}, 0), piece('Hat', {'vit': 300}, 1)]
        for weights, minimums in (({'lock': 60}, LOCK_MINIMUM),
                                  ({'lock': 5, 'vit': 1, 'agi': 2}, {}),
                                  ({'lock': 1, 'vit': 2}, {'Lock': 15})):
            with self.subTest(weights=weights, minimums=minimums):
                found = []
                for raisable in (None, frozenset()):
                    with (contextlib.nullcontext() if raisable is None else mock.patch.object(
                            SmallModel, '_transcendence_raisable', return_value=raisable)):
                        model = self.model(weights, minimums, pieces=pieces)
                        model.run()
                    self.assertTrue(model.problem.solution_is_proven())
                    found.append(pulp.value(model.problem.pulp_lp.objective))
                self.assertAlmostEqual(found[0], found[1], places=6)
