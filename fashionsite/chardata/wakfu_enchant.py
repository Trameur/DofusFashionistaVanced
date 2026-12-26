# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The runes, sublimations and aptitudes a player sets by hand on a solved Wakfu build.

Every rule and every total comes from the modules the solver uses.
"""

import collections
import copy
import hashlib
import itertools
import json
import pickle
import re

from chardata import wakfu_build_options, wakfu_solution
from chardata.char_blobs import read_char_blob
from fashionistapulp import (wakfu_companions, wakfu_defense, wakfu_legality, wakfu_model,
                             wakfu_runes, wakfu_solve, wakfu_sublimations)
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_stats import SPREAD_FAMILIES

RESULT_VERSION = 1
RESULT_FIELDS = frozenset((
    'version', 'level', 'class_id', 'battleground', 'worn', 'levels', 'runes', 'sublimations',
    'specials', 'aptitudes', 'passives', 'opt_in', 'fight', 'landing'))
OPTIONS_KEY = 'wakfu_enchant'
APTITUDES = 'aptitudes'

# runes {position: ((colour, rune id, tier), ...)} with None for what a socket lacks,
# sublimations and specials {position: sublimation item id}, aptitudes {id: points}
Choices = collections.namedtuple('Choices', 'runes sublimations specials aptitudes')
# rule: a name of wakfu_legality; position, index and ident say which choice breaks it
Problem = collections.namedtuple('Problem', 'rule position index ident', defaults=(None,) * 3)
Reading = collections.namedtuple('Reading', 'totals states problems')


class StaleResult(Exception):
    """The build holds another set than the one the choices were made for."""


_AT_POSITION = re.compile(r' in ([A-Z_0-9]+) fails ')


def snapshot(result, level, class_id=None, battleground=False):
    """The plain dict of a WakfuResult this module reads back."""
    worn = result.worn
    landing = collections.defaultdict(dict)
    landed = {}
    for position, _item, _key, _value, names in result.build.spread_lines(worn):
        landed.setdefault(position, []).append(list(names))
    for position, lists in landed.items():
        for index, names in zip(_spread_indexes(result.build.structure, worn[position]), lists):
            landing[position][index] = names
    return {
        'version': RESULT_VERSION,
        'level': level,
        'class_id': class_id,
        'battleground': bool(battleground),
        'worn': {position: item.id for position, item in worn.items()},
        'levels': dict(result.levels),
        'runes': {position: [[one.colour, one.rune, one.tier] for one in sockets]
                  for position, sockets in result.runes.items()},
        'sublimations': {position: row[0] for position, row in result.sublimations.items()},
        'specials': {position: row[0] for position, row in result.specials.items()},
        'aptitudes': dict(result.aptitudes),
        'passives': list(result.passives),
        'opt_in': dict(result.opt_in or {}),
        'fight': result.sublimation_mode is not None or result.passive_mode is not None,
        'landing': dict(landing),
    }


def _spread_indexes(structure, item):
    return [index for index, (stat_id, _value, _elements) in enumerate(item.element_spread or ())
            if getattr(structure.get_stat_by_id(stat_id), 'key', None) in SPREAD_FAMILIES]


def from_solution(structure, solution):
    """The snapshot of a chardata.wakfu_solution.WakfuSolution, which holds the same facts."""
    landing = collections.defaultdict(dict)
    landed = collections.defaultdict(list)
    for position, _item, _key, _value, names in solution.spread:
        landed[position].append(list(names))
    for position, lists in landed.items():
        item = structure.get_item_by_id(solution.item_per_slot[position])
        if item is not None:
            landing[position].update(zip(_spread_indexes(structure, item), lists))
    return {
        'version': RESULT_VERSION,
        'level': solution.level,
        'class_id': solution.class_id,
        'battleground': bool(solution.battleground),
        'worn': dict(solution.item_per_slot),
        'levels': dict(solution.levels),
        'runes': {position: [[row[1], row[0], row[2]] for row in sockets]
                  for position, sockets in solution.runes.items()},
        'sublimations': {position: row[0] for position, row in solution.sublimations.items()},
        'specials': {position: row[0] for position, row in solution.specials.items()},
        'aptitudes': dict(solution.aptitudes),
        'passives': list(solution.passives),
        'opt_in': {},
        'fight': bool(solution.states) or not {'sublimations', 'passives'} <= set(
            solution.left_out.get('systems', ())),
        'landing': dict(landing),
    }


def store_result(char, result):
    """Put a snapshot in the column of the build's result, without saving the row."""
    char.minimal_solution = pickle.dumps(result)


