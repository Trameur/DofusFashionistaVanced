# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

import collections

from .wakfu_db import level_value

# Client enum QE uses 0 for no colour, which a slotted socket cannot use.
RED, GREEN, BLUE, WHITE = 1, 2, 3, 4
RUNE_COLOURS = (RED, GREEN, BLUE)
SOCKET_COLOURS = RUNE_COLOURS + (WHITE,)

NONE, OPTIMISTIC = 'none', 'optimistic'
MODES = (NONE, OPTIMISTIC)

# In costs and requirements, index 0 is tier 1. doubles lists positions with a doubled bonus.
# lines holds (effect, min level, max level, base, per level). names maps language to name.
Rune = collections.namedtuple(
    'Rune', 'id colour stat doubles costs requirements lines names')
Socket = collections.namedtuple(
    'Socket', 'index colour rune tier value doubled shards')


def allowed_tier(rune, item_level):
    return sum(1 for needed in rune.requirements if needed <= (item_level or 0))


def shards_at(rune, tier):
    return sum(rune.costs[:tier])


def value(rune, tier, doubled):
    if rune.stat is None:
        return 0
    if not 1 <= tier <= len(rune.costs):
        raise ValueError('rune %d has no tier %d' % (rune.id, tier))
    holding = [line for line in rune.lines if line[1] <= tier <= line[2]]
    if len(holding) != 1:
        raise ValueError('rune %d has %d lines at tier %d' % (rune.id, len(holding), tier))
    _effect, _low, _high, base, per_level = holding[0]
    number = level_value(base, per_level, tier)
    return number * 2 if doubled else number


def socket_tier(rune, item, cap=None):
    return min(allowed_tier(rune, item.level), cap or len(rune.costs))


def valued(structure):
    return {ident: rune for ident, rune in structure.shards.items() if rune.stat is not None}


def read_options(structure, runes, rune_tier):
    """Tier 0 disables runes."""
    if runes is None:
        mode = NONE
    elif runes in MODES:
        mode = runes
    else:
        raise ValueError('runes are %s or None, got %r' % (', '.join(map(repr, MODES)), runes))
    if rune_tier is None:
        return mode, None
    if not isinstance(rune_tier, int) or isinstance(rune_tier, bool) or rune_tier < 0:
        raise ValueError('rune_tier is a whole number from 0, got %r' % (rune_tier,))
    shards = getattr(structure, 'shards', None) or {}
    top = max((len(rune.costs) for rune in shards.values()), default=None)
    if top is not None and rune_tier > top:
        raise ValueError('rune_tier is 0 to %d, got %r' % (top, rune_tier))
    return (NONE if rune_tier == 0 else mode), rune_tier or None


def sockets_of(item):
    return getattr(item, 'shard_slots', (0, 0))[1]


def entries(sockets):
    out = []
    for socket in sockets or ():
        if isinstance(socket, Socket):
            if socket.rune is not None:
                out.append((socket.colour, socket.rune, socket.tier))
        else:
            out.append(tuple(socket))
    return out


def position_lines(structure, worn, sockets):
    out = {}
    for position, held in (sockets or {}).items():
        if position not in worn:
            continue
        lines = collections.Counter()
        for _colour, ident, tier in entries(held):
            rune = structure.shards.get(ident)
            if (rune is None or rune.stat is None or not isinstance(tier, int)
                    or not 1 <= tier <= len(rune.costs)):
                continue
            stat = structure.get_stat_by_id(rune.stat)
            if stat is not None:
                lines[stat.key] += value(rune, tier, position in rune.doubles)
        out[position] = lines
    return out


def lines(structure, worn, sockets):
    total = collections.Counter()
    for one in position_lines(structure, worn, sockets).values():
        total.update(one)
    return total


def colours(sockets):
    count = collections.Counter()
    for position, held in (sockets or {}).items():
        for colour, _ident, _tier in entries(held):
            count[(position, colour)] += 1
    return count
