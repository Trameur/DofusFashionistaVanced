# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The rows the Wakfu row table owns are the problem the solver reads, through removals and a rebuild."""
import os
import tempfile

from django.test import SimpleTestCase, TestCase
from pulp import LpContinuous, LpInteger, LpMaximize, LpProblem, LpVariable

from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _solver_available
from chardata.tests_the_row_table_support import holds
from fashionistapulp.wakfu_lpproblem import RowHandle, RowTableProblem


def _mps(lp):
    handle, path = tempfile.mkstemp(suffix='.mps')
    os.close(handle)
    try:
        lp.writeMPS(path)
        with open(path, 'rb') as written:
            return written.read()
    finally:
        os.remove(path)


def _reference_mps(problem):
    """The problem written from its row table alone, with the library's plain API."""
    lp = LpProblem('The Whiskas Problem', LpMaximize)
    columns = {}

    def expression(terms):
        total = 0
        for coefficient, name in terms:
            if name not in columns:
                low, high, integer = problem.variable_spec(name)
                columns[name] = LpVariable(name, low, high, LpInteger if integer else LpContinuous)
            total = total + coefficient * columns[name]
        return total

    for row in problem.rows():
        built = expression(row.terms)
        if row.sense == '<=':
            lp.addConstraint(built <= row.rhs, row.name)
        elif row.sense == '>=':
            lp.addConstraint(built >= row.rhs, row.name)
        else:
            lp.addConstraint(built == row.rhs, row.name)
    lp.objective = expression(problem.objective_terms())
    return _mps(lp)


class RowHandleTests(SimpleTestCase):

    def _problem(self):
        problem = RowTableProblem()
        problem.declare_variable('a', 0, 10)
        problem.declare_variable('b', 0, 10)
        return problem

    def test_change_rhs_and_the_constant_round_trip(self):
        problem = self._problem()
        row = problem.add_row([(1, 'a'), (2, 'b')], '<=', 4, 'cap')
        self.assertIsInstance(row, RowHandle)
        self.assertEqual(-4, row.constant)
        self.assertEqual(-4, problem.pulp_lp.constraints['cap'].constant)
        row.changeRHS(9)
        self.assertEqual(9, row.rhs)
        self.assertEqual(-9, row.constant)
        self.assertEqual(-9, problem.pulp_lp.constraints['cap'].constant)
        row.changeRHS(4)
        self.assertEqual(-4, problem.pulp_lp.constraints['cap'].constant)

    def test_an_unchanged_right_hand_side_touches_nothing(self):
        problem = self._problem()
        row = problem.add_row([(1, 'a')], '<=', 4, 'cap')
        live = problem.pulp_lp.constraints['cap']
        calls = []
        problem._row_changed = calls.append
        row.changeRHS(4)
        self.assertEqual([], calls)
        row.changeRHS(5)
        self.assertEqual([row], calls)
        self.assertIs(live, problem.pulp_lp.constraints['cap'])

    def test_a_duplicate_name_is_refused(self):
        problem = self._problem()
        problem.add_row([(1, 'a')], '<=', 4, 'cap')
        with self.assertRaises(ValueError):
            problem.add_row([(1, 'b')], '<=', 4, 'cap')

    def test_an_unnamed_row_is_numbered_as_the_library_numbers_it(self):
        problem = self._problem()
        first = problem.add_row([(1, 'a')], '<=', 4)
        problem.add_row([(1, 'b')], '==', 2, 'named')
        second = problem.add_row([(1, 'b')], '>=', 1)
        self.assertEqual(['_C1', 'named', '_C2'], problem.row_names())
        self.assertEqual(['_C1', 'named', '_C2'], list(problem.pulp_lp.constraints))
        self.assertEqual(('_C1', '_C2'), (first.name, second.name))

    def test_a_row_naming_an_unknown_variable_is_refused(self):
        with self.assertRaises(KeyError):
            self._problem().add_row([(1, 'missing')], '<=', 4)

    def test_a_row_with_no_term_is_a_handle_and_no_row(self):
        problem = self._problem()
        row = problem.add_row([], '<=', 4)
        self.assertEqual((), row.terms)
        self.assertEqual([], problem.row_names())
        with self.assertRaises(TypeError):
            problem.add_row([], '<=', -1)

    def test_only_the_variables_a_row_names_are_columns(self):
        problem = self._problem()
        problem.add_row([(1, 'a')], '<=', 4, 'cap')
        problem.set_objective([(1, 'a')])
        self.assertEqual(['a'], [v.name for v in problem.pulp_lp.variables()])

    def test_a_column_declared_again_with_another_bound_builds_the_problem_again(self):
        problem = self._problem()
        problem.add_row([(1, 'a')], '<=', 4, 'one')
        problem.set_objective([(1, 'a')])
        problem.pulp_lp
        problem.declare_variable('a', 0, 7)
        column = [v for v in problem.pulp_lp.variables() if v.name == 'a'][0]
        self.assertEqual(7, column.upBound)


class ALevelRowChangesTheSolutionTests(TestCase):

    def test_the_solution_follows_a_changed_right_hand_side(self):
        if not _solver_available():
            self.skipTest('no solver')
        problem = RowTableProblem()
        problem.declare_variable('x_a', 0, 20)
        problem.declare_variable('x_b', 0, 20)
        level = problem.restriction_lt_eq(3, [(1, 'x', 'a')])
        problem.restriction_lt_eq(7, [(1, 'x', 'b')])
        problem.set_objective([(1, 'x_a'), (1, 'x_b')])
        problem.run()
        self.assertEqual((3, 7), (problem.value('x_a'), problem.value('x_b')))
        level.changeRHS(11)
        problem.run()
        self.assertEqual((11, 7), (problem.value('x_a'), problem.value('x_b')))
        self.assertTrue(holds(level, {'x_a': problem.value('x_a')}))
