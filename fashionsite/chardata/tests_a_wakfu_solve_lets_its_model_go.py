# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A solved Wakfu model holds its values and not its rows, and CBC reads the same model for it."""

from unittest import mock

from django.test import SimpleTestCase

from fashionistapulp import wakfu_lpproblem
from fashionistapulp.wakfu_lpproblem import RowTableProblem


def problem():
    made = RowTableProblem()
    for name in ('a', 'b', 'c'):
        made.declare_variable(name, 0, 5)
    made.add_row([(2, 'a'), (3, 'b')], '<=', 12, 'weight')
    made.add_row([(1, 'b'), (1, 'c')], '<=', 4)
    made.set_objective([(3, 'a'), (4, 'b'), (1, 'c')])
    return made


class AWakfuSolveLetsItsModelGoTests(SimpleTestCase):
    def solved(self, handed_over):
        """(problem after its run, text of the model CBC was given)."""
        made = problem()
        texts = []
        solve = wakfu_lpproblem._solve

        def read(lp, *args):
            texts.append(str(lp).split('\n', 1)[1])
            self.assertEqual(handed_over, all(row.terms == () for row in made.rows()))
            return solve(lp, *args)

        if handed_over:
            made.hand_over()
        with mock.patch.object(wakfu_lpproblem, '_solve', read):
            made.run()
        return made, texts[0]

    def test_the_solver_gets_the_same_model_and_gives_the_same_answer(self):
        kept, text = self.solved(False)
        gone, same_text = self.solved(True)
        self.assertEqual(text, same_text)
        self.assertEqual(kept.get_search_state(), gone.get_search_state())
        self.assertTrue(gone.solution_is_proven())
        self.assertEqual(kept.value('a'), gone.value('a'))

    def test_the_rows_are_let_go_and_their_names_stay(self):
        gone, _text = self.solved(True)
        self.assertEqual(['weight', '_C1'], gone.row_names())
        self.assertEqual([None, None], [row._constraint for row in gone.rows()])
        self.assertEqual(0, len(gone.pulp_lp.constraints))

    def test_a_problem_that_is_not_handed_over_can_run_again(self):
        kept, _text = self.solved(False)
        kept.row('weight').changeRHS(6)
        kept.run()
        self.assertEqual({'a': 3, 'b': 0, 'c': 4}, {name: kept.value(name) for name in 'abc'})