def stored_result(char):
    """The snapshot of a build's result, or None. The one place that knows where it is kept."""
    found = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    if isinstance(found, dict):
        whole = found.get('version') == RESULT_VERSION and RESULT_FIELDS <= set(found)
        known = whole and found['class_id'] in get_structure('wakfu').get_breed_base_values()
        if not known or not found['worn']:
            return None
    elif getattr(found, 'spread', None) is not None and getattr(found, 'item_per_slot', None):
        try:
            found = from_solution(get_structure('wakfu'), found)
        except AttributeError:
            # Pickled before one of these fields existed
            return None
    else:
        return None
    if char.stuff_time is not None:
        found['stuff_time'] = char.stuff_time.isoformat()
    return found


def fingerprint(snap):
    """Names the pieces, the level and the class the choices were made for."""
    text = json.dumps([snap['level'], snap['class_id'], sorted(snap['worn'].items())])
    return hashlib.sha256(text.encode('ascii')).hexdigest()[:16]


def revision(snap, char=None):
    """The result the workshop displayed, including choices that can change on the same pieces."""
    if char is not None and (held := _held(char)):
        snap = dict(snap, manual=held)
    return hashlib.sha256(json.dumps(snap, sort_keys=True).encode('ascii')).hexdigest()


def solver_choices(snap):
    return Choices({position: tuple(tuple(one) for one in sockets)
                    for position, sockets in snap['runes'].items()},
                   dict(snap['sublimations']), dict(snap['specials']), dict(snap['aptitudes']))


def _held(char):
    options = read_char_blob(char.options, {}, 'options', char)
    held = options.get(OPTIONS_KEY) if isinstance(options, dict) else None
    return held if isinstance(held, dict) else {}


def _saved(char, snap):
    """The player's Choices for this result, None when none are kept or they do not read back."""
    held = _held(char)
    if held.get('result') != fingerprint(snap):
        return None
    try:
        return Choices({position: tuple((colour, rune, tier) for colour, rune, tier in sockets)
                        for position, sockets in held['runes'].items()},
                       dict(held['sublimations']), dict(held['specials']),
                       dict(held['aptitudes']))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def is_edited(char, snap):
    return _saved(char, snap) is not None


def choices_of(char, snap):
    """The player's choices, or the solver's when none are saved for this result."""
    return _saved(char, snap) or solver_choices(snap)


def _limits(asked):
    if asked is None:
        return {}
    return {
        'off': tuple(name for name in ('runes', 'sublimations', APTITUDES)
                     if getattr(asked, name) == wakfu_build_options.OFF),
        'cap': wakfu_build_options.rune_tier(get_structure('wakfu'), asked),
    }


def _plain(snap, choices):
    return {
        'result': fingerprint(snap),
        'runes': {position: [list(one) for one in sockets]
                  for position, sockets in choices.runes.items()},
        'sublimations': dict(choices.sublimations),
        'specials': dict(choices.specials),
        'aptitudes': dict(choices.aptitudes),
    }


def _still(char, snap):
    """Check the set and the hand edits again on the locked row."""
    expected = revision(snap, char)

    def check(row):
        now = stored_result(row)
        if now is None or revision(now, row) != expected:
            raise StaleResult
    return check


def save(char, snap, choices):
    held = dict(_plain(snap, choices), **_limits(wakfu_build_options.read(char)))
    wakfu_build_options.write_options(
        char, lambda options: options.update({OPTIONS_KEY: held}), _still(char, snap))


def reset(char, snap):
    wakfu_build_options.write_options(
        char, lambda options: options.pop(OPTIONS_KEY, None), _still(char, snap))


def _points_in(structure, aptitudes, category):
    return {ident: points for ident, points in aptitudes.items()
            if structure.aptitude_abilities.get(ident, (None,))[0] == category}


def _with_points(structure, choices, category, points):
    others = {ident: number for ident, number in choices.aptitudes.items()
              if ident not in _points_in(structure, choices.aptitudes, category)}
    return choices._replace(aptitudes={**others, **points})


