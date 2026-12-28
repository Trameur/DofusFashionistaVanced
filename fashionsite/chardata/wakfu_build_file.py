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

"""A Wakfu build as a fashionista-build JSON file, written and read back.

The file holds what the player chose and the set worn. The figures are worked out again when it
is read, and what a solver proved stays with the build it was proved on."""

import collections
import dataclasses
import types

from django.utils.translation import gettext_lazy

from chardata import (wakfu_build_options, wakfu_deck, wakfu_enchant, wakfu_search,
                      wakfu_solution, wakfu_spells_data)
from chardata.build_name import display_name
from chardata.fashionista_build import (FORMAT, FORMAT_VERSION, NAME_LENGTH, READABLE_VERSIONS,
                                        SITE_HOST, FormatError, _whole, parse_json)
from chardata.wakfu_encyclopedia_data import GAME_VERSION as GAME
from fashionistapulp import (wakfu_companions, wakfu_legality, wakfu_presets, wakfu_solve,
                             wakfu_sublimations, wakfu_value)
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_model import SOLVE
from fashionistapulp.wakfu_slots import RARITIES, SOLVED_SLOTS
from fashionistapulp.wakfu_stats import SPREAD_FAMILIES

BAD_FIELD = 'bad_field'
WARNINGS = {
    'choices': gettext_lazy('Some pieces locked or forbidden in this file are no longer in the '
                            'game: they are left out.'),
    'set': gettext_lazy('The set of this file breaks a rule of the game data we hold now: it is '
                        'left out. Your choices are kept, so you can search a new set.'),
    'enchantment': gettext_lazy('Some of the runes, sublimations or aptitudes changed by hand '
                                'no longer fit: they are left out.'),
    'deck': gettext_lazy('The spell deck of this file does not fit this class and level: some '
                         'spells are left out.'),
}


class BadField(FormatError):
    """A field with a shape this site never writes; detail names it."""

    def __init__(self, field):
        super().__init__(BAD_FIELD)
        self.detail = field


def _spread(structure, solution):
    """{position: [[element key, ...], ...]} of the lines spread over elements, in item order."""
    found = {}
    for position, _item, _key, _value, names in solution.spread:
        found.setdefault(position, []).append(list(names))
    return found


def _set_of(char, solution):
    key = wakfu_search.key_now(char)
    current = key is not None and key == solution.key
    return {
        'current': current,
        'search_key': solution.key if current else None,
        'level': solution.level,
        'class_id': solution.class_id,
        'preset': solution.preset,
        'elements': list(solution.elements),
        'battleground': bool(solution.battleground),
        'movement': solution.movement,
        'worn': dict(solution.item_per_slot),
        'levels': dict(solution.levels),
        'runes': {position: [[row[1], row[0], row[2]] for row in sockets]
                  for position, sockets in solution.runes.items()},
        'sublimations': {position: row[0] for position, row in solution.sublimations.items()},
        'specials': {position: row[0] for position, row in solution.specials.items()},
        'aptitudes': dict(solution.aptitudes),
        'passives': list(solution.passives),
        'spread': _spread(get_structure(GAME), solution),
    }


def export_build(char):
    """The payload of a build, None without the choices a build starts from."""
    choices = wakfu_build_options.read(char)
    if choices is None:
        return None
    payload = {
        'format': FORMAT, 'version': FORMAT_VERSION, 'game': GAME,
        'class': char.char_class, 'level': char.level,
        'name': display_name(char)[:NAME_LENGTH], 'char_name': char.char_name,
        'choices': wakfu_build_options.as_stored(choices),
    }
    solution = wakfu_solution.read(char)
    if solution is not None:
        payload['set'] = _set_of(char, solution)
        snap = wakfu_enchant.stored_result(char)
        if snap is not None and wakfu_enchant.is_edited(char, snap):
            held = wakfu_enchant.choices_of(char, snap)
            payload['enchantment'] = dict(held._asdict(), runes={
                position: [list(one) for one in sockets]
                for position, sockets in held.runes.items()})
    deck = wakfu_deck.read(char)
    if deck.actives or deck.passives:
        payload['deck'] = {'actives': list(deck.actives), 'passives': list(deck.passives)}
    payload['source'] = SITE_HOST
    return payload


def _of(kind):
    def read(value):
        if not isinstance(value, kind):
            raise ValueError
        return value
    return read


_text, _flag = _of(str), _of(bool)


def _number(value):
    found = _whole(value)
    if found is None:
        raise ValueError
    return found


def _maybe(read):
    return lambda value: None if value is None else read(value)


def _list(read):
    return lambda value: tuple(read(one) for one in _of(list)(value))


