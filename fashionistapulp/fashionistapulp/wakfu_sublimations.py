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

"""Wakfu sublimations, gear states and class passives: the one place their rules live.

The numbers come from the generated block wakfu_special_items (client tables 66, 67, 68
and 29, items.json type 812 and the client code); nothing here types one of them.
"""

import collections
import math
import re

from .wakfu_db import effect_value, level_value
from .wakfu_runes import WHITE

NONE, OPTIMISTIC = 'none', 'optimistic'
MODES = (NONE, OPTIMISTIC)
SOLVE = 'solve'
PASSIVE_MODES = (SOLVE, NONE)

KIND_NORMAL, KIND_RELIC, KIND_EPIC = 'normal', 'relic', 'epic'
SPECIAL_KINDS = (KIND_RELIC, KIND_EPIC)

# What a chosen source is: a sublimation item, a worn piece with state lines, a passive
SUBLIMATION, GEAR, PASSIVE = 'sublimation', 'gear', 'passive'

# The families a player may opt into
OPT_IN_FAMILIES = 'EFGH'
#: What the client runs under "elemental masteries are set to 0"
ZEROED_MASTERY_ACTIONS = frozenset((560, 561, 562, 563))

# The function of a condition that reads the totals at the start of the first turn, after
# every effect of the start of the fight
LATE = 'GetCharacLate'
# A sum of stats, each with its count, one of which may be the character's level; the level a
# state is counted at; alternatives, each a tuple of conditions that hold together
SUM, STATE_LEVEL, ANY = 'GetCharacSum', 'StateLevel', 'any'
LEVEL_TERM = 'character level'
WEAPON = 'HasWeaponType'
_WEAPON_KEY = 'weapons of type '

# summed: the levels added up, cap: the state's own (None for none), counted: the level the
# fight reads, condition: whether its lines are free of conditions or one of the guarded
# ones holds, lines: {key: value} it gives
StateReport = collections.namedtuple(
    'StateReport', 'summed cap counted family condition lines')

_STAT_COMPARE = re.compile(
    r'GetCharac\("(\w+)"[^)]*\)\s*(>=|<=|>|<|==|!=)\s*'
    r'(?:GetCharac\("(\w+)"[^)]*\)|(-?\d+))')

_OPERATORS = {
    '>=': lambda left, right: left >= right,
    '<=': lambda left, right: left <= right,
    '>': lambda left, right: left > right,
    '<': lambda left, right: left < right,
    '==': lambda left, right: left == right,
    '!=': lambda left, right: left != right,
}


def load():
    """The generated block module, or None where it has not been written."""
    try:
        from . import wakfu_special_items
    except ImportError:
        return None
    return wakfu_special_items


def read_options(structure, sublimations, passives):
    """(mode, passive mode) of the sublimations and passives arguments; ValueError on a bad one.

    None means NONE for both. The structure is not read: the modes name no count.
    """
    if sublimations is None:
        mode = NONE
    elif sublimations in MODES:
        mode = sublimations
    else:
        raise ValueError('sublimations are %s or None, got %r'
                         % (', '.join(map(repr, MODES)), sublimations))
    if passives is None:
        passive_mode = NONE
    elif passives in PASSIVE_MODES:
        passive_mode = passives
    else:
        raise ValueError('passives are %s or None, got %r'
                         % (', '.join(map(repr, PASSIVE_MODES)), passives))
    return mode, passive_mode


def read_opt_in(opt_in):
    """{family: rate} of an opt-in argument, whole families E to H and rates in [0, 1]."""
    out = {}
    for family, rate in dict(opt_in or {}).items():
        if family not in OPT_IN_FAMILIES or len(family) != 1:
            raise ValueError('opt-in families are %s, got %r' % (OPT_IN_FAMILIES, family))
        if (isinstance(rate, bool) or not isinstance(rate, (int, float))
                or not 0 <= rate <= 1):
            raise ValueError('an opt-in rate is a number from 0 to 1, got %r' % (rate,))
        out[family] = rate
    return out


def value_at(p0, p1, e):
    """The value of a line p0 + p1 * e, the way the client rounds it."""
    return level_value(p0, p1, e)