def _sockets(mine, solved, found, cap):
    """Only sockets changed by hand replace those of the new search."""
    sockets = []
    for one, old, new in itertools.zip_longest(mine or (), solved or (), found or ()):
        if one == old:
            one = new
        elif one and one[2] and cap is not None and one[2] > cap:
            one = (one[0], one[1], cap) if cap else None
        sockets.append(one)
    while sockets and sockets[-1] is None:
        sockets.pop()
    return tuple(one or (None, None, None) for one in sockets)


def _with_enchantment(choices, position, enchantment, solved, solves, cap):
    """Leave the new search's choices where the player changed nothing."""
    parts = [dict(part) for part in choices[:3]]
    if solves[0]:
        enchantment[0] = _sockets(enchantment[0], solved[0], parts[0].get(position), cap)
    for part, value, asked in zip(parts, enchantment, solves):
        if not asked:
            continue
        part.pop(position, None)
        if value:
            part[position] = value
    return Choices(*parts, choices.aptitudes)


def _place_of(worn, position, ident):
    """The slot that holds a piece, its own first: a ring may have changed hands."""
    if worn.get(position) == ident:
        return position
    return next((place for place, held in worn.items() if held == ident), None)


def _carried(structure, before, held, after, solves, points_fit, cap):
    """(Choices, what was kept, whether something was lost): the player's changes to one set
    put on another, each kept only when it breaks no rule there and the build still asks for
    its kind. What was kept is slots, with APTITUDES for the points."""
    solved, choices = solver_choices(before), solver_choices(after)
    kept, lost = [], False

    def put(name, tried):
        nonlocal choices, lost
        if tried is None or read(structure, after, tried).problems:
            lost = True
        else:
            choices = tried
            kept.append(name)

    points_fit = points_fit and before['level'] == after['level']
    for category in sorted(structure.aptitude_categories):
        points = _points_in(structure, held.aptitudes, category)
        if points != _points_in(structure, solved.aptitudes, category):
            put(APTITUDES, _with_points(structure, choices, category, points)
                if points_fit else None)
    for position, ident in sorted(before['worn'].items()):
        mine, solvers = ([part.get(position) for part in one[:3]] for one in (held, solved))
        changed = [one != other for one, other in zip(mine, solvers)]
        keep = [edited and allowed for edited, allowed in zip(changed, solves)]
        if any(keep):
            place = _place_of(after['worn'], position, ident)
            put(place, _with_enchantment(choices, place, mine, solvers, keep, cap)
                if place else None)
        lost = lost or changed != keep
    return choices, tuple(dict.fromkeys(kept)), lost


def _asks_otherwise(before, saved, asked, cap):
    """What setup now overrides. For older edits only the search tells us what was off."""
    off = saved.get('off')
    if off is None:
        off = {name for name in ('runes', 'sublimations', APTITUDES) if not before[name]}
        if before['specials']:
            off.discard('sublimations')
    runes = asked.runes == wakfu_build_options.ON or 'runes' in off
    subs = asked.sublimations == wakfu_build_options.ON or 'sublimations' in off
    points = (asked.aptitudes == wakfu_build_options.SOLVE
              or asked.aptitudes == wakfu_build_options.APTITUDES_OFF and APTITUDES in off)
    if cap is not None and saved.get('cap') is not None and cap >= saved['cap']:
        cap = None
    return (runes, subs, subs), points, cap


def drop_the_story(char):
    """For a copy of someone's build, which the caller saves: the changes that make its set stay,
    those of an older set, what a search kept of them and the sets worn before go."""
    solution = wakfu_solution.read(char)
    if solution is not None and (solution.earlier or solution.pushed_out):
        solution.earlier = solution.pushed_out = None
        char.minimal_solution = pickle.dumps(solution)
    held, snap = _held(char), stored_result(char)
    if not held:
        return
    options = read_char_blob(char.options, {}, 'options', char)
    if snap is not None and held.get('result') != fingerprint(snap):
        del options[OPTIONS_KEY]
    else:
        options[OPTIONS_KEY] = {name: value for name, value in held.items()
                                if name not in ('kept', 'lost')}
    char.options = pickle.dumps(options)