def _key(value):
    # A JSON key is a text
    if not (value.isascii() and value.isdigit()):
        raise ValueError
    return int(value)


def _map(read, key=_text):
    return lambda value: {key(name): read(one) for name, one in _of(dict)(value).items()}


def _one_of(*allowed):
    def read(value):
        if _text(value) not in allowed:
            raise ValueError
        return value
    return read


def _either(first, second):
    def read(value):
        try:
            return first(value)
        except ValueError:
            return second(value)
    return read


def _share(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError
    return value


def _lock(value):
    ident, position = _of(list)(value)
    return _number(ident), _maybe(_one_of(*SOLVED_SLOTS))(position)


def _rarity(value):
    if _number(value) not in RARITIES:
        raise ValueError
    return _number(value)


def _positive(value):
    if _number(value) < 0:
        raise ValueError
    return _number(value)


_SLOT = _one_of(*SOLVED_SLOTS)
_OFF_OR_ON = _one_of(wakfu_build_options.ON, wakfu_build_options.OFF)
CHOICE_READERS = {
    'class_id': _number, 'preset': _text, 'elements': _list(_text),
    'content': _one_of(*wakfu_value.CONTENTS), 'movement': _maybe(_share),
    'battleground': _flag, 'rarities_out': _list(_rarity), 'min_item_level': _positive,
    'budget': _one_of(*wakfu_build_options.BUDGETS), 'minimums': _map(_number),
    'proposed': _list(_one_of(*wakfu_build_options.MINIMUM_STATS)),
    'locked': _list(_lock), 'forbidden': _list(_number),
    'aptitudes': _either(_one_of(SOLVE, wakfu_build_options.APTITUDES_OFF),
                         _map(_positive, _key)),
    'pet_level': _maybe(_positive), 'mount_level': _maybe(_positive),
    'item_levels': _map(_positive, _key), 'runes': _OFF_OR_ON, 'rune_tier': _maybe(_positive),
    'sublimations': _OFF_OR_ON, 'passives': _one_of(*wakfu_sublimations.PASSIVE_MODES),
    'state': _map(_either(_number, _map(_number, _key))),
}
SET_READERS = {
    'current': _flag, 'level': _number, 'class_id': _number,
    'preset': _one_of(*wakfu_presets.PRESETS), 'elements': _list(_one_of(*wakfu_value.ELEMENTS)),
    'battleground': _flag, 'movement': _maybe(_share), 'worn': _map(_number, _SLOT),
    'levels': _map(_positive, _key), 'runes': _of(dict), 'sublimations': _of(dict), 'specials': _of(dict),
    'aptitudes': _of(dict), 'passives': _list(_number),
    'spread': _map(_list(_list(_text)), _SLOT),
}
DECK_READERS = {'actives': _list(_number), 'passives': _list(_number)}


def _fields(given, readers, name):
    """{field: value read} of the fields given; BadField for one of a shape we never write."""
    if not isinstance(given, dict):
        raise BadField(name)
    found = {}
    for field, read in readers.items():
        if field in given:
            try:
                found[field] = read(given[field])
            except (ValueError, TypeError, OverflowError):
                raise BadField('%s.%s' % (name, field)) from None
    return found


@dataclasses.dataclass
class Reading:
    """A file read: what a build is made from, and what was left out of it."""
    name: str
    char_name: str
    level: int
    choices: wakfu_build_options.WakfuChoices
    # Codes of wakfu_build_options that forbid a search with these choices
    problems: list
    solution: wakfu_solution.WakfuSolution = None
    current: bool = False
    enchantment: dict = None
    deck: wakfu_deck.Deck = None
    warnings: list = dataclasses.field(default_factory=list)


def _choices(structure, given):
    """(WakfuChoices, whether ids the game lost were left out)."""
    found = _fields(given, CHOICE_READERS, 'choices')
    known = {item.id for item in structure.get_items_list() if not item.removed}
    kept = dict(found)
    if 'locked' in found:
        kept['locked'] = tuple(one for one in found['locked'] if one[0] in known)
    if 'forbidden' in found:
        kept['forbidden'] = tuple(one for one in found['forbidden'] if one in known)
    if 'item_levels' in found:
        kept['item_levels'] = {ident: level for ident, level in found['item_levels'].items()
                               if ident in known}
    return wakfu_build_options.WakfuChoices(**kept), kept != found


def _landing(structure, worn, spread):
    """{position: {index in element_spread: element keys}}; ValueError for a line too many."""
    found = {}
    for position, lines in spread.items():
        item = structure.get_item_by_id(worn.get(position))
        indexes = [index for index, (stat, _value, _count) in
                   enumerate(getattr(item, 'element_spread', None) or ())
                   if getattr(structure.get_stat_by_id(stat), 'key', None) in SPREAD_FAMILIES]
        if len(lines) != len(indexes):
            raise ValueError('not the spread lines of the piece in %s' % position)
        found[position] = dict(zip(indexes, map(list, lines)))
    return found


def _turn(structure, level, choices, totals):
    role = wakfu_presets.role(choices.class_id, choices.preset, choices.elements, level,
                              choices.content)
    if choices.movement is not None:
        role = role._replace(movement=choices.movement)
    model, _names, spells, mechanics = wakfu_solve.preset_turns(
        structure, level, choices.class_id, role)
    return model, wakfu_solve.preset_class_turn(spells, model, totals, mechanics)


Finished = collections.namedtuple(
    'Finished', 'choices worn build landing enchanted aptitudes_on sublimation_mode '
                'passive_mode broken')


_SET_CHOICES = ('class_id', 'preset', 'elements', 'battleground', 'movement')


def finished(structure, choices, given):
    """The whole of a set section as its page counts it, broken the rules of the game it breaks.

    ValueError for a section that makes no build at all."""
    level = given['level']
    choices = dataclasses.replace(choices, **{name: given[name] for name in _SET_CHOICES})
    problems = wakfu_build_options.problems(structure, level, dataclasses.replace(
        choices, minimums={}, aptitudes=SOLVE, item_levels={}, locked=()))
    if problems:
        raise problems[0]
    worn_ids = given['worn']
    if not worn_ids or any(structure.get_item_by_id(ident) is None
                           for ident in worn_ids.values()):
        raise ValueError('a worn piece is not in the catalogue')
    levels = wakfu_companions.read_levels(structure, items=given['levels'])
    passives = given['passives']
    if not set(passives) <= set(wakfu_sublimations.passives_of(choices.class_id, level)):
        raise ValueError('a passive the class has not unlocked')
    snap = {
        'version': wakfu_enchant.RESULT_VERSION, 'level': level, 'class_id': choices.class_id,
        'battleground': choices.battleground, 'worn': worn_ids, 'levels': dict(levels.items),
        'passives': list(passives), 'opt_in': {}, 'fight': True,
        'landing': _landing(structure, worn_ids, given['spread'])}
    enchanted = wakfu_enchant.parse(structure, snap, {
        name: given[name] for name in ('runes', 'sublimations', 'specials', 'aptitudes')})
    enchanted, broken = wakfu_enchant.judge(structure, snap, enchanted)
    if broken:
        raise ValueError(str(broken[0]))
    aptitudes_on = choices.aptitudes != wakfu_build_options.APTITUDES_OFF or enchanted.aptitudes
    sublimation_mode = (wakfu_sublimations.OPTIMISTIC if enchanted.sublimations
                        or enchanted.specials else choices.sublimations)
    passive_mode = SOLVE if passives else choices.passives
    build = wakfu_enchant._build(structure, snap, enchanted)
    worn = wakfu_enchant._worn_set(structure, snap, enchanted)
    landing = wakfu_enchant._landing(snap, worn)
    worn.spread_landing = build.where_the_spread_lands(worn, landing)
    worn.states = build._fight_lines(worn, landing=landing)[1]
    state = wakfu_build_options.player_state(structure, choices)
    broken = wakfu_legality.violations(
        structure, level, worn, class_id=choices.class_id, state=state,
        aptitudes=enchanted.aptitudes, battleground=choices.battleground, levels=worn.levels)
    return Finished(choices, worn, build, landing, enchanted, aptitudes_on, sublimation_mode,
                    passive_mode, broken)


def solution_of(structure, choices, given):
    """The WakfuSolution of a set section; ValueError when the set is not a legal one."""
    whole = finished(structure, choices, given)
    if whole.broken:
        raise ValueError(whole.broken[0][1])
    choices, worn, build, landing, enchanted, aptitudes_on = whole[:6]
    level, passives, passive_mode = given['level'], given['passives'], whole.passive_mode
    totals = build.totals(worn, landing)
    lines = [(position, item, key, value, landing[position, index])
             for position, item in sorted(worn.items())
             for index, (stat, value, _count) in enumerate(item.element_spread or ())
             for key in [structure.get_stat_by_id(stat).key] if key in SPREAD_FAMILIES]
    turn_model, turn = _turn(structure, level, choices, totals)
    result = types.SimpleNamespace(
        worn=worn, turn_model=turn_model, model=types.SimpleNamespace(crashed=False, damage_top=None, damage_floor=None),
        turn=turn, value=None, seconds=None, rounds=0,
        status=None, settled=False, settled_by=None, levels=worn.levels, runes=worn.runes,
        sublimations=worn.sublimations or {}, specials=worn.specials or {}, states=worn.states,
        aptitudes=worn.aptitudes, passives=passives,
        unspent=wakfu_solve.unspent_points(
            structure, level, enchanted.aptitudes if aptitudes_on else None),
        passive_slots=wakfu_sublimations.slots_open(level) if passive_mode == SOLVE else 0,
        set_tiers=worn.set_tiers, totals=totals, sheet_totals=build.sheet_totals(worn, landing),
        build=types.SimpleNamespace(spread_lines=lambda _worn: lines),
        sublimation_mode=whole.sublimation_mode, passive_mode=passive_mode,
        aptitude_mode=SOLVE if aptitudes_on else None,
        warnings=wakfu_legality.warnings(
            structure, level, worn, choices.class_id, enchanted.aptitudes, choices.battleground,
            worn.levels, spread=worn.spread_landing),
        state_unlocks=(), legacy_left_out=0)
    return wakfu_solution.from_result(structure, level, choices, None, result,
                                      origin=wakfu_solution.IMPORTED)


def _deck(given, choices, level):
    """(Deck, whether it holds every spell of the file)."""
    asked = wakfu_deck.Deck(**_fields(given, DECK_READERS, 'deck'))
    unlocks = wakfu_spells_data.active_unlocks(wakfu_spells_data.index('en'), choices.class_id)
    kept = wakfu_deck.playable(asked, choices.class_id, level, unlocks)
    return kept, kept == asked


def read(text):
    """The Reading of a file; FormatError when it is not a Wakfu build this site can read."""
    payload = parse_json(text)
    if payload.get('format') != FORMAT:
        raise FormatError('wrong_format')
    if _whole(payload.get('version')) not in READABLE_VERSIONS:
        raise FormatError('unsupported_version')
    if payload.get('game') != GAME:
        raise FormatError('unknown_game')
    structure = get_structure(GAME)
    top = _fields(payload, {'level': _number, 'name': _text, 'char_name': _text}, 'build')
    if 'level' not in top:
        raise BadField('build.level')
    level = top['level']
    choices, lost = _choices(structure, payload.get('choices'))
    reading = Reading(
        name=top.get('name', '').strip()[:NAME_LENGTH],
        char_name=top.get('char_name', '').strip()[:NAME_LENGTH], level=level, choices=choices,
        problems=[one.code for one in wakfu_build_options.problems(structure, level, choices)],
        warnings=['choices'] if lost else [])
    if reading.problems:
        return reading
    if payload.get('set') is not None:
        given = _fields(payload['set'], SET_READERS, 'set')
        given.setdefault('movement', choices.movement)
        for field in SET_READERS:
            if field not in given:
                raise BadField('set.' + field)
        try:
            reading.solution = solution_of(structure, choices, given)
            reading.current = (given['current'] and not lost and level == given['level']
                               and all(getattr(choices, name) == given[name] for name in _SET_CHOICES))
            if reading.current and 'search_key' in payload['set']:
                arguments = wakfu_build_options.solve_arguments(structure, level, choices)
                reading.current = payload['set']['search_key'] == wakfu_build_options.solve_key(arguments)
        except (ValueError, KeyError):
            reading.warnings.append('set')
    if reading.solution is not None and payload.get('enchantment') is not None:
        snap = wakfu_enchant.from_solution(structure, reading.solution)
        try:
            asked = wakfu_enchant.parse(structure, snap, payload['enchantment'])
        except ValueError:
            raise BadField('enchantment') from None
        reading.enchantment, broken = wakfu_enchant.judge(structure, snap, asked)
        if broken:
            reading.warnings.append('enchantment')
    if payload.get('deck') is not None:
        solution = reading.solution
        deck_level = (solution.level if solution is not None and solution.class_id == choices.class_id
                      else level)
        reading.deck, whole = _deck(payload['deck'], choices, deck_level)
        if not whole:
            reading.warnings.append('deck')
    return reading


def write(char, reading):
    """Puts the set, the changes made by hand and the deck of a file on a build that holds its
    choices."""
    if reading.solution is not None:
        reading.solution.key = wakfu_search.Search(char).key if reading.current else None
        if not wakfu_search.keep(char, reading.solution):
            raise wakfu_enchant.StaleResult
        char.refresh_from_db()
        if reading.enchantment is not None:
            snap = wakfu_enchant.stored_result(char)
            if snap is None:
                raise wakfu_enchant.StaleResult
            wakfu_enchant.save(char, snap, reading.enchantment)
    if reading.deck is not None:
        wakfu_deck.store(char, reading.deck)
