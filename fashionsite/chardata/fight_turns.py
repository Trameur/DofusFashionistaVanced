# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""How many turns in a row one side needs to take all of the other's HP."""

from django.utils.translation import gettext, ngettext
from django.utils.translation import gettext_lazy as _lazy

MAX_TURNS = 10
MORE = MAX_TURNS + 1
NEXT_TURN = ('turn_begin', 'turn_end')

TURNS_NOTE = _lazy('Turn counts repeat the strongest turn the cooldowns allow, at average rolls. Poisons '
                   'count from the next turn on; later hits, heals, shields, movement, stolen AP and '
                   'buffs kept between turns are not counted.')


def count_turns(hp, play, most):
    """The turns that take hp, MORE past the cap, None when they deal nothing. play(turn) is the (damage
    at once, damage counted from the next turn on) of a turn, called in order; most is above any turn."""
    if not hp or most <= 0:
        return None
    left, later, dealt = hp, 0, 0
    for turn in range(1, MAX_TURNS + 1):
        left -= later
        if left <= 0:
            return turn
        if dealt and left > most * (MAX_TURNS - turn + 1):
            return MORE
        now, later = play(turn)
        left -= now
        dealt += now + later
        if left <= 0:
            return turn
    return MORE if dealt else None


def ready_again(turn, cooldown):
    """The first turn a spell cast on this one can be cast again."""
    return turn + max(cooldown or 0, 1)


def turns_of_casts(hp, spells, partners, ap, shown, search, landed):
    """count_turns of a build: each turn is search(castables, ap) -> (total, order) over the spells off
    cooldown, landed(castables, order) its damage. shown is the (total, order) of the turn with every
    spell ready: it picks which spell of each variant pair the build holds, then the first cast does."""
    total, order = shown
    by_name = {spell.name: index for index, spell in enumerate(spells)}
    barred = set()

    def hold(names):
        for name in names:
            barred.update(partners.get(by_name[name], ()))

    hold(name for name, _damage in order)
    ready_at = [getattr(spell, 'first_turn', None) or 1 for spell in spells]
    everything = frozenset(range(len(spells)))
    searched = [(ap, everything, order, landed(spells, order))]
    lost = [0]

    def turn_among(ready, left):
        for ap_then, pool, found, dealt in searched:
            if ap_then == left and ready <= pool and all(by_name[name] in ready for name, _damage in found):
                return found, dealt
        castables = [spells[index] for index in sorted(ready)]
        found = search(castables, left)[1] if castables and left > 0 else []
        dealt = landed(castables, found) if found else (0, 0)
        searched.append((left, ready, found, dealt))
        return found, dealt

    def play(turn):
        ready = frozenset(index for index in everything - barred if ready_at[index] <= turn)
        found, dealt = turn_among(ready, ap - lost[0])
        lost[0] = 0
        for name, _damage in found:
            spell = spells[by_name[name]]
            ready_at[by_name[name]] = ready_again(turn, getattr(spell, 'cooldown', None))
            lost[0] += getattr(spell, 'ap_lost_next_turn', 0) or 0
        hold(name for name, _damage in found)
        return dealt

    return count_turns(hp, play, int(total) + 2)


def turns_field(turns, on_you=False):
    """{'count', 'text'} of a count_turns, MORE being the count past the cap, None when there is nothing to say."""
    if turns is None:
        return None
    if turns > MAX_TURNS:
        text = (gettext('More than %(count)s turns to take all of your HP') if on_you
                else gettext('More than %(count)s turns to take all of its HP'))
    elif on_you:
        text = ngettext('About %(count)s turn to take all of your HP',
                        'About %(count)s turns to take all of your HP', turns)
    else:
        text = ngettext('About %(count)s turn to take all of its HP',
                        'About %(count)s turns to take all of its HP', turns)
    return {'count': turns, 'text': text % {'count': min(turns, MAX_TURNS)}}


def share_of_hp(total, hp):
    """The percent of HP a turn takes, never 100 for a turn that leaves some."""
    if not hp:
        return None
    share = int(round(100.0 * total / hp))
    return min(share, 99) if total < hp else share