def carry(char, solution):
    """Moves the player's changes to the set about to replace the build's, in char.options
    alone: the caller saves the row. A change that does not fit stays with the older set."""
    before = stored_result(char)
    held = _saved(char, before) if before else None
    if held is None:
        return
    structure = get_structure('wakfu')
    after = from_solution(structure, solution)
    asked = wakfu_build_options.read(char)
    same = fingerprint(after) == fingerprint(before)
    if asked is None:
        return
    options = read_char_blob(char.options, {}, 'options', char)
    saved = options[OPTIONS_KEY]
    limits = _limits(asked)
    solves, points, cap = _asks_otherwise(before, saved, asked, limits['cap'])
    if (same and all(solves) and cap is None
            and solver_choices(before) == solver_choices(after)
            and (points or held.aptitudes == after['aptitudes'])):
        if any(saved.get(key) != value for key, value in limits.items()):
            saved.update(limits)
            char.options = pickle.dumps(options)
        return
    choices, kept, lost = _carried(structure, before, held, after, solves, points, cap)
    if kept:
        options[OPTIONS_KEY] = dict(_plain(after, choices), kept=kept, lost=lost, **limits)
    elif same and lost:
        options[OPTIONS_KEY] = dict(options[OPTIONS_KEY], result=None)
    elif same:
        del options[OPTIONS_KEY]
    else:
        return
    char.options = pickle.dumps(options)


def swap(char, solution):
    """Puts the build's set among the earlier ones of the set a changed piece gives, and gives
    back the player's changes to that one, in char.options alone."""
    before = wakfu_solution.read(char)
    if before is None or before.item_per_slot == solution.item_per_slot:
        return
    held = _held(char)
    snap = stored_result(char)
    mine = held if snap is not None and held.get('result') == fingerprint(snap) else None
    known, changes = wakfu_solution.earlier_set(before, solution.item_per_slot)
    solution.earlier = wakfu_solution.with_earlier(before, mine)
    if known is None:
        return
    options = read_char_blob(char.options, {}, 'options', char)
    options.pop(OPTIONS_KEY, None)
    if changes:
        options[OPTIONS_KEY] = changes
    char.options = pickle.dumps(options)


def after_search(char, solution):
    """(what a search kept of the player's changes, whether some were left out), None when
    the changes are the ones made to this very set or there are none."""
    held = _held(char)
    snap = stored_result(char)
    if not held or snap is None:
        return None
    if held.get('result') == fingerprint(snap):
        return (tuple(held['kept']), bool(held.get('lost'))) if held.get('kept') else None
    # An exchange says by itself that it chooses everything again
    return None if solution.origin == wakfu_solution.EDITED else ((), True)


def worn_items(structure, snap):
    """{position: item} of the pieces the catalogue still has."""
    found = {position: structure.get_item_by_id(ident)
             for position, ident in snap['worn'].items()}
    return {position: item for position, item in found.items() if item is not None}


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _mapping(given):
    if not isinstance(given, dict):
        raise ValueError('a mapping is expected')
    return given


def parse(structure, snap, payload):
    """The Choices of a request body; ValueError when its shape is not one the editor sends."""
    worn = worn_items(structure, snap)
    payload = _mapping(payload)
    runes = {}
    for position, sockets in _mapping(payload.get('runes', {})).items():
        if position not in worn or not isinstance(sockets, list) \
                or len(sockets) > wakfu_runes.sockets_of(worn[position]):
            raise ValueError('no such sockets')
        for one in sockets:
            if not isinstance(one, list) or len(one) != 3 \
                    or any(value is not None and not _whole(value) for value in one):
                raise ValueError('a socket is [colour, rune, tier]')
            if one[0] is not None and one[0] not in wakfu_runes.SOCKET_COLOURS:
                raise ValueError('no such colour')
        runes[position] = tuple(tuple(one) if one[1] is not None else (one[0], None, None)
                                for one in sockets)
    chosen = []
    for name in ('sublimations', 'specials'):
        given = _mapping(payload.get(name, {}))
        if any(position not in worn or not _whole(ident) for position, ident in given.items()):
            raise ValueError('a sublimation is an id on a worn piece')
        chosen.append(dict(given))
    aptitudes = {}
    given = _mapping(payload.get('aptitudes', {}))
    if len(given) > len(structure.aptitude_abilities):
        raise ValueError('more aptitudes than the game has')
    for ident, points in given.items():
        if not str(ident).isdecimal() or not _whole(points):
            raise ValueError('aptitudes are {id: points}')
        if points:
            aptitudes[int(ident)] = points
    return Choices(runes, chosen[0], chosen[1], aptitudes)


