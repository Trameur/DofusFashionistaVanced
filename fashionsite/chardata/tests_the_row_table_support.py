# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Reads the rows and the objective of a model from its row table, with no solver library in sight."""
import operator

_COMPARE = {'<=': operator.le, '>=': operator.ge, '==': operator.eq}


def coefficients(terms):
    """{variable name: coefficient} of a handle's terms or of an objective, repeats added."""
    if hasattr(terms, 'terms'):
        terms = terms.terms
    merged = {}
    for coefficient, name in terms:
        merged[name] = merged.get(name, 0) + coefficient
    return merged


def evaluate(terms, values):
    """The terms at values, {variable name: number}; a column missing from values counts as 0."""
    if hasattr(terms, 'terms'):
        terms = terms.terms
    return sum(coefficient * values.get(name, 0) for coefficient, name in terms)


def holds(row, values):
    """Whether the row is satisfied at values."""
    return _COMPARE[row.sense](evaluate(row, values), row.rhs)


def row_value(row, values):
    """The row as terms + constant, the way the solver library reads it."""
    return evaluate(row, values) + row.constant


def solved_values(problem):
    """{column name: value} of the last solve, for the columns the solver was given."""
    return {name: problem.value(name) for name in problem.column_names()}
