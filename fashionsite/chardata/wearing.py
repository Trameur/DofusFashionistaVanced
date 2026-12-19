# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A resistance that wears down at each hit: what it lets through over the casts of a turn, one hit after the other."""

from typing import NamedTuple

from chardata.targets import ELEMENTS


class Wear(NamedTuple):
    """The % a hit takes off the resistance in its own element, and how many hits take some off."""
    percent: tuple
    hits: int


def _worn(target, element, hits):
    place = ELEMENTS.index(element)
    percent = list(target.percent)
    percent[place] -= hits * target.wears.percent[place]
    return target.replace(percent=tuple(percent))


def let_through(casts, target):
    """Mean HP these casts take from the target past what they take while nothing is worn, each hit landing before it wears;
    a cast is its outcomes, [(odds, [(element, damage on a target)])], the odds summing to 1."""
    most = target.wears.hits
    taken = {element: [1.0] + [0.0] * most for element in ELEMENTS}
    more = 0.0
    for outcomes in casts:
        after = {element: [0.0] * (most + 1) for element in ELEMENTS}
        for odds, hits in outcomes:
            here = dict(taken)
            for element, damage in hits:
                if element not in here:
                    continue
                fresh = damage(target)
                more += odds * sum(chance * (damage(_worn(target, element, count)) - fresh)
                                   for count, chance in enumerate(here[element]) if count and chance)
                *fewer, last, full = here[element]
                here[element] = [0.0] + fewer + [last + full]
            for element, chances in here.items():
                after[element] = [kept + odds * chance for kept, chance in zip(after[element], chances)]
        taken = after
    return more