def counted_level(levels, cap):
    """The level a state counts at: the levels added up, held under its cap when it has one."""
    total = sum(levels)
    return total if cap is None else min(total, cap)


def pattern_fits(pattern, colours):
    """True when the sockets, in order, hold the pattern (the client's fpM.a).

    Some start i has a socket i + j for every j, none wrapping past the last one, whose
    colour is WHITE or equals the pattern's, a pattern colour of 0 matching any.
    """
    pattern = tuple(pattern or ())
    colours = tuple(colours or ())
    for start in range(len(colours) - len(pattern) + 1):
        if all(wanted == 0 or colours[start + at] in (wanted, WHITE)
               for at, wanted in enumerate(pattern)):
            return True
    return False


def colour_needs(pattern):
    """Counter {colour: sockets} the pattern asks for, a joker (0) asking for none."""
    return collections.Counter(colour for colour in (pattern or ()) if colour)


def slots_open(level):
    """How many passive slots a character of this level has."""
    block = load()
    return sum(1 for need in block.PASSIVE_SLOT_LEVELS if need <= level) if block else 0


def active_slots_open(level):
    """How many active slots a character of this level has, 0 where the block does not say."""
    return sum(1 for need in getattr(load(), 'ACTIVE_SLOT_LEVELS', ()) if need <= level)


def cast_limits():
    """{spell id: casts in one turn on one target, None where the game sets no limit}, or None
    where the block does not hold them."""
    limits = {}
    for ident, (turn, target, cooldown) in getattr(load(), 'SPELL_CASTS', {}).items():
        limits[ident] = 1 if cooldown else min(
            (one for one in (turn, target) if one), default=None)
    return limits or None


def passive_of_class(entry, class_id, block=None):
    """True when a passive entry is one of the breed's own or one every class can take."""
    block = block or load()
    generic = getattr(block, 'GENERIC_BREED', None)
    return entry['breed'] == class_id or (generic is not None and entry['breed'] == generic)


def passives_of(class_id, level):
    """[spell id] of the passives a breed has unlocked at this level, in unlock order.

    The breed's own and those every class can take share the same slots."""
    block = load()
    if block is None:
        return []
    found = [(entry['unlock'], ident) for ident, entry in block.PASSIVES.items()
             if passive_of_class(entry, class_id, block) and entry['unlock'] <= level]
    return [ident for _unlock, ident in sorted(found)]


def special_kind(item):
    """KIND_RELIC or KIND_EPIC for a piece that takes that special sublimation, else None.

    The client lets a relic sublimation on a piece of the relic rarity and an epic one on a
    piece of the epic rarity, whatever its flags say.
    """
    block = load()
    rarity = getattr(item, 'rarity', None)
    if block is None or rarity is None:
        return None
    if rarity == block.RARITY_RELIC:
        return KIND_RELIC
    if rarity == block.RARITY_EPIC:
        return KIND_EPIC
    return None


def _one_condition(condition, totals, level, class_id, weapon_types, at=None):
    function, key, operator, value = condition
    if function == 'text':
        return _text_holds(key, totals)
    if function == ANY:
        return any(all(_one_condition(one, totals, level, class_id, weapon_types, at)
                       for one in together) for together in value)
    compare = _OPERATORS.get(operator)
    if compare is None:
        return False
    if function in ('GetCharac', 'GetCharacMax', 'GetCharacteristicMax', LATE):
        return compare(totals.get(key, 0), value)
    if function == SUM:
        return compare(sum(count * (level if name == LEVEL_TERM else totals.get(name, 0))
                           for name, count in key), value)
    if function == STATE_LEVEL:
        return at is not None and compare(at, value)
    if function == 'GetLevel':
        return compare(level, value)
    if function == 'IsBreed':
        return compare(class_id, value)
    if function == WEAPON:
        return any(one in weapon_types for one in _types(value)) == (operator != '!=')
    return False


def _text_holds(text, totals):
    """A condition kept as the client's text: stat compared with stat, joined by `and`.

    Anything else does not hold, so a line is never counted on a test that was not read.
    """
    for part in (part.strip() for part in text.split(' and ')):
        match = _STAT_COMPARE.fullmatch(part)
        if match is None:
            return False
        left, operator, other, number = match.groups()
        right = totals.get(other.lower(), 0) if other else int(number)
        if not _OPERATORS[operator](totals.get(left.lower(), 0), right):
            return False
    return True