def _kept(given, check):
    """({key: value} that breaks no rule, [(key, rule)]) adding one choice at a time."""
    kept = {}
    broken = []
    for key, value in sorted(given.items()):
        found = check({**kept, key: value})
        if found:
            broken.append((key, found[0][0]))
        else:
            kept[key] = value
    return kept, broken


def judge(structure, snap, choices):
    """(Choices that break no rule of their own, [Problem] of the ones left out)."""
    worn = worn_items(structure, snap)
    held = {position: [item] for position, item in worn.items()}
    problems = []
    runes = {}
    for position, sockets in sorted(choices.runes.items()):
        kept = []
        most = wakfu_runes.sockets_of(worn[position]) if position in worn else 0
        for index, one in enumerate(sockets[:most]):
            found = one[1] is not None and wakfu_legality.rune_violations(
                structure, held, {position: [one]})
            if found:
                problems.append(Problem(found[0][0], position, index, one[1]))
            kept.append((one[0], None, None) if found else one)
        runes[position] = tuple(kept)

    sublimations, broken = _kept(choices.sublimations, lambda some: (
        wakfu_legality.sublimation_violations(held, some, {}, choices.runes)))
    problems += [Problem(rule, position, None, choices.sublimations[position])
                 for position, rule in broken]
    specials, broken = _kept(choices.specials, lambda some: (
        wakfu_legality.sublimation_violations(held, {}, some, {})))
    problems += [Problem(rule, position, None, choices.specials[position])
                 for position, rule in broken]
    aptitudes, broken = _kept(choices.aptitudes, lambda some: (
        wakfu_legality.aptitude_violations(structure, snap['level'], some)))
    problems += [Problem(rule, None, None, ident) for ident, rule in broken]
    return Choices(runes, sublimations, specials, aptitudes), problems


def _worn_set(structure, snap, choices):
    worn = wakfu_model.WakfuSet(worn_items(structure, snap), aptitudes=choices.aptitudes,
                                battleground=snap['battleground'], levels=snap['levels'])
    for position, sockets in choices.runes.items():
        worn.runes[position] = tuple(
            _socket(structure, position, index, *one) for index, one in enumerate(sockets))
    block = wakfu_sublimations.load()
    if block is not None:
        rows = block.SUBLIMATIONS
        worn.sublimations = {
            position: (ident, rows[ident][0], rows[ident][1], rows[ident][3])
            for position, ident in choices.sublimations.items()}
        worn.specials = {position: (ident, rows[ident][0], rows[ident][2])
                         for position, ident in choices.specials.items()}
    worn.passives = list(snap['passives'])
    worn.opt_in = dict(snap['opt_in'])
    return worn


def _socket(structure, position, index, colour, ident, tier):
    if ident is None:
        return wakfu_runes.Socket(index, colour, None, None, 0, False, 0)
    rune = structure.shards[ident]
    doubled = position in rune.doubles
    return wakfu_runes.Socket(index, colour, ident, tier,
                              wakfu_runes.value(rune, tier, doubled), doubled,
                              wakfu_runes.shards_at(rune, tier))


def _landing(snap, worn):
    return {(position, index): names for position, lines in snap['landing'].items()
            if position in worn for index, names in lines.items()}


def _build(structure, snap, choices):
    fight = snap['fight'] or choices.sublimations or choices.specials
    mode = wakfu_sublimations.NONE if fight else None
    return wakfu_model.WakfuBuild(
        structure, snap['level'], {}, class_id=snap['class_id'],
        battleground=snap['battleground'],
        levels=wakfu_companions.Levels(items=snap['levels']),
        sublimations=mode, passives=mode, opt_in=snap['opt_in'])


def _set_problems(structure, snap, worn, build, landing):
    """{(rule, text)} of what the whole set breaks with these choices."""
    worn.spread_landing = build.where_the_spread_lands(worn, landing)
    return wakfu_legality.violations(
        structure, snap['level'], worn, class_id=snap['class_id'], aptitudes=worn.aptitudes,
        battleground=snap['battleground'], levels=snap['levels'])


