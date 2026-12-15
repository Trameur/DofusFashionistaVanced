# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build that keeps its exos global gets each asked exo as +1 for the whole build, as before exos were placed: no piece named, no lock read; a build without the key, or set to piece, keeps placement."""

from unittest import mock

import pulp

from chardata.dracorune_fixtures import NOT_ASKED, BetaModelTestCase, SmallModel, piece, stat_value
from chardata.transcendence_fixtures import exo_input, exo_value
from fashionistapulp.model import Model


def placed_columns(model):
    return [name for name in model.problem.pulp_vars if name.startswith('exoon_')]


class AGlobalExoIsABuildPointOnNoPieceTests(BetaModelTestCase):

    def global_input(self, weights, allowed=NOT_ASKED, **exos):
        found = exo_input(weights, allowed, **exos)
        found.options['exo_placement'] = 'global'
        return found

    def objective(self, model):
        return pulp.value(model.problem.pulp_lp.objective)

    def before_placement(self, pieces, model_input):
        """The objective of the model as it was before exos were placed: the version places none."""
        model = SmallModel(pieces)
        with mock.patch.object(Model, '_exos_placeable', new_callable=mock.PropertyMock,
                               return_value=False):
            self.solve(model, model_input)
            return self.objective(model), exo_value(model, 'ap')

    def test_global_mode_matches_the_model_before_placement_where_no_piece_can_take_the_exo(self):
        cases = {
            'every piece has the stat': (lambda: [piece('Hat', {'ap': 1}), piece('Cloak', {'ap': 1})],
                                         {'ap': 1000, 'vit': 1}, NOT_ASKED),
            'the free piece carries a rune': (
                lambda: [piece('Hat', {'ap': 1, 'vit': 1000}), piece('Belt', {})],
                {'ap': 1000, 'vit': 20}, 1),
        }
        for name, (pieces, weights, allowed) in cases.items():
            with self.subTest(case=name):
                model = SmallModel(pieces())
                minimal = self.solve(model, self.global_input(weights, allowed, ap_exo=True))
                before, before_exo = self.before_placement(pieces(), exo_input(weights, allowed,
                                                                               ap_exo=True))
                self.assertAlmostEqual(before, self.objective(model))
                placed = SmallModel(pieces())
                self.solve(placed, exo_input(weights, allowed, ap_exo=True))
                self.assertLess(self.objective(placed), self.objective(model))
                self.assertEqual(1, exo_value(model, 'ap'))
                self.assertEqual(1, before_exo)
                self.assertIsNone(minimal.placed_exos)

    def test_global_mode_still_grants_the_point_on_a_piece_that_has_the_stat(self):
        model = SmallModel([piece('Hat', {'ap': 1})])
        minimal = self.solve(model, self.global_input({'ap': 1000, 'vit': 1}, ap_exo=True))
        self.assertEqual(2, stat_value(model, 'ap'))
        self.assertEqual([], placed_columns(model))
        self.assertIsNone(minimal.placed_exos)

    def test_global_mode_still_caps_each_stat_at_one_exo(self):
        model = SmallModel([piece('Hat', {}), piece('Cloak', {})])
        self.solve(model, self.global_input({'ap': 1000, 'vit': 1}, ap_exo=True))
        self.assertEqual(1, stat_value(model, 'ap'))

    def test_the_missing_key_and_piece_keep_placement(self):
        for value in (None, 'piece'):
            with self.subTest(exo_placement=value):
                model = SmallModel([piece('Hat', {'ap': 1})])
                model_input = exo_input({'ap': 1000, 'vit': 1}, NOT_ASKED, ap_exo=True)
                if value is not None:
                    model_input.options['exo_placement'] = value
                minimal = self.solve(model, model_input)
                self.assertEqual(1, stat_value(model, 'ap'))
                self.assertEqual({}, minimal.placed_exos)

    def test_a_reused_model_follows_each_builds_choice(self):
        hat, cloak = piece('Hat', {'ap': 1}), piece('Cloak', {})
        model = SmallModel([hat, cloak])
        weights = {'ap': 1000, 'vit': 1}
        self.assertIsNone(self.solve(model, self.global_input(weights, ap_exo=True)).placed_exos)
        placed = self.solve(model, exo_input(weights, NOT_ASKED, ap_exo=True))
        self.assertEqual({'cloak': (cloak.id, 'ap')}, placed.placed_exos)
        self.assertIsNone(self.solve(model, self.global_input(weights, ap_exo=True)).placed_exos)
        self.assertEqual([], placed_columns(model))

    def test_global_mode_ignores_the_exo_locks(self):
        hat = piece('Hat', {})
        model = SmallModel([hat])
        model_input = self.global_input({'vit': 1})
        model_input.locked_equips = {'hat': hat.id}
        model_input.options['exo_locks'] = {'hat': 'range'}
        minimal = self.solve(model, model_input)
        self.assertEqual(0, exo_value(model, 'range'))
        self.assertEqual([], placed_columns(model))
        self.assertIsNone(minimal.placed_exos)