def condition_holds(conditions, totals, level, class_id, weapon_types=(), turn_totals=None,
                    at=None):
    """[bool] for each of a state's or passive's conditions, read on `totals`.

    A late condition (LATE) reads `turn_totals`, the totals once the start of the fight has
    been applied, and does not hold while there are none. `at` is the level the state is
    counted at, for the lines it gives at some levels only."""
    return [(_one_condition(condition, turn_totals, level, class_id, weapon_types, at)
             if turn_totals is not None else False) if condition[0] == LATE
            else _one_condition(condition, totals, level, class_id, weapon_types, at)
            for condition in conditions]


def _types(value):
    return value if isinstance(value, tuple) else (value,)


def weapon_key(types):
    """The key a clause reads the count of worn weapons of these types by."""
    return _WEAPON_KEY + ' '.join(str(one) for one in sorted(types))


def weapon_types(key):
    """The item types of a weapon_key, None for any other key."""
    if not isinstance(key, str) or not key.startswith(_WEAPON_KEY):
        return None
    return tuple(int(one) for one in key[len(_WEAPON_KEY):].split())


def late_conditions(entry):
    """The indexes of the conditions of an entry that read the totals of the first turn."""
    return {at for at, condition in enumerate(entry['conditions']) if condition[0] == LATE}


# What a condition is to the model: a test on the character alone, a comparison of stat
# totals, or something the model does not read
STATIC, CLAUSES, UNSUPPORTED = 'static', 'clauses', 'unsupported'
_STAT_FUNCTIONS = ('GetCharac', 'GetCharacMax', 'GetCharacteristicMax', LATE, SUM)
_CHARACTER_FUNCTIONS = ('GetLevel', 'IsBreed')


def text_clauses(text):
    """[(left key, operator, other key or None, number or None)] of a text condition, or None."""
    found = []
    for part in (part.strip() for part in text.split(' and ')):
        match = _STAT_COMPARE.fullmatch(part)
        if match is None:
            return None
        left, operator, other, number = match.groups()
        found.append((left.lower(), operator, other.lower() if other else None,
                      None if other else int(number)))
    return found


def condition_kind(condition):
    """STATIC, CLAUSES or UNSUPPORTED for a condition of a state or a passive."""
    function, key, operator, _value = condition
    if function == 'text':
        return CLAUSES if text_clauses(key) is not None else UNSUPPORTED
    if function in _CHARACTER_FUNCTIONS:
        return STATIC if operator in _OPERATORS else UNSUPPORTED
    if function == WEAPON:
        return CLAUSES
    if function in _STAT_FUNCTIONS and operator in _OPERATORS and operator != '!=':
        return CLAUSES
    return UNSUPPORTED


def condition_clauses(condition, level=0):
    """[({stat key: coefficient}, operator, bound)] that hold together exactly when a
    CLAUSES condition holds for a character of `level`; the operator is '>=' or '<=' and the
    sum is of whole totals."""
    function, key, operator, value = condition
    if function == WEAPON:
        worn = {weapon_key(_types(value)): 1}
        return [(worn, '<=', 0) if operator == '!=' else (worn, '>=', 1)]
    if function == 'text':
        pairs = [({left: 1, other: -1} if other else {left: 1}, op,
                  0 if other else number)
                 for left, op, other, number in text_clauses(key)]
    elif function == SUM:
        counts = dict(key)
        own = counts.pop(LEVEL_TERM, 0) * level
        pairs = [(counts, operator, value - own)]
    else:
        pairs = [({key: 1}, operator, value)]
    out = []
    for coefficients, op, bound in pairs:
        if op == '>':
            out.append((coefficients, '>=', bound + 1))
        elif op == '<':
            out.append((coefficients, '<=', bound - 1))
        elif op == '==':
            out.extend([(coefficients, '>=', bound), (coefficients, '<=', bound)])
        else:
            out.append((coefficients, op, bound))
    return out


