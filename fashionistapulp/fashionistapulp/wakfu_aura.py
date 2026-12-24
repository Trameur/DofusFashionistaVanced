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

"""The aura of a Wakfu class, read from the client effect tables of items_wakfu.db.

A class has an aura when its spells test whether a cell holds one of its effect areas
(CellContainsSpecificEffectArea, IsOwnSpecificArea). The aura's bonus is a trigger row of
action 1093 whose criteria above it ask that the triggering target stands in those areas:
on the other team it is a share of damage inflicted, on the caster's team a share of heals.
The Bellaphone's Bellaura is the one class aura of 1.94.
"""

import collections
import json
import re

#: The client action of a trigger-time share of damage or heals, in percent of params[0]
SHARE_ACTION = 1093

AREA_CALL = re.compile(r'\b(?:CellContainsSpecificEffectArea|IsOwnSpecificArea)\((\d+)')
OTHER_TEAM = re.compile(r'GetTeamId\("triggeringTarget"\)\s*(?:<>|!=)\s*GetTeamId\("caster"\)')
SAME_TEAM = re.compile(r'GetTeamId\("triggeringTarget"\)\s*==\s*GetTeamId\("caster"\)')


class Aura(collections.namedtuple('Aura', 'areas damage heal effects')):
    """areas: the client effect area ids the shares are gated on; damage and heal: percent added to the
    damage inflicted on an enemy and to the heals given to an ally standing in it; effects:
    the client effect ids those shares come from."""


def class_areas(conn, class_id):
    """Effect area ids the criteria of the class's client spells test, at any depth."""
    areas = set()
    for (criterion,) in conn.execute(
            'WITH RECURSIVE tree(effect) AS ('
            ' SELECT client_spell_effects.effect FROM client_spell_effects JOIN client_spells'
            ' ON client_spells.id = client_spell_effects.spell WHERE client_spells.breed = ?'
            ' UNION SELECT effect_groups.effect FROM effect_groups'
            ' JOIN tree ON effect_groups.group_id = tree.effect)'
            ' SELECT criterion FROM effects JOIN tree ON effects.id = tree.effect'
            " WHERE criterion LIKE '%SpecificEffectArea%' OR criterion LIKE '%OwnSpecificArea%'",
            (class_id,)):
        areas.update(int(found) for found in AREA_CALL.findall(criterion))
    return frozenset(areas)


def _chain(conn, effect):
    """Criteria of the effect and of every group above it."""
    out = []
    while effect is not None:
        found = conn.execute('SELECT container_type, container, criterion FROM effects'
                             ' WHERE id = ?', (effect,)).fetchone()
        if found is None:
            break
        out.append(found[2] or '')
        effect = found[1] if found[0] == 'GROUP' else None
    return out


def class_aura(conn, class_id):
    """The Aura of the class, or None when its spells test no effect area or no share
    is gated on standing in one."""
    candidates = []
    for effect, params in conn.execute(
            'SELECT id, params FROM effects WHERE action = ?', (SHARE_ACTION,)):
        chain = _chain(conn, effect)
        named = {int(found) for text in chain for found in AREA_CALL.findall(text)}
        if named:
            candidates.append((effect, params, chain, named))
    if not candidates:
        return None
    areas = class_areas(conn, class_id)
    shares = {'damage': 0, 'heal': 0}
    used, gated = [], set()
    for effect, params, chain, named in candidates:
        if not named <= areas:
            continue
        other = any(OTHER_TEAM.search(text) for text in chain)
        same = any(SAME_TEAM.search(text) for text in chain)
        if other == same:
            continue
        values = json.loads(params or '[]')
        if not values:
            continue
        side = 'damage' if other else 'heal'
        shares[side] = max(shares[side], values[0])
        used.append(effect)
        gated |= named
    if not used:
        return None
    return Aura(frozenset(gated), shares['damage'], shares['heal'], tuple(sorted(used)))
