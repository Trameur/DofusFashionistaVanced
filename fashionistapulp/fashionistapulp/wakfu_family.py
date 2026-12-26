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

"""Wakfu client spell effects for healing, armor, placement and resource removal."""

import collections
import operator
import re

from . import wakfu_criteria
from .wakfu_value_rules import RULES

#: The client action that runs the effects of its group
GROUP_ACTION = 330

CLIENT_FAMILIES = {
    'heal': ('heal',),
    'armor': ('armor',),
    'placement': ('push', 'teleport'),
    'hindrance': ('removal',),
}
FAMILIES = tuple(CLIENT_FAMILIES)

AIM = {'heal': 'ally', 'armor': 'ally', 'placement': 'any', 'hindrance': 'enemy'}

#: Removal actions encode the resource they take.
REMOVED = {55: 'ap', 56: 'ap', 48: 'mp', 57: 'mp', 161: 'range', 194: 'wp', 192: 'wp'}

#: The third parameter pair can select a share of maximum health for heals.
PERCENT_OF_MAXIMUM = (1, 4)

TRUE, AIMED, DISTANCE, DECK, STATE, FALSE, BREED, TEAM, AREA = (
    'true', 'aimed', 'distance', 'deck', 'state', 'false', 'breed', 'team', 'area')

POLICY = {
    'IsEnemy': AIMED, 'IsEnnemy': AIMED, 'HasLineOfSight': TRUE, 'IsTargetCellFree': TRUE,
    'GetDistanceBetweenCasterAndTarget': DISTANCE,
    'IsSpellInDeck': DECK,
    'HasState': STATE, 'HasStateFromUser': STATE, 'GetStateLevel': STATE,
    'HasStateFromLevel': STATE,
    'IsOwnSummon': FALSE, 'IsSummon': FALSE, 'IsCarried': FALSE, 'IsCarrying': FALSE,
    'IsBreedId': BREED, 'GetTeamId': TEAM,
    'CellContainsSpecificEffectArea': AREA,
}

SAME_TEAM, OTHER_TEAM = 'IsSameTeam', 'IsOtherTeam'
READ = frozenset(POLICY) | {SAME_TEAM, OTHER_TEAM, 'True', 'False'}
UNPARSED = 'an expression the criteria reader does not parse'

TEAM_COMPARISON = re.compile(
    r'GetTeamId\("\w+"\)\s*(==|!=)\s*GetTeamId\("\w+"\)')
CALL_NAME = re.compile(r'([A-Za-z_]\w*)\(')
# The client aura test takes a flag and an effect area ID.
AREA_TEST = re.compile(r'CellContainsSpecificEffectArea\((\d+),\s*True\)')

_OPERATORS = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '>': operator.gt,
              '<=': operator.le, '>=': operator.ge}


NO_COST = collections.Counter()


class FamilyRow(collections.namedtuple(
        'FamilyRow', 'id action element base critical critical_read trees conditions '
                     'unless mode hits reach cost percent area recipients',
        defaults=((), frozenset(), frozenset(), 'hit', 1, None, NO_COST, False, False,
                  None))):
    """A spell effect at one level, with parsed conditions and optional armor recipients."""


class FamilySpell(collections.namedtuple(
        'FamilySpell', 'id name breed branch ap wp mp low high unlock level rows skipped')):
    """A castable spell with one effect family and skipped (row ID, reason, functions) entries."""


#: areas holds the effect area IDs on the target's cell.
Context = collections.namedtuple('Context', 'aim distance states deck breed areas',
                                 defaults=(frozenset(),))


def rule(name):
    return RULES[name].value


def prepare(criterion):
    """Return (parsed tree or None, unsupported function names)."""
    text = TEAM_COMPARISON.sub(
        lambda found: SAME_TEAM + '()' if found.group(1) == '==' else OTHER_TEAM + '()',
        criterion.replace('<>', '!='))
    text = AREA_TEST.sub(r'CellContainsSpecificEffectArea(\1)', text)
    try:
        tree = wakfu_criteria.parse(text)
    except wakfu_criteria.CriteriaError:
        named = {name for name in CALL_NAME.findall(text) if name not in READ}
        return None, named or {UNPARSED}
    return tree, wakfu_criteria.functions(tree) - READ


def _number(call, spell, context):
    name, args = call.name, call.args
    if name in (SAME_TEAM, OTHER_TEAM):
        wanted = ('ally', 'any') if name == SAME_TEAM else ('enemy', 'any')
        return context.aim in wanted
    if name == 'True' or name == 'False':
        return name == 'True'
    how = POLICY[name]
    if how == TRUE:
        return True
    if how == AIMED:
        return context.aim in ('enemy', 'any')
    if how == DISTANCE:
        return context.distance
    if how == DECK:
        return args[0] in context.deck
    if how == STATE:
        level = context.states.get(args[0], 0)
        if name == 'HasStateFromLevel' and len(args) > 1:
            return level >= args[1]
        return level if name == 'GetStateLevel' else level > 0
    if how == BREED:
        return context.breed == args[0]
    if how == TEAM:
        return 0
    if how == AREA:
        return args[0] in context.areas
    return False


def _resolved(node, spell, context):
    if isinstance(node, (wakfu_criteria.And, wakfu_criteria.Or)):
        return type(node)(tuple(_resolved(child, spell, context) for child in node.children))
    if isinstance(node, (wakfu_criteria.Not, wakfu_criteria.Hidden)):
        return type(node)(_resolved(node.child, spell, context))
    if isinstance(node, wakfu_criteria.Const):
        return node
    if isinstance(node, wakfu_criteria.Compare):
        return wakfu_criteria.Const(bool(_OPERATORS[node.op](
            _number(node.call, spell, context), node.value)))
    return wakfu_criteria.Const(bool(_number(node, spell, context)))


def never_lands(row):
    return wakfu_criteria.Const(False) in row.trees


def passives_asked(row):
    """Return passive IDs the row requires."""
    asked, left = [], list(row.trees)
    while left:
        node = left.pop()
        if isinstance(node, wakfu_criteria.And):
            left.extend(node.children)
        elif isinstance(node, wakfu_criteria.Call) and node.name == 'IsSpellInDeck':
            asked.append(node.args[0])
    return sorted(asked)


def row_holds(row, spell, context):
    return all(wakfu_criteria.evaluate(_resolved(tree, spell, context), None)
               for tree in row.trees)


def distance(spell, reach):
    """Return caster-to-target distance in cells for the role's reach."""
    if not spell.high:
        return 0
    return max(spell.low, 1) if reach == 'melee' else spell.high


def removal_share(willpower, target=None):
    """Removal starts at 1/2, adds 1/200 per point of willpower advantage and stays within [0, 1]."""
    target = rule('target_willpower') if target is None else target
    asked = rule('removal_share_at_equal_willpower')
    return min(max(asked['at_equal'] + (willpower - target) * asked['per_point'], 0.0), 1.0)


def self_aimed(spell):
    """A self-only spell has range 0."""
    return not spell.high