def opposite_clause(clause):
    """The clause that holds exactly when `clause` does not, on whole totals."""
    coefficients, operator, bound = clause
    return ((coefficients, '<=', bound - 1) if operator == '>='
            else (coefficients, '>=', bound + 1))


def read_at_level(entry, guards, at):
    """Whether a line of a state counts at the level `at`, its other conditions apart."""
    return all(_OPERATORS[operator](at, value) for function, _key, operator, value
               in (entry['conditions'][one] for one in guards) if function == STATE_LEVEL)


def _guarded(guards, holds):
    return all(holds[at] for at in guards)


def share_at(p0, p1, e):
    """The share of a source a conversion moves, undoing the float32 storage of its params."""
    return round(float(effect_value((p0, p1), 0, e)), 6)


def level_share(p0, p1, at, level):
    """The amount of a share of the character level: floor(level x (p0 + p1 x at) / 100)."""
    return math.floor(round(level * share_at(p0, p1, at) / 100, 6))


def item_shares(item, level):
    """[(stat key, value)] of the lines of an item that are a share of its wearer's level."""
    return [(key, level_share(percent, 0, 0, level))
            for key, percent in getattr(load(), 'ITEM_SHARES', {}).get(item, ())]


def _lines_of(entry, at, holds, totals, level, late_pass=None):
    """Counter {key: value} of the lines, the shares and the conversions of an entry read at
    `at`.

    A conversion moves floor(source total x share) from start_totals; one that takes
    from its own key never takes more than that total holds, and one with a cap never moves
    more than floor(cap x level). A share of the level is floored too. Each child is floored
    alone. late_pass False leaves out what a late condition guards, True keeps only that.
    """
    out = collections.Counter()
    if at <= 0:
        return out
    late = late_conditions(entry)

    def wanted(guards):
        return _guarded(guards, holds) and (late_pass is None
                                            or bool(late.intersection(guards)) == late_pass)

    for _family, key, p0, p1, guards in entry['lines']:
        if wanted(guards):
            out[key] += value_at(p0, p1, at)
    for _family, key, p0, p1, guards in entry.get('shares', ()):
        if wanted(guards):
            out[key] += level_share(p0, p1, at, level)
    for source, target, p0, p1, sign, guards, *cap in entry['conversions']:
        if not wanted(guards):
            continue
        have = max(totals.get(source, 0), 0)
        moved = math.floor(have * share_at(p0, p1, at))
        if cap:
            moved = min(moved, math.floor(cap[0] * at))
        if source == target and sign < 0:
            moved = min(moved, have)
        out[target] += sign * moved
    return out


def _report(entry, summed, counted, holds, lines):
    guards = [one for _f, _k, _a, _b, one in list(entry['lines']) + list(entry.get('shares', ()))
              if one]
    guards += [one[5] for one in entry['conversions'] if one[5]]
    return StateReport(
        summed, entry.get('cap'), counted, entry['family'],
        not guards or any(_guarded(one, holds) for one in guards),
        {key: value for key, value in lines.items() if value})


def zeroes_masteries(entry):
    """Whether a state sets the elemental masteries to 0, a cost no line of it carries."""
    return any(ident in ZEROED_MASTERY_ACTIONS for _family, ident, _why in entry['uncounted'])


def is_offered(item, block):
    """Whether the search proposes a sublimation: the client has a record of its scroll, and its
    state does not set the masteries to 0."""
    return item not in getattr(block, 'UNRECORDED_SCROLLS', ()) and not zeroes_masteries(
        block.STATES[block.SUBLIMATIONS[item][0]])


def is_plain(entry):
    """Whether every line of a worn piece's state is a fixed one, the only ones the search reads."""
    return not (entry['conditions'] or entry['conversions'] or any(
        guards for *_rest, guards in entry['lines'] + entry.get('shares', [])))


def sources_of(choices, block=None):
    """({state: [levels]}, [passive id]) of the chosen sublimations, gear and passives."""
    block = block or load()
    levels = collections.defaultdict(list)
    spells = []
    for kind, ident in choices:
        if kind == SUBLIMATION and ident in block.SUBLIMATIONS:
            state, level, _kind, _pattern = block.SUBLIMATIONS[ident]
            levels[state].append(level)
        elif kind == GEAR:
            for state, level in block.GEAR_STATES.get(ident, ()):
                levels[state].append(level)
        elif kind == PASSIVE and ident in block.PASSIVES:
            spells.append(ident)
    return levels, spells


