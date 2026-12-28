# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What a player asked of a Wakfu build, kept on its Char and handed to the solver.

The choices live in Char.options under the key 'wakfu'; the level stays in Char.level and
the class name in Char.char_class.

    read(char)                       WakfuChoices, or None when the char holds none
    store(char, choices, field=value, ...)
                                     saves them on the char, with other columns of its row
    revise(char, change)             saves change(choices), read from the row as it is now
    change(char, field=value, ...)   revise(char, replace(..., field=value)), the new
                                     WakfuChoices
    check(structure, level, choices) raises WakfuChoiceError(code, detail) on a choice the
                                     solver would refuse; the codes are CODES
    problems(structure, level, choices)
                                     the list of all of them
    solve_arguments(structure, level, choices)
                                     the keyword arguments of wakfu_solve.solve_build, level
                                     included; add seconds and rounds yourself
    solve_key(arguments)             a stable text of those arguments, the game and the data
                                     version, to key a stored result
    lock(choices, item_id, position=None), unlock(choices, item_id)
    forbid(choices, item_id), allow(choices, item_id)
                                     new WakfuChoices; an item is never locked and forbidden

So a result page does:

    choices = wakfu_build_options.read(char)
    arguments = wakfu_build_options.solve_arguments(structure, char.level, choices)
    result = wakfu_solve.solve_build(structure, seconds=60, **arguments)

solve_build still raises ValueError for what only it can see (a class with no damage turn in
those elements, two locks that need one slot): show it as a refusal, not as a crash.
"""

import dataclasses
import hashlib
import json
import pickle

from django.db import transaction

from chardata.char_blobs import read_char_blob
from chardata.data_versions import current_data_version
from fashionistapulp import (wakfu_companions, wakfu_criteria, wakfu_defense, wakfu_legality,
                             wakfu_presets, wakfu_runes, wakfu_sublimations, wakfu_value)
from fashionistapulp.wakfu_model import SOLVE, WakfuBuild
from fashionistapulp.wakfu_slots import (COMPANION_SLOTS, EXCLUSIVE_PROPERTIES, LEGACY_RARITY,
                                         RARITIES)

KEY = 'wakfu'

ON, OFF = 'optimistic', 'none'
APTITUDES_OFF = 'none'

ACCESSIBLE, REALISTIC, MAXIMUM = 'accessible', 'realistic', 'maximum'
BUDGETS = (ACCESSIBLE, REALISTIC, MAXIMUM)
# The dearest rune a budget pays for: the last tier before the price of the next one is
# multiplied by more than this
BUDGET_RUNE_STEP = {ACCESSIBLE: 2, REALISTIC: 3}
BUDGET_RARITIES_OUT = {ACCESSIBLE: ('relic', 'epic')}

# Resistances are left out: a line spread over several elements lands after the solve
MINIMUM_STATS = ('ap', 'mp', 'wp', 'range', 'ferocity', 'block', 'hp')
MINIMUM_CEILING = 99999
# {level: what the setup page writes from that level on}. Medians of 156 published builds of
# levels 50 to 245, read on 22/12/2026 per bracket of 15 levels, the lower quartile where a
# bracket has fewer than 8, and never above what a higher bracket shows
STARTING_MINIMUMS = {
    50: {'ap': 10, 'mp': 4},
    80: {'ap': 10, 'mp': 5},
    140: {'ap': 12, 'mp': 5},
    200: {'ap': 13, 'mp': 5},
    245: {'ap': 13, 'mp': 6},
}

PROPOSED_STATS = tuple(sorted(set().union(*STARTING_MINIMUMS.values())))

CLASS, LEVEL, ROLE, REACH, ELEMENTS, ROLE_UNREADABLE = (
    'class', 'level', 'role', 'reach', 'elements', 'role_unreadable')
APTITUDES, COMPANION, RUNES, STATE, MINIMUMS, RARITY, LOCKED, LOCK_CLASH, LOWEST_LEVEL = (
    'aptitudes', 'companion', 'runes', 'state', 'minimums', 'rarities', 'locked', 'lock_clash',
    'lowest_level')
CODES = (CLASS, LEVEL, ROLE, REACH, ELEMENTS, ROLE_UNREADABLE, APTITUDES, COMPANION, RUNES,
         STATE, MINIMUMS, RARITY, LOCKED, LOCK_CLASH, LOWEST_LEVEL)


class WakfuChoiceError(ValueError):
    def __init__(self, code, detail=''):
        super().__init__(code, detail)
        self.code = code
        self.detail = detail

    def __str__(self):
        return '%s: %s' % (self.code, self.detail)


@dataclasses.dataclass(frozen=True)
class WakfuChoices:
    """class_id: Ankama's id. preset: a key of wakfu_presets.PRESETS, which holds the range of
    a damage role. elements: () only for the mule. movement: None or the share of MP spent
    moving. rarities_out: rarity numbers no piece may have. budget: one of BUDGETS, on top of
    rarities_out and rune_tier. minimums: {stat key: lowest total the player reads}. proposed:
    the keys of minimums the setup page wrote and the player left as they were. locked:
    ((item id, position or None), ...). aptitudes: 'solve', 'none' or {ability id: points}.
    pet_level, mount_level, rune_tier: None for the highest. state: {option of
    wakfu_criteria.STATE_OPTIONS: value}, citizenship being {nation id: points}, only the ones
    that differ from the start of the game."""
    class_id: int = None
    preset: str = None
    elements: tuple = ()
    content: str = 'pvm'
    movement: float = None
    battleground: bool = False
    rarities_out: tuple = (LEGACY_RARITY,)
    min_item_level: int = 0
    budget: str = MAXIMUM
    minimums: dict = dataclasses.field(default_factory=dict)
    proposed: tuple = ()
    locked: tuple = ()
    forbidden: tuple = ()
    aptitudes: object = SOLVE
    pet_level: int = None
    mount_level: int = None
    item_levels: dict = dataclasses.field(default_factory=dict)
    runes: str = ON
    rune_tier: int = None
    sublimations: str = ON
    passives: str = wakfu_sublimations.SOLVE
    state: dict = dataclasses.field(default_factory=dict)

    @property
    def role(self):
        """'damage' or a key of wakfu_presets.ROLE_PRESETS, None before a choice."""
        return 'damage' if self.preset in wakfu_presets.DAMAGE_PRESETS else self.preset

    @property
    def reach(self):
        """The range a damage role was given, None for the roles that take the class's."""
        return wakfu_presets.PRESETS[self.preset]['reach'] if self.preset else None

    @property
    def target(self):
        return wakfu_presets.PRESETS[self.preset]['target'] if self.preset else None