def read(structure, snap, choices):
    """The Reading of a set of choices: what breaks a rule counts for nothing in the totals.

    A rule the solver's own set already breaks (a player state the site does not know) is
    not held against the player's choices.
    """
    kept, problems = judge(structure, snap, choices)
    build = _build(structure, snap, kept)
    worn = _worn_set(structure, snap, kept)
    landing = wakfu_model.StoredLanding(_landing(snap, worn))
    totals = build.totals(worn, landing)
    _lines, states = build._fight_lines(worn, landing=landing)
    found = _set_problems(structure, snap, worn, build, landing)
    if found:
        start = judge(structure, snap, solver_choices(snap))[0]
        before = _set_problems(structure, snap, _worn_set(structure, snap, start),
                               _build(structure, snap, start), landing)
        for rule, text in found:
            if (rule, text) not in before:
                at = _AT_POSITION.search(text)
                problems.append(Problem(rule, at.group(1) if at else None, None,
                                        None if at else text.split(' ', 1)[0].lower()))
    return Reading({key: value for key, value in totals.items() if value}, states,
                   list(dict.fromkeys(problems)))


def edited_solution(structure, char, solution):
    """The WakfuSolution of a build with the player's enchantment in place of the solver's,
    the solver's own when the player changed nothing."""
    snap = stored_result(char)
    if snap is None:
        return solution
    saved = _saved(char, snap)
    repeated = any(len(names) != len(set(names)) for *_, names in solution.spread)
    if saved is None and not repeated:
        return solution
    kept, _problems = judge(structure, snap, saved or solver_choices(snap))
    build = _build(structure, snap, kept)
    worn = _worn_set(structure, snap, kept)
    landing = wakfu_model.StoredLanding(_landing(snap, worn))
    worn.spread_landing = build.where_the_spread_lands(worn, landing)
    sheet, totals = build.sheet_totals(worn, landing), build.totals(worn, landing)
    _lines, states = build._fight_lines(worn, landing=landing)
    choices = wakfu_build_options.read(char)
    given = {
        'runes': any(one[1] is not None for row in kept.runes.values() for one in row),
        'sublimations': bool(kept.sublimations or kept.specials),
        'aptitudes': bool(kept.aptitudes)}
    edited = copy.copy(solution)
    edited.enchanted = saved is not None
    if repeated:
        edited.spread = tuple((*line, tuple(dict.fromkeys(names)))
                              for *line, names in solution.spread)
    edited.runes = wakfu_solution.plain_runes(worn.runes)
    edited.sublimations = {position: tuple(row[:3])
                           for position, row in worn.sublimations.items()}
    edited.specials = dict(worn.specials)
    edited.states = wakfu_solution.plain_states(states)
    edited.aptitudes = dict(kept.aptitudes)
    edited.unspent = wakfu_solve.unspent_points(structure, snap['level'], kept.aptitudes)
    edited.totals, edited.sheet_totals = dict(totals), dict(sheet)
    edited.life = wakfu_defense.life(snap['level'], totals)
    edited.sheet_life = wakfu_defense.life(snap['level'], sheet)
    edited.order_unsure = bool(wakfu_legality.warnings(
        structure, snap['level'], worn, snap['class_id'], kept.aptitudes, snap['battleground'],
        snap['levels'], sublimations=kept.sublimations, specials=kept.specials))
    edited.shortfalls = () if choices is None else wakfu_solution.missed_minimums(
        structure, snap['level'], choices, totals)
    edited.left_out = dict(
        solution.left_out,
        systems=[name for name in solution.left_out.get('systems', ()) if not given.get(name)],
        aptitudes=wakfu_solution.unpriced(kept.aptitudes, solution.left_out.get('priced', ())))
    return edited


def fitting_patterns(sockets):
    """The patterns of the normal sublimations that these sockets hold, in their order."""
    block = wakfu_sublimations.load()
    if block is None:
        return []
    colours = [one[0] for one in sockets]
    patterns = {row[3] for row in block.SUBLIMATIONS.values()
                if row[2] == wakfu_sublimations.KIND_NORMAL}
    return sorted(pattern for pattern in patterns
                  if wakfu_sublimations.pattern_fits(pattern, colours))
