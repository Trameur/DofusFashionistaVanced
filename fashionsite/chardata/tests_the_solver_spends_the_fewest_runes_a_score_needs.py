# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Among sets of runes that tie on the score the solver keeps the one with the fewest, and never drops a rune that adds score."""

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input,
                                         element_key, piece, stat_value)

LINE = 50
MINIMUMS = {'Intelligence': LINE, 'Agility': LINE}


def pieces():
    """A hat whose Strength can go to Intelligence or to Agility, and a cloak whose Agility can go to Intelligence."""
    return [piece('Hat', {'str': LINE, 'vit': 10}), piece('Cloak', {'agi': LINE, 'vit': 10})]


def keys(model):
    return sorted(key for _item_id, key in model.chosen_dracorunes())


class TiedRunesTests(BetaModelTestCase):
    """One rune, Strength to Intelligence, meets both minimums; the chain Strength to Agility then Agility to Intelligence meets them too and scores the same."""

    def setUp(self):
        super().setUp()
        self.model = SmallModel(pieces())
        self.model_input = build_input({'vit': 1}, 2, MINIMUMS)

    def solve_on_the_chain(self):
        """Sets the model up and leaves it on a proven solve that spends the two rune chain."""
        self.model.setup(self.model_input)
        chain = [name for name, (_item_id, key) in self.model.dracorune_columns.items()
                 if key in (element_key('str', 'agi'), element_key('agi', 'int'))]
        self.assertEqual(2, len(chain))
        columns = [self.model.problem.pulp_vars[name] for name in chain]
        for column in columns:
            column.lowBound = 1
        try:
            self.model.problem.run()
        finally:
            for column in columns:
                column.lowBound = 0
        self.assertEqual('Optimal', self.model.get_solved_status())
        self.assertEqual([element_key('agi', 'int'), element_key('str', 'agi')], keys(self.model))

    def assert_one_rune(self):
        self.assertEqual([element_key('str', 'int')], keys(self.model))
        self.assertEqual(LINE, stat_value(self.model, 'int'))
        self.assertEqual(LINE, stat_value(self.model, 'agi'))
        self.assertEqual(20, stat_value(self.model, 'vit'))

    def test_a_solve_spends_one_rune_where_one_meets_the_minimums(self):
        result = self.solve(self.model, self.model_input)
        self.assert_one_rune()
        self.assertEqual(1, len(result.dracorunes))

    def test_the_chain_gives_way_to_one_rune_at_the_same_proven_score(self):
        self.solve_on_the_chain()
        self.model._spend_fewest_runes()
        self.assertEqual('Optimal', self.model.get_solved_status())
        self.assertTrue(self.model.solution_is_proven())
        self.assertAlmostEqual(20, self.model.get_search_state()['objective'])
        self.assert_one_rune()

    def test_the_pass_leaves_the_model_as_it_found_it(self):
        self.solve_on_the_chain()
        lp = self.model.problem.pulp_lp
        rows = sorted(lp.constraints)
        bounds = {variable.name: (variable.lowBound, variable.upBound)
                  for variable in lp.variables()}
        objective = str(lp.objective)
        self.model._spend_fewest_runes()
        self.assertEqual(rows, sorted(lp.constraints))
        self.assertEqual(bounds, {variable.name: (variable.lowBound, variable.upBound)
                                  for variable in lp.variables()})
        self.assertEqual(objective, str(lp.objective))


class TheHeldPrefixesNameRealColumnsTests(BetaModelTestCase):
    def test_each_held_prefix_matches_a_column_of_the_model(self):
        model = SmallModel(pieces())
        model.setup(build_input({'vit': 1}, 2, MINIMUMS))
        names = list(model.problem.pulp_vars)
        for prefix in ('x_', 'stat_point_', 'exo_'):
            with self.subTest(prefix=prefix):
                self.assertIn(prefix, model._HELD_PREFIXES)
                self.assertTrue(any(name.startswith(prefix) for name in names))
        for prefix in model._HELD_PREFIXES:
            with self.subTest(held=prefix):
                self.assertTrue(any(name.startswith(prefix) for name in names) or prefix == 'p_')


class ScoringRunesTests(BetaModelTestCase):

    def test_a_second_rune_that_adds_score_is_kept(self):
        model = SmallModel(pieces())
        result = self.solve(model, build_input({'int': 1, 'vit': 1}, 2))
        self.assertEqual([element_key('agi', 'int'), element_key('str', 'int')], keys(model))
        self.assertEqual(2 * LINE, stat_value(model, 'int'))
        self.assertEqual(2, len(result.dracorunes))
        self.assertAlmostEqual(2 * LINE + 20, model.get_search_state()['objective'])

    def test_a_rune_worth_one_point_is_kept(self):
        model = SmallModel([piece('Hat', {'str': LINE}), piece('Cloak', {'agi': 1})])
        self.solve(model, build_input({'int': 1}, 2, {'Intelligence': LINE}))
        self.assertEqual([element_key('agi', 'int'), element_key('str', 'int')], keys(model))
        self.assertEqual(LINE + 1, stat_value(model, 'int'))