_FIELDS = tuple(field.name for field in dataclasses.fields(WakfuChoices))


def read(char):
    return _choices_in(read_char_blob(char.options, {}, 'options', char))


def _choices_in(options):
    held = options.get(KEY)
    if not held or not isinstance(held, dict):
        return None
    start = WakfuChoices()
    return WakfuChoices(**{name: value for name, value in held.items() if name in _FIELDS
                           and _same_container(value, getattr(start, name))})


def _same_container(value, start):
    return not isinstance(start, (dict, tuple)) or isinstance(value, type(start))


def as_stored(choices):
    """The plain dict store writes."""
    return {name: getattr(choices, name) for name in _FIELDS}


def write_options(char, change, check=None, columns=None, **fields):
    """Saves change(options) and those columns alone, on the row as it is now: char may have been
    read before a search stored a set or another page saved its own options. check(row) raises
    to save nothing. columns(row) supplies values that depend on the locked row."""
    with transaction.atomic():
        row = (char if char.pk is None
               else type(char).objects.select_for_update().get(pk=char.pk))
        if check is not None:
            check(row)
        if columns is not None:
            fields.update(columns(row))
        options = read_char_blob(row.options, {}, 'options', row)
        change(options)
        fields['options'] = pickle.dumps(options)
        for name, value in fields.items():
            setattr(row, name, value)
        row.save(update_fields=None if row is char else [*fields, 'modified_time'])
    for name in (*fields, 'modified_time'):
        setattr(char, name, getattr(row, name))
    char._note_stored([*fields, 'modified_time'])


def store(char, choices, **fields):
    write_options(char, lambda options: options.update({KEY: as_stored(choices)}), **fields)


def revise(char, change, columns=None):
    write_options(char, lambda options: options.update(
        {KEY: as_stored(change(_choices_in(options) or WakfuChoices()))}), columns=columns)


def change(char, **fields):
    revise(char, lambda choices: dataclasses.replace(choices, **fields))
    return read(char)


def lock(choices, item_id, position=None):
    kept = tuple(one for one in choices.locked
                 if one[0] != item_id and (position is None or one[1] != position))
    return dataclasses.replace(
        choices, locked=kept + ((item_id, position),),
        forbidden=tuple(one for one in choices.forbidden if one != item_id))


def unlock(choices, item_id):
    return dataclasses.replace(
        choices, locked=tuple(one for one in choices.locked if one[0] != item_id))


def forbid(choices, item_id):
    choices = unlock(choices, item_id)
    return dataclasses.replace(
        choices, forbidden=tuple(sorted(set(choices.forbidden) | {item_id})))


def allow(choices, item_id):
    return dataclasses.replace(
        choices, forbidden=tuple(one for one in choices.forbidden if one != item_id))


