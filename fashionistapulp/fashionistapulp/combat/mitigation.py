# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""One hit on a target through the stages its version's record enables."""

import functools
import math
import struct
from decimal import ROUND_HALF_UP, Decimal

from fashionistapulp.dofus_constants import percent_resist_cap

ONE_PERCENT = 1 / 100.0
_SINGLE = struct.Struct('<f')


def percent_resisted(value, is_player, game_version):
    """The % resistance a hit meets: a player's stops at the version's cap, anyone else's only where the record caps it."""
    if value is None:
        return None
    from fashionistapulp.combat.rules import load_rules
    rules = load_rules(game_version)
    cap = rules.percent_cap(is_player) if rules is not None else None
    if cap is None and is_player:
        cap = percent_resist_cap(game_version)
    return value if cap is None else min(value, cap)


def is_immune(percent):
    return percent is not None and percent >= 100


def float32(value):
    """value rounded to the nearest single-precision float, as a C# float holds it."""
    return _SINGLE.unpack(_SINGLE.pack(value))[0]


@functools.lru_cache(maxsize=None)
def float32_percent_factor(percent):
    """max(0, 1f - percent * 0.01f) as the client computes it in single precision."""
    return max(0.0, float32(1.0 - float32(float32(percent) * float32(ONE_PERCENT))))


def _rounded(value, rounding):
    if rounding in ('floor', 'floor_float32'):
        return float(math.floor(value))
    if rounding == 'round':
        return float(Decimal(repr(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return value


def percent_stage(value, percent, rules):
    """value after a % resistance: 100 or more stops it, below 0 raises it; an unknown one lets it through."""
    if percent is None:
        return value
    if is_immune(percent):
        return 0.0
    rounding = rules.rounding_of('P')
    if rounding == 'floor_float32':
        return float(math.floor(float32(float32(value) * float32_percent_factor(percent))))
    return _rounded(value * (100 - percent) / 100.0, rounding)


def dealt_step(value, factor, rules):
    """value times one % factor of stage R, 100 being neutral, rounded as the record says."""
    rounding = rules.rounding_of('R')
    if rounding == 'floor_float32':
        return float(math.floor(float32(value * max(factor, 0) * ONE_PERCENT)))
    return _rounded(value * factor / 100.0, rounding)


def mitigated(value, percent, rules, flat=0, dealt=(), after=(), order=None):
    """One hit of value on the target through the enabled stages in the record's order; dealt and after are percent factors, 100 being neutral."""
    if value <= 0:
        return value
    for stage in rules.applied_order() if order is None else order:
        if stage == 'F':
            value = _rounded(value - (flat or 0), rules.rounding_of('F'))
        elif stage == 'P':
            value = max(percent_stage(value, percent, rules), 0)
        elif stage == 'R':
            for factor in dealt:
                value = max(dealt_step(value, factor, rules), 0)
        elif stage == 'Z':
            value = _rounded(max(value, 0), rules.rounding_of('Z'))
        else:
            raise ValueError('stage %s has no code' % stage)
    for factor in after:
        value = value * factor / 100.0
    return max(value, 0)


def expected_hit(rolls, percent, rules, flat=0, dealt=(), after=()):
    """Mean of one hit on the target over its rolls: the two ends unless a stage rounds, then every roll."""
    rolls = list(rolls)
    order = rules.applied_order()
    return sum(mitigated(value, percent, rules, flat, dealt, after, order)
               for value in rolls) / len(rolls)


def needs_every_roll(rules):
    return rules.rounds()
