# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The hand of cards a turn's casts draw and play (Ecaflip): what it surely holds at each cast, and what it adds to it."""

import copy

from chardata.spell_modifiers import raised_row

# Marks in a turn's caster states the hand
HAND = 'hand'
EMPTY = frozenset()
# A cast put cards in or took some out that nothing tells
UNSURE = None


def read_hand(castable, hands):
    """Hangs on a castable what its cast does to the hand and reads in it."""
    spell_id = castable.spell_id
    moves = hands['moves'].get(spell_id)
    raises = hands['raises'].get(spell_id)
    if not moves and not raises:
        return
    suit, straight = hands['straights'].get(spell_id) or (None, 0)
    castable.hand = dict(moves or {}, holds=hands['holds'], raises=raises or {}, straight=straight,
                         straight_cards=sorted(hands['suits'].get(suit) or ()),
                         plays=sorted(hands['suits'].get((moves or {}).get('plays')) or ()))


def hand_after(castable, hand):
    """The cards surely held once the cast is made, UNSURE when a cast left some unknown."""
    moves = getattr(castable, 'hand', None)
    if not moves:
        return hand
    if moves.get('unsure'):
        return UNSURE
    if moves.get('empties'):
        return EMPTY
    if hand is UNSURE:
        return UNSURE
    if not hand.isdisjoint(moves['plays']):
        return hand.difference(moves['plays'])
    card = moves.get('draws')
    return hand if card is None or len(hand) >= moves['holds'] else hand | {card}


def asks_an_empty_hand(castable):
    """Whether the cast is only priced on the cards it draws itself: it draws none when some are held."""
    return bool((getattr(castable, 'hand', None) or {}).get('from_empty'))


def hand_raise(castable, hand):
    """The base damage the cards held add to the cast."""
    moves = getattr(castable, 'hand', None)
    if not moves or not hand or not moves['raises']:
        return 0
    straight = moves['straight'] if moves['straight'] and hand.issuperset(moves['straight_cards']) else 0
    return sum(moves['raises'].get(card, 0) for card in hand) + straight


def with_hand_raise(castable, amount):
    """The cast with its hits raised by the cards held, its Stack groups read from the hand instead."""
    kept = copy.copy(castable)
    kept.recasts = None
    kept.scored_group = ''
    kept.hand_raise = amount
    kept.plain_alternatives, kept.crit_alternatives = (
        [[raised_row(row, amount) for row in alternative] for alternative in alternatives]
        for alternatives in (castable.plain_alternatives, castable.crit_alternatives))
    kept.alternatives = kept.crit_alternatives if kept.crit else kept.plain_alternatives
    kept.hits = kept.alternatives[0] if kept.alternatives else []
    return kept


def hand_by_cast(spells, order):
    """[the hand at each cast of the order], None for a class without one."""
    if not any(getattr(spell, 'hand', None) for spell in spells):
        return None
    by_name = {spell.name: spell for spell in spells}
    hands = [EMPTY]
    for name, _damage in order or []:
        hands.append(hand_after(by_name.get(name), hands[-1]))
    return hands


def best_raise(castable, drawers, ap):
    """The most the cards drawn with this AP can add to the cast; drawers is {card: the least AP drawing it costs}."""
    moves = castable.hand
    most = {(0, 0): 0}
    for card, worth in moves['raises'].items():
        cost = drawers.get(card)
        if cost is None:
            continue
        for (held, spent), total in list(most.items()):
            if held < moves['holds'] and spent + cost <= ap:
                key = (held + 1, spent + cost)
                most[key] = max(most.get(key, 0), total + worth)
    return max(most.values()) + (moves['straight'] if can_hold_straight(castable, drawers, ap) else 0)


def can_hold_straight(castable, drawers, ap):
    """Whether this AP can draw every card of the suit the cast plays."""
    cards = castable.hand['straight_cards']
    return bool(cards and all(card in drawers for card in cards) and sum(drawers[card] for card in cards) <= ap)