def preset_of(role, reach=None, target='single'):
    """The preset a role, a range and a target name; WakfuChoiceError without a role, or
    without a range for a damage role."""
    if role in wakfu_presets.ROLE_PRESETS:
        return role
    if role != 'damage':
        raise WakfuChoiceError(ROLE)
    preset = 'damage_%s_%s' % (reach, target)
    if preset not in wakfu_presets.DAMAGE_PRESETS:
        raise WakfuChoiceError(REACH)
    return preset


def refused_roles(class_id, level):
    """The roles the solver refuses to this class at this level, whatever the elements."""
    top = wakfu_presets.bracket_of(level)[1]
    found = []
    for role in wakfu_presets.DEFINING:
        try:
            wakfu_presets.shares(class_id, role, wakfu_value.ELEMENTS, 'pvm', top)
        except ValueError:
            found.append(role)
    return found


def starting_minimums(level, preset=None):
    """{stat key: value} the setup page writes for a new build of that level; none for a
    mule, no published build is one."""
    known = [low for low in STARTING_MINIMUMS if low <= (level or 0)]
    return dict(STARTING_MINIMUMS[max(known)]) if known and preset != 'mule' else {}


def with_proposed(level, choices):
    """The choices of a new build, told which minimums are still the page's own."""
    return dataclasses.replace(choices, proposed=tuple(
        key for key, value in sorted(starting_minimums(level, choices.preset).items())
        if choices.minimums.get(key) == value))


def followed_minimums(level, choices):
    """The keys whose minimum follows the level: what the setup page wrote and the player left,
    a field left empty where the page writes nothing included."""
    page = starting_minimums(level, choices.preset)
    return tuple(key for key in PROPOSED_STATS if key in choices.proposed
                 or key not in choices.minimums and key not in page)


def at_level(level, choices, old_level, old, shown_level=None):
    """choices with the followed minimums of the stored old ones moved to a new level.
    shown_level: the level whose values the form showed, None for the stored ones."""
    if level == old_level:
        return choices
    page = starting_minimums(level, choices.preset)
    shown = (old.minimums if shown_level in (None, old_level)
             else starting_minimums(shown_level, choices.preset))
    moved = [key for key in followed_minimums(old_level, old)
             if choices.minimums.get(key) == shown.get(key)]
    minimums = {key: value for key, value in choices.minimums.items() if key not in moved}
    minimums.update((key, page[key]) for key in moved if key in page)
    return dataclasses.replace(choices, minimums=minimums, proposed=tuple(
        sorted(key for key in moved if key in page)))


def top_level(structure):
    """The highest level a character can be, the one of the highest pieces."""
    return max(item.level for item in structure.get_available_items_list())


def top_rune_tier(structure):
    return max((len(rune.costs) for rune in structure.shards.values()), default=0)


def budget_rune_tier(structure, budget):
    """The rune tier a budget stops at, None when it has none."""
    step = BUDGET_RUNE_STEP.get(budget)
    costs = next((rune.costs for rune in structure.shards.values()), ())
    if step is None or not costs:
        return None
    for tier in range(1, len(costs)):
        if costs[tier] > step * costs[tier - 1]:
            return tier
    return None


def rune_tier(structure, choices):
    """The tier cap the solve runs with: the player's or the budget's, the lower one."""
    caps = [cap for cap in (choices.rune_tier, budget_rune_tier(structure, choices.budget))
            if cap is not None]
    return min(caps, default=None)


def rarities_out(choices):
    """Rarity numbers left out by the player and by the budget."""
    named = BUDGET_RARITIES_OUT.get(choices.budget, ())
    return set(choices.rarities_out) | {number for number, name in RARITIES.items()
                                        if name in named}


def forbidden_items(structure, choices):
    """Item ids the solver may not pick. A lock outranks a rarity or a level, never the
    player's own forbid; the legacy items are left to allow_legacy."""
    out = rarities_out(choices) - {LEGACY_RARITY}
    # A relic by property may carry another rarity
    flags = {RARITIES[number] for number in out} & set(EXCLUSIVE_PROPERTIES.values())
    companions = {type_id for type_id, position in structure.get_type_positions()
                  if position in COMPANION_SLOTS}
    found = {item.id for item in structure.get_items_list()
             if item.rarity in out or flags.intersection(item.flags or ())
             or (item.level < choices.min_item_level and item.type not in companions)}
    found -= {ident for ident, _position in choices.locked}
    return tuple(sorted(found | set(choices.forbidden)))


def model_minimums(structure, level, choices):
    """The minimums as the model counts them: it adds no life for the level."""
    found = dict(choices.minimums)
    if 'hp' in found:
        base = wakfu_criteria.base_values(structure, choices.class_id).get('hp', (0, 0))[0]
        found['hp'] -= wakfu_defense.raw_life(level, {}) - base
    return found


def player_state(structure, choices):
    """The wakfu_criteria.PlayerState of the choices, the game's start values elsewhere."""
    return wakfu_criteria.player_state(structure, **choices.state)


