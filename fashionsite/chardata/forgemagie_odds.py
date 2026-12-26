# -*- coding: utf-8 -*-
"""Published smithmagic odds for Dofus 1.27."""

# Rows give critical success, neutral and critical failure as percentages.
DOCUMENTED_ODDS = (
    {'key': 'remount', 'sc': 66, 'n': 34, 'ec': 0},
    {'key': 'perfect', 'sc': 43, 'n': 50, 'ec': 7},
    {'key': 'remount_hard', 'sc': 15, 'n': 50, 'ec': 35},
    {'key': 'create_best', 'sc': 32, 'n': 50, 'ec': 18},
    {'key': 'create_worst', 'sc': 1, 'n': 22, 'ec': 77},
    {'key': 'create_nosink', 'sc': 1, 'n': 0, 'ec': 99},
)

NEUTRAL_CEILING = 50
CRITICAL_SUCCESS_FLOOR = 1


def get_odds_ladder(ruleset):
    """Return odds as fractions, ordered by increasing critical failure rate."""
    return [{'sc': row['sc'] / 100.0,
             'n': row['n'] / 100.0,
             'ec': row['ec'] / 100.0}
            for row in sorted(get_documented_odds(ruleset),
                              key=lambda row: row['ec'])]


def get_documented_odds(ruleset):
    """Return the published rows for the ruleset, or an empty sequence."""
    return DOCUMENTED_ODDS if ruleset == 'retro' else ()