def placed_lines(entry, at):
    """Counter {key: value} of the lines a source gives as soon as it is on."""
    out = collections.Counter()
    for number in entry.get('placed', ()) if at > 0 else ():
        _family, key, p0, p1, _guards = entry['lines'][number]
        out[key] += value_at(p0, p1, at)
    return out


def _counted_sources(choices, level, block):
    """[(report key, entry, levels added up, level counted)] of the chosen sources."""
    levels, spells = sources_of(choices, block)
    return [(state, block.STATES[state], sum(levels[state]),
             counted_level(levels[state], block.STATES[state]['cap']))
            for state in sorted(levels)] + [
                ((PASSIVE, spell), block.PASSIVES[spell], 1, level) for spell in sorted(spells)]


def start_totals(choices, sheet_totals, level):
    """The totals the start of the fight finds: the sheet's and the lines with no trigger, on
    as soon as their state is."""
    out = collections.Counter(sheet_totals)
    block = load()
    for _key, entry, _summed, at in _counted_sources(choices, level, block) if block else ():
        out.update(placed_lines(entry, at))
    return out


def fight_lines(choices, sheet_totals, level, class_id, opt_in=None, weapon_types=()):
    """({key: value}, {state: StateReport}) the chosen sources give at the start of a fight.

    choices: (kind, id) pairs, kind SUBLIMATION (an item id), GEAR (a worn piece's id) or
    PASSIVE (a spell id). The conditions and the conversions read start_totals of
    `sheet_totals`, the sheet totals of the set; level is the character's. A state is keyed by
    its id and a passive by (PASSIVE, spell id), its lines read at the character's level. The block gives no value
    for the lines of the families E to H, so an opt-in rate (read_opt_in) changes nothing yet.
    """
    block = load()
    read_opt_in(opt_in)
    total = collections.Counter()
    reports = {}
    if block is None:
        return {}, reports
    sources = _counted_sources(choices, level, block)
    found = start_totals(choices, sheet_totals, level)
    started = {}
    for key, entry, _summed, at in sources:
        holds = condition_holds(entry['conditions'], found, level, class_id,
                                weapon_types, at=at)
        started[key] = _lines_of(entry, at, holds, found, level, False)
        total.update(started[key])
    turn_totals = collections.Counter(sheet_totals)
    turn_totals.update(total)
    for key, entry, summed, at in sources:
        counted = at if isinstance(key, int) else 1
        holds = condition_holds(entry['conditions'], found, level, class_id,
                                weapon_types, turn_totals, at)
        lines = collections.Counter(started[key])
        if late_conditions(entry):
            after = _lines_of(entry, at, holds, found, level, True)
            lines.update(after)
            total.update(after)
        reports[key] = _report(entry, summed, counted, holds, lines)
    return {key: value for key, value in total.items() if value}, reports


def most_added(key, level=None):
    """The most a set can add to `key` through the fixed lines of its states and passives.

    The sum over the states of the most each adds (a state at the level its cap allows, or
    at the highest level it is given) and, with a `level`, of the best passives its open
    slots hold. Conversions are left out, as their size depends on the sheet totals.
    """
    block = load()
    if block is None:
        return 0
    top = {}
    for state, at, _kind, _pattern in block.SUBLIMATIONS.values():
        top[state] = max(top.get(state, 0), at)
    for pairs in block.GEAR_STATES.values():
        for state, at in pairs:
            top[state] = max(top.get(state, 0), at)
    total = 0
    for state, at in top.items():
        entry = block.STATES[state]
        counted = entry['cap'] or at
        total += max(0, sum(value_at(p0, p1, counted)
                            for _family, line, p0, p1, guards in entry['lines']
                            if line == key and read_at_level(entry, guards, counted)))
    if level is not None:
        passives = sorted((sum(value_at(p0, p1, level)
                               for _family, line, p0, p1, _guards in entry['lines']
                               if line == key) for entry in block.PASSIVES.values()),
                          reverse=True)
        total += sum(value for value in passives[:slots_open(level)] if value > 0)
    return total
