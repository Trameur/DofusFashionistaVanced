# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The spells a player puts in the deck of a Wakfu build: 12 active and 6 passive slots.

The deck lives in Char.options under its own key, beside the choices of
wakfu_build_options, so neither write touches the other. The slot levels and the passives
come from the client, through the generated block of wakfu_sublimations.
"""

import collections

from chardata.char_blobs import read_char_blob
from chardata.wakfu_build_options import write_options
from fashionistapulp import wakfu_legality, wakfu_sublimations

KEY = 'wakfu_deck'

ACTIVE_UNKNOWN = 'active unknown'
ACTIVE_LEVEL = 'active level'
ACTIVE_TWICE = 'active twice'
ACTIVE_SLOTS = 'active slots'

Deck = collections.namedtuple('Deck', 'actives passives', defaults=((), ()))


def slot_levels():
    """(levels that open an active slot, levels that open a passive one), in slot order."""
    block = wakfu_sublimations.load()
    return (tuple(getattr(block, 'ACTIVE_SLOT_LEVELS', ())),
            tuple(getattr(block, 'PASSIVE_SLOT_LEVELS', ())))


def slots_open(level):
    """(active slots, passive slots) a character of this level has."""
    return wakfu_sublimations.active_slots_open(level), wakfu_sublimations.slots_open(level)


def read(char):
    """The deck of the char; what is not a list of spell ids reads as empty."""
    options = read_char_blob(char.options, {}, 'options', char)
    held = options.get(KEY) if isinstance(options, dict) else None

    def ids(name):
        kept = held.get(name) if isinstance(held, dict) else None
        return tuple(one for one in kept if type(one) is int) \
            if isinstance(kept, (list, tuple)) else ()
    return Deck(ids('actives'), ids('passives'))


class StaleDeck(Exception):
    pass


def store(char, deck, before=None, shown=None):
    """Save the deck on the char; an empty deck removes the key."""
    def check(row):
        nonlocal deck
        current = read(row)
        if current == before:
            return

        def merge(old, displayed, posted, saved):
            if set(posted) in (set(displayed), set(saved)):
                return saved
            if set(saved) not in (set(old), set(displayed)):
                raise StaleDeck
            return posted

        deck = Deck(*(merge(*kind) for kind in zip(before, shown or before, deck, current)))

    def change(options):
        options.pop(KEY, None)
        if deck.actives or deck.passives:
            options[KEY] = {'actives': list(deck.actives), 'passives': list(deck.passives)}
    write_options(char, change, check=check if before is not None else None)


def violations(deck, class_id, level, unlocks):
    """[(rule, text)] of a deck. unlocks: {active spell id: unlock level} of the class."""
    found = []
    for ident, times in sorted(collections.Counter(deck.actives).items()):
        if times > 1:
            found.append((ACTIVE_TWICE, 'active %d is chosen %d times' % (ident, times)))
        if ident not in unlocks:
            found.append((ACTIVE_UNKNOWN, 'active %d is not a spell of the class' % ident))
        elif unlocks[ident] > level:
            found.append((ACTIVE_LEVEL, 'active %d unlocks at level %d, above the build '
                          'level %d' % (ident, unlocks[ident], level)))
    opened = slots_open(level)[0]
    if len(set(deck.actives)) > opened:
        found.append((ACTIVE_SLOTS, '%d actives are chosen, level %d opens %d slots'
                      % (len(set(deck.actives)), level, opened)))
    return found + wakfu_legality.passive_violations(level, class_id, deck.passives)


def playable(deck, class_id, level, unlocks):
    """The part of a deck this class can wear at this level, the first spells kept."""
    actives, passives = slots_open(level)
    known = set(wakfu_sublimations.passives_of(class_id, level))
    return Deck(
        tuple(one for one in dict.fromkeys(deck.actives)
              if unlocks.get(one, level + 1) <= level)[:actives],
        tuple(one for one in dict.fromkeys(deck.passives) if one in known)[:passives])
