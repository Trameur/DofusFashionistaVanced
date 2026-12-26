# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Target masks for combat effects."""

import re

# S, I and J are summons. M is a monster and D is a companion.
PLAYER_LETTERS = frozenset('AHL')
SIDE_LETTERS = frozenset('acCAgsmljidhSMLJIDHx')
HOLDS_FOR_ANYONE = frozenset('pr')
NEVER, CONDITION = 'never', 'condition'
FULL_HP = 100
_TEST = re.compile(r'(\*?)([eEvVfF])(\d+)$')


def mask_tokens(mask):
    return [token.strip() for token in (mask or '').split(',') if token.strip()]


def _holds(letter, number, states, monster_id):
    if letter in 'eE':
        return (number in states) == (letter == 'E')
    if letter in 'vV':
        return (FULL_HP <= number) == (letter == 'V')
    return (number == monster_id) == (letter == 'F')


def why_it_misses_a_player(mask, caster_id=None, caster_states=()):
    """Return None for a hit on a full-HP player with no states, NEVER if players are excluded,
    or CONDITION if a mask test fails."""
    tokens = mask_tokens(mask)
    if not PLAYER_LETTERS & set(tokens):
        return NEVER
    missed = None
    for token in tokens:
        if token in SIDE_LETTERS or token in HOLDS_FOR_ANYONE:
            continue
        test = _TEST.match(token)
        if test is None:
            missed = CONDITION
            continue
        about, letter, number = test.groups()
        if letter == 'F' and not about:
            return NEVER
        if not _holds(letter, int(number), caster_states if about else (),
                      caster_id if about else None):
            missed = CONDITION
    return missed


def reaches_a_player(mask):
    return why_it_misses_a_player(mask) != NEVER
