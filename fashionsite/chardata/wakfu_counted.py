# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Which Wakfu effects count in the optimizer and build totals."""

import html

from django.utils.html import strip_tags
from django.utils.translation import gettext_lazy

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_encyclopedia_data as data
from fashionistapulp import wakfu_sublimations

FULL, PART, NONE = 'full', 'part', 'none'
TOTALS_ONLY, FIRST_TURN, NEVER = 'totals', 'first', 'never'
# Capped conversions show the cap on a separate line.
CAPPED_CONVERSION = 7
# Map each verdict to (effect note, card label).
WORDS = {
    NONE: (gettext_lazy('The optimizer and the totals of a build do not count this effect.'),
           gettext_lazy('Not counted in builds')),
    PART: (gettext_lazy('The optimizer and the totals of a build count only part of this effect.'),
           gettext_lazy('Counted in part')),
    TOTALS_ONLY: (gettext_lazy('The totals of a build count this effect, the optimizer does not.'),
                  gettext_lazy('Not counted by the optimizer')),
    FIRST_TURN: (gettext_lazy('The totals count this effect as on the first turn only.'),
                 gettext_lazy('Counted for the first turn')),
    NEVER: (gettext_lazy('The optimizer never proposes this sublimation.'),
            gettext_lazy('Never proposed by the optimizer')),
}


def counted(entry, lines):
    """Return FULL, PART or NONE based on flags and matching effect text lines."""
    held = sum(len(entry[name]) for name in ('lines', 'shares', 'conversions')) if entry else 0
    if not held:
        return NONE if lines else FULL
    held += sum(len(one) == CAPPED_CONVERSION for one in entry['conversions'])
    shown = sum(bool(line.strip()) and not line.endswith(':') for line in lines)
    return PART if entry['uncounted'] or held < shown else FULL


def state_verdicts(state, lines):
    """Return the WORDS keys for a sublimation or worn item state."""
    block = wakfu_sublimations.load()
    if block is None:
        return []
    scrolls = [item for item, row in block.SUBLIMATIONS.items() if row[0] == state]
    worn = any(state == held for pairs in block.GEAR_STATES.values() for held, _level in pairs)
    if not scrolls and not worn:
        return []
    entry = block.STATES.get(state)
    share = counted(entry, [html.unescape(strip_tags(line.text)) for line in lines])
    found = []
    if share != FULL:
        found.append(share)
    elif worn and entry and not wakfu_sublimations.is_plain(entry):
        found.append(TOTALS_ONLY)
    elif entry and entry.get('first_turn'):
        found.append(FIRST_TURN)
    if scrolls and not any(wakfu_sublimations.is_offered(item, block) for item in scrolls):
        found.append(NEVER)
    return found


def notes(verdicts):
    return [str(WORDS[one][0]) for one in verdicts]


def marks(verdicts):
    return [str(WORDS[one][1]) for one in verdicts]


def state_notes(state, lines):
    return notes(state_verdicts(state, lines))


def item_notes(item_id, language):
    """Return {'name', 'note'} entries for item effects that are not fully counted."""
    return [{'name': state.name, 'note': note}
            for state in catalogue_data.worn_states(item_id, language)
            for note in state_notes(state.id, state.lines)] + [
        {'name': html.unescape(strip_tags(line.text)), 'note': note}
        for line in data.uncounted_lines(item_id, language) for note in notes([NONE])]


def item_marks(item_id, language):
    """Use the partial label when any item effect is omitted from the optimizer."""
    found = {verdict for state in catalogue_data.worn_states(item_id, language)
             for verdict in state_verdicts(state.id, state.lines)}
    if found & {NONE, PART, TOTALS_ONLY} or item_id in data.index(language).uncounted:
        return marks([PART])
    return marks(sorted(found))