def solve_arguments(structure, level, choices):
    return {
        'level': level,
        'class_id': choices.class_id,
        'preset': choices.preset,
        'reach': None,
        'elements': () if choices.preset == 'mule' else tuple(choices.elements),
        'content': choices.content,
        'movement': choices.movement,
        'battleground': choices.battleground,
        'allow_legacy': LEGACY_RARITY not in rarities_out(choices),
        'forbidden': forbidden_items(structure, choices),
        'locked': tuple(tuple(one) for one in choices.locked),
        'minimums': model_minimums(structure, level, choices) or None,
        'aptitudes': None if choices.aptitudes == APTITUDES_OFF else choices.aptitudes,
        'pet_level': choices.pet_level,
        'mount_level': choices.mount_level,
        'item_levels': dict(choices.item_levels),
        'runes': choices.runes,
        'rune_tier': rune_tier(structure, choices),
        'sublimations': choices.sublimations,
        'passives': choices.passives,
        'state': player_state(structure, choices),
    }


def solve_key(arguments):
    """The state is a dataclass and the aptitudes may be a dict of whole number keys."""
    plain = {name: dataclasses.asdict(value) if dataclasses.is_dataclass(value) else value
             for name, value in arguments.items()}
    text = json.dumps([KEY, current_data_version(KEY), plain], sort_keys=True)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def problems(structure, level, choices):
    """Every WakfuChoiceError of the choices, in the order the form asks for them."""
    found = []
    if choices.class_id not in structure.get_breed_names():
        found.append(WakfuChoiceError(CLASS, choices.class_id))
    if not wakfu_companions.is_level(level) or not 1 <= level <= top_level(structure):
        found.append(WakfuChoiceError(LEVEL, level))
    if choices.preset not in wakfu_presets.PRESETS:
        found.append(WakfuChoiceError(ROLE, choices.preset))
    if (set(choices.elements) - set(wakfu_value.ELEMENTS)
            or not choices.elements and choices.preset != 'mule'):
        found.append(WakfuChoiceError(ELEMENTS, choices.elements))
    if not found:
        found.extend(_solver_refusals(structure, level, choices))
    if set(choices.minimums) - set(MINIMUM_STATS) or any(
            not wakfu_companions.is_level(value) or not 0 <= value <= MINIMUM_CEILING
            for value in choices.minimums.values()):
        found.append(WakfuChoiceError(MINIMUMS, sorted(choices.minimums)))
    if set(RARITIES) <= rarities_out(choices):
        found.append(WakfuChoiceError(RARITY))
    worn = (structure.get_item_by_id(ident) for ident, _position in choices.locked)
    too_high = [item.name for item in worn
                if item is not None and wakfu_companions.is_level(level) and item.level > level]
    if too_high:
        found.append(WakfuChoiceError(LOCKED, ', '.join(too_high)))
    return found


def lock_clash(structure, level, choices):
    """The ids of the fewest locked pieces the solver refuses to put on this character, ()
    when it takes them all. Pieces the game removed are left out."""
    def refused(locks):
        try:
            WakfuBuild(structure, level, {}, locked=locks, class_id=choices.class_id, state=state)
        except ValueError:
            return True
        return False

    try:
        state = player_state(structure, choices)
    except ValueError:
        return ()
    items = {ident: structure.get_item_by_id(ident) for ident, _position in choices.locked}
    clash = [one for one in choices.locked if items[one[0]] and not items[one[0]].removed]
    if not refused(clash):
        return ()
    for one in tuple(clash):
        others = [other for other in clash if other != one]
        if refused(others):
            clash = others
    return tuple(ident for ident, _position in clash)


def _solver_refusals(structure, level, choices):
    readers = [
        (ROLE_UNREADABLE, lambda: wakfu_presets.role(
            choices.class_id, choices.preset, choices.elements, level, choices.content)),
        (COMPANION, lambda: wakfu_companions.read_levels(
            structure, choices.pet_level, choices.mount_level, choices.item_levels)),
        (RUNES, lambda: wakfu_runes.read_options(
            structure, choices.runes, choices.rune_tier)),
        (STATE, lambda: player_state(structure, choices))]
    for code, read_one in readers:
        try:
            read_one()
        except ValueError as error:
            yield WakfuChoiceError(code, str(error))
    if isinstance(choices.aptitudes, dict):
        broken = wakfu_legality.aptitude_violations(structure, level, choices.aptitudes)
        if broken:
            yield WakfuChoiceError(APTITUDES, '; '.join(text for _rule, text in broken))
    elif choices.aptitudes not in (SOLVE, APTITUDES_OFF):
        yield WakfuChoiceError(APTITUDES, choices.aptitudes)


def check(structure, level, choices):
    for problem in problems(structure, level, choices):
        raise problem
