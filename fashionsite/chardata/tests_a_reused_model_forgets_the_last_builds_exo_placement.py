# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pooled model set up for one build, then another, places only the exos the last one asks: no column, row or term of the previous placement stays in the LP."""

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, piece
from chardata.transcendence_fixtures import exo_input, exo_value

PREFIX = 'exoon'


def traces(model):
    lp = model.problem.pulp_lp
    return {'columns': sorted(v.name for v in lp.variables() if v.name.startswith(PREFIX)),
            'known': sorted(v.name for v in lp._variables if v.name.startswith(PREFIX)),
            'variables': sorted(name for name in model.problem.pulp_vars if name.startswith(PREFIX)),
            'rows': sorted(name for name in lp.constraints if name.startswith(PREFIX)),
            'exo_rows': sorted(v.name for key in ('ap', 'mp', 'range')
                               for v in model.restrictions.exo_constraints[key].keys()
                               if v.name.startswith(PREFIX))}


class AReusedModelForgetsTheLastBuildsExoPlacementTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.hat, self.cloak = piece('Hat', {'ap': 1}), piece('Cloak', {})
        self.model = SmallModel([self.hat, self.cloak])

    def solve(self, **exos):
        return super().solve(self.model, exo_input({'ap': 1000, 'mp': 1000, 'vit': 1}, 1, **exos))

    def test_an_option_turned_off_leaves_no_trace_and_no_point(self):
        self.solve(ap_exo=True, mp_exo=True)
        self.assertEqual((1, 1), (exo_value(self.model, 'ap'), exo_value(self.model, 'mp')))
        for exos in ({'ap_exo': False}, {'mp_exo': 'gelano'}):
            with self.subTest(exos=exos):
                minimal = self.solve(**exos)
                self.assertEqual((0, 0), (exo_value(self.model, 'ap'), exo_value(self.model, 'mp')))
                self.assertEqual({}, minimal.placed_exos)
                self.assertEqual({name: [] for name in traces(self.model)}, traces(self.model))

    def test_an_option_turned_back_on_places_as_a_fresh_model_does(self):
        self.solve(mp_exo=True)
        self.solve()
        minimal = self.solve(ap_exo=True)
        fresh = SmallModel([self.hat, self.cloak])
        expected = super().solve(fresh, exo_input({'ap': 1000, 'mp': 1000, 'vit': 1}, 1, ap_exo=True))
        self.assertEqual(expected.placed_exos, minimal.placed_exos)
        self.assertEqual({'cloak': (self.cloak.id, 'ap')}, minimal.placed_exos)
        self.assertEqual(traces(fresh), traces(self.model))
