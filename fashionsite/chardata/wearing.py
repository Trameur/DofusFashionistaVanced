# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Extra damage caused by resistance loss on each hit."""

from typing import NamedTuple

from chardata.targets import ELEMENTS


class Wear(NamedTuple):
    """Resistance lost per element in percentage points, and the maximum hit count."""
    percent: tuple
    hits: int


def _worn(target, element, hits):
    place = ELEMENTS.index(element)
    percent = list(target.percent)
    percent[place] -= hits * target.wears.percent[place]
    return target.replace(percent=tuple(percent))


def let_through(casts, target):
    """Return expected extra damage. Each hit lands before its resistance loss.
    Each cast contains [(odds, [(element, damage function)])] with odds summing to 1."""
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
