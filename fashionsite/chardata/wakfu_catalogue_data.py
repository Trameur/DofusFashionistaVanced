# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu encyclopedia beyond items: runes, sublimations, states, pets, mounts and the
totals of a set, read from sqlite only."""

import collections
import contextlib
import re
import threading

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text
from fashionistapulp import wakfu_sublimations

PET_TYPE, MOUNT_TYPE = 582, 611
EPIC_RARITY, RELIC_RARITY = 7, 5
KINDS = ('normal', 'epic', 'relic')
KIND_RARITIES = {'epic': EPIC_RARITY, 'relic': RELIC_RARITY}
EVERY_LEVEL_UP_TO = 10
COMPANION_LEVEL_STEP = 10
_SCROLL_LEVEL = re.compile(r' I{1,3}$')

Step = collections.namedtuple('Step', 'first last lines')
RuneStep = collections.namedtuple('RuneStep', 'level item_level cost lines doubled_lines')
Rune = collections.namedtuple(
    'Rune', 'id name search colour gfx doubled_types on_weapon steps')
Scroll = collections.namedtuple('Scroll', 'item name level rarity rarity_name gfx recipe')
Sublimation = collections.namedtuple(
    'Sublimation', 'id name kind colours max_level gfx scrolls lines lines_level search')
State = collections.namedtuple('State', 'id name max_level picture lines lines_level search')
Catalogue = collections.namedtuple(
    'Catalogue', 'language runes runes_by_id sublimations sublimations_by_id states'
                 ' states_by_id')
Links = collections.namedtuple('Links', 'by_item by_state items_of states_of listed')
StateDetail = collections.namedtuple('StateDetail', 'state description steps items holders')
SublimationDetail = collections.namedtuple(
    'SublimationDetail', 'sublimation description steps scrolls')
SetTotal = collections.namedtuple('SetTotal', 'lines counted left_out')
Sockets = collections.namedtuple('Sockets', 'minimum maximum rune_level')

_lock = threading.Lock()
_catalogues = {}
_links = {}


def _held(cache, stamp, key, build):
    with _lock:
        for one in [one for one in cache if one[0] != stamp]:
            del cache[one]
        if (stamp, key) in cache:
            return cache[(stamp, key)]
    value = build()
    with _lock:
        cache[(stamp, key)] = value
    return value


def _in_language(conn, table, column, language):
    """{id: text} of a (id, language, text) table, English where the language has none."""
    texts = {}
    for one in (game_text.FALLBACK_LANGUAGE, language):
        texts.update(conn.execute('SELECT %s FROM %s WHERE language = ?' % (column, table),
                                  (one,)).fetchall())
    return texts


def _state_lines(source, state, level):
    return tuple(game_text.effect_lines(
        source, game_text.effects_of_container(source.conn, 'STATE', state), level))


def _levels_shown(effects, max_level):
    """Every level of a state that has few, else its ends and the levels its text turns at."""
    if max_level <= EVERY_LEVEL_UP_TO:
        return list(range(1, max_level + 1))
    levels = {1, max_level}
    for effect in effects:
        for one in (effect.min_level, effect.max_level):
            if one and 1 < one < max_level:
                levels.add(one)
    return sorted(levels)


def _state_steps(source, state, max_level):
    effects = game_text.effects_of_container(source.conn, 'STATE', state)
    return _steps(_levels_shown(effects, max_level),
                  lambda level: tuple(game_text.effect_lines(source, effects, level)))


def _steps(levels, lines_at):
    """The lines at each level, consecutive levels that read the same gathered."""
    steps = []
    for level in levels:
        lines = lines_at(level)
        if steps and steps[-1].lines == lines and steps[-1].last == level - 1:
            steps[-1] = Step(steps[-1].first, level, lines)
        else:
            steps.append(Step(level, level, lines))
    return tuple(steps)


def _doubled(effect, level):
    value = game_text.arguments(effect.params, level)[0].whole
    return effect._replace(params=[value * 2, 0] + list(effect.params[2:]))


def _runes(conn, source, language):
    names = _in_language(conn, 'shard_names', 'shard, name', language)
    gfx = {ident: int(picture) for ident, picture in conn.execute(
        "SELECT id, picture FROM client_pictures WHERE family = 'item'"
        ' AND id IN (SELECT id FROM shards)')}
    types_at = collections.defaultdict(set)
    for item_type, position in conn.execute('SELECT item_type, position FROM item_type_position'):
        types_at[position].add(item_type)
    positions = collections.defaultdict(set)
    for rune, position in conn.execute('SELECT shard, position FROM shard_double_positions'):
        positions[rune].add(position)
    levels = collections.defaultdict(list)
    for rune, level, cost, item_level in conn.execute(
            'SELECT shard, level, cost, item_level FROM shard_levels ORDER BY shard, level'):
        levels[rune].append((level, cost, item_level))
    runes = []
    for ident, colour in conn.execute('SELECT id, colour FROM shards ORDER BY stat IS NULL, colour, id'):
        effects = game_text.effects_of_container(conn, 'ITEM_EQUIP', ident)
        steps = []
        for level, cost, item_level in levels[ident]:
            held = [one for one in effects if game_text.holds_at(one, level)]
            steps.append(RuneStep(
                level, item_level, cost,
                tuple(game_text.effect_lines(source, held, level)),
                tuple(game_text.effect_lines(
                    source, [_doubled(one, level) for one in held], level))))
        doubled = {tuple(sorted(types_at[one])) for one in positions[ident]}
        name = names.get(ident, '')
        runes.append(Rune(
            ident, name, _search_text(name, steps[-1].lines if steps else ()), colour,
            gfx.get(ident),
            tuple(sorted(source.type_name(one[0]) for one in doubled if len(one) == 1)),
            any(len(one) > 1 for one in doubled), tuple(steps)))
    return tuple(runes)


def _family_name(kind, name):
    """The name its scrolls share; a numeral is part of the name of an epic or a relic."""
    return _SCROLL_LEVEL.sub('', name) if kind == 'normal' else name


def _search_text(name, lines):
    return data._normalized(' '.join([name] + [line.text for line in lines]))


def _sublimations(conn, source, language):
    names = _in_language(conn, 'sublimation_names', 'item, name', language)
    scrolls = collections.defaultdict(list)
    for row in conn.execute('SELECT state, item, state_level, kind, colours, rarity, gfx'
                            ' FROM sublimations ORDER BY state, state_level, item'):
        scrolls[row[0]].append(row[1:])
    found = []
    for state, rows in scrolls.items():
        top_item, top_level, kind, colours, _rarity, gfx = rows[-1]
        levels = source.state_levels(state)
        max_level = levels[0] if levels else top_level
        shown = min(top_level, max_level)
        lines = _state_lines(source, state, shown)
        name = _family_name(kind, names.get(top_item, ''))
        found.append(Sublimation(
            state, name, kind, tuple(int(one) for one in colours.split(',') if one),
            max_level, gfx,
            tuple(Scroll(item, names.get(item, ''), level, rarity,
                         source.rarity_name(rarity) or '', picture, None)
                  for item, level, _kind, _colours, rarity, picture in rows),
            lines, shown, _search_text(name, lines)))
    found.sort(key=lambda one: (data._normalized(one.name), one.id))
    return tuple(found)


def _states(conn, source, wanted):
    pictures = dict(conn.execute(
        "SELECT id, picture FROM client_pictures WHERE family = 'state'"))
    found = []
    for state in wanted:
        name = source.state_name(state)
        levels = source.state_levels(state)
        max_level = levels[0] if levels else 1
        lines = _state_lines(source, state, max_level)
        found.append(State(state, name, max_level, pictures.get(state), lines, max_level,
                           _search_text(name, lines)))
    found.sort(key=lambda one: (data._normalized(one.name), one.id))
    return tuple(found)


def _build_links(conn):
    """Which states the lines of an item, a sublimation or a state name."""
    source = game_text.TextSource(conn, game_text.FALLBACK_LANGUAGE)

    def named_by(effects, level):
        source.named_states.clear()
        game_text.effect_lines(source, effects, level)
        return tuple(sorted(source.named_states))

    by_item = {}
    levels = data.display_levels(conn)
    containers = conn.execute(
        'SELECT DISTINCT e.container_type, e.container FROM effects e'
        ' JOIN items i ON i.id = e.container'
        " WHERE e.container_type IN ('ITEM_EQUIP', 'ITEM_USE') AND i.removed = 0"
        ' AND (e.action = ? OR e.id IN (SELECT group_id FROM effect_groups)'
        "  OR e.id IN (SELECT effect FROM effect_texts WHERE text LIKE '%[st%'))",
        (game_text.STATE_ACTION,)).fetchall()
    for kind, item in containers:
        states = named_by(game_text.effects_of_container(conn, kind, item), levels[item])
        if states:
            by_item[item] = tuple(sorted(set(by_item.get(item, ())) | set(states)))
    sublimations = {row[0] for row in conn.execute('SELECT DISTINCT state FROM sublimations')}
    by_state = {}
    waiting = sorted(sublimations | {one for states in by_item.values() for one in states})
    while waiting:
        state = waiting.pop()
        if state in by_state:
            continue
        held = source.state_levels(state)
        by_state[state] = tuple(one for one in named_by(
            game_text.effects_of_container(conn, 'STATE', state), held[0] if held else 1)
            if one != state)
        waiting.extend(by_state[state])
    listed = {state for state in set(by_state) - sublimations if source.state_name(state)
              and (source.state_description(state) or _state_lines(
                  source, state, (source.state_levels(state) or (1,))[0]))}
    items_of, states_of = collections.defaultdict(list), collections.defaultdict(list)
    for item, states in sorted(by_item.items()):
        for state in states:
            items_of[state].append(item)
    for holder, states in sorted(by_state.items()):
        for state in states:
            states_of[state].append(holder)
    return Links(by_item, by_state, dict(items_of), dict(states_of),
                 frozenset(listed))


def links():
    """The states each item, sublimation and state names, the same in every language."""
    def build():
        with contextlib.closing(data.connect()) as conn:
            return _build_links(conn)
    return _held(_links, data._stamp(), 'links', build)


def catalogue(language):
    """Runes, sublimations and states of one language, rebuilt when the database changes."""
    def build():
        listed = links().listed
        with contextlib.closing(data.connect()) as conn:
            source = game_text.TextSource(conn, language)
            runes = _runes(conn, source, language)
            sublimations = _sublimations(conn, source, language)
            states = _states(conn, source, sorted(listed))
        return Catalogue(language, runes, {one.id: one for one in runes},
                         sublimations, {one.id: one for one in sublimations},
                         states, {one.id: one for one in states})
    return _held(_catalogues, data._stamp(), language, build)


def filter_sublimations(found, q='', kind=None, colours=()):
    """The sublimations whose name or effect holds a text, of a kind, whose pattern has the
    wanted colour at each place; a place of None takes any colour."""
    needle = data._normalized(q)
    wanted = [(place, colour) for place, colour in enumerate(colours) if colour]
    return [one for one in found
            if data.has_words(one.search, needle)
            and (kind is None or one.kind == kind)
            and all(place < len(one.colours) and one.colours[place] == colour
                    for place, colour in wanted)]


def filter_named(found, q=''):
    needle = data._normalized(q)
    return [one for one in found if data.has_words(one.search, needle)]


def filter_sets(found, q='', min_level=None, max_level=None):
    needle = data._normalized(q)
    return [one for one in found
            if data.has_words(data._normalized(one.name), needle)
            and (min_level is None or one.max_level >= min_level)
            and (max_level is None or one.min_level <= max_level)]


def _scroll_recipe(conn, source, item, names, by_id):
    rows = conn.execute('SELECT ingredient_ankama_id, quantity FROM sublimation_recipes'
                        ' WHERE item = ? ORDER BY position', (item,)).fetchall()
    if not rows:
        return None
    job = conn.execute('SELECT job_ankama_id, level FROM sublimation_craft_jobs'
                       ' WHERE item = ?', (item,)).fetchone()
    return data.Recipe(
        source.job_name(job[0]) if job else None, job[1] if job else None,
        tuple(data.Ingredient(one, None, quantity, names.get(one, ''),
                              one if one in by_id else None) for one, quantity in rows))


def sublimation_detail(state, language):
    one = catalogue(language).sublimations_by_id.get(state)
    if one is None:
        return None
    by_id = data.index(language).by_id
    with contextlib.closing(data.connect()) as conn:
        source = game_text.TextSource(conn, language)
        described = _in_language(conn, 'sublimation_descriptions', 'item, description',
                                 language)
        names = _in_language(conn, 'sublimation_ingredient_names',
                             'ingredient_ankama_id, name', language)
        return SublimationDetail(
            one, game_text.tidy(described.get(one.scrolls[-1].item) or ''),
            _state_steps(source, state, one.max_level),
            tuple(scroll._replace(recipe=_scroll_recipe(conn, source, scroll.item, names,
                                                        by_id))
                  for scroll in one.scrolls))


def state_detail(state, language):
    one = catalogue(language).states_by_id.get(state)
    if one is None:
        return None
    by_id = data.index(language).by_id
    held = links()
    with contextlib.closing(data.connect()) as conn:
        source = game_text.TextSource(conn, language)
        return StateDetail(
            one, source.state_description(state) or '',
            _state_steps(source, state, one.max_level),
            tuple(by_id[item] for item in held.items_of.get(state, ()) if item in by_id),
            tuple(holder for holder in held.states_of.get(state, ())))


def worn_states(item_id, language):
    """The states a worn piece gives, as the catalogue of a language holds them."""
    block = wakfu_sublimations.load()
    held = catalogue(language).states_by_id
    return [held[state] for state, _level in (block.GEAR_STATES if block else {}).get(item_id, ())
            if state in held]


def companion_steps(item_id, language):
    """What a pet or a mount gives every ten levels up to its cap; () for another item."""
    with contextlib.closing(data.connect()) as conn:
        row = conn.execute('SELECT cap FROM item_level_caps WHERE item = ?',
                           (item_id,)).fetchone()
        if not row or not row[0]:
            return ()
        source = game_text.TextSource(conn, language)
        effects = game_text.effects_of_container(conn, 'ITEM_EQUIP', item_id)
        levels = sorted(set(range(COMPANION_LEVEL_STEP, row[0], COMPANION_LEVEL_STEP))
                        | {row[0]})
        steps = _steps(levels, lambda level: tuple(
            game_text.item_lines(source, item_id, level, effects)))
    if len({one.lines for one in steps}) < 2:
        return ()
    return steps


def level_caps():
    """{item: highest level} of the pets and mounts."""
    with contextlib.closing(data.connect()) as conn:
        return dict(conn.execute('SELECT item, cap FROM item_level_caps').fetchall())


def official_sets():
    """The sets the official encyclopedia has a page for."""
    with contextlib.closing(data.connect()) as conn:
        return frozenset(row[0] for row in conn.execute('SELECT id FROM sets'))


def sockets(item):
    """The sockets a piece can hold and the highest rune level it takes, None for none."""
    with contextlib.closing(data.connect()) as conn:
        row = conn.execute('SELECT minimum, maximum FROM item_shard_slots WHERE item = ?',
                           (item.id,)).fetchone()
        if not row or not row[1]:
            return None
        levels = conn.execute(
            'SELECT MAX(level) FROM shard_levels WHERE item_level <= ?',
            (item.level,)).fetchone()
    return Sockets(row[0], row[1], levels[0])


def _worn_together(conn, pieces):
    """The pieces one character can wear at once, the highest level then rarity first."""
    positions = collections.defaultdict(list)
    for item_type, position in conn.execute(
            'SELECT item_type, position FROM item_type_position ORDER BY item_type, position'):
        positions[item_type].append(position)
    both_hands = {row[0] for row in conn.execute(
        "SELECT item FROM item_flags WHERE flag = 'two_handed'")}
    taken, worn, single = set(), [], set()
    for one in sorted(pieces, key=lambda one: (-one.level, -(one.rarity or 0), one.id)):
        free = [place for place in positions[one.type] if place not in taken]
        needed = {'FIRST_WEAPON', 'SECOND_WEAPON'} if one.id in both_hands else set(free[:1])
        alone = one.rarity if one.rarity in (EPIC_RARITY, RELIC_RARITY) else None
        same_ring = len(positions[one.type]) > 1 and any(
            other.name == one.name for other in worn)
        if not free or needed & taken or alone in single or same_ring:
            continue
        taken |= needed
        if alone:
            single.add(alone)
        worn.append(one)
    kept = {one.id for one in worn}
    return [one for one in pieces if one.id in kept]


def set_total(pieces, language):
    """The effects of the pieces worn together, those of one kind added up."""
    with contextlib.closing(data.connect()) as conn:
        source = game_text.TextSource(conn, language)
        worn = _worn_together(conn, pieces)
        levels = {one.id: data.display_level(conn, one.id, one.level) for one in worn}
        opposite, signs = {}, {}
        rows = conn.execute('SELECT stat, action, positive_lines, negative_lines'
                            ' FROM stat_actions').fetchall()
        single = collections.Counter(action for _stat, action, _up, _down in rows)
        for stat, action, up, down in rows:
            if single[action] == 1 and bool(up) != bool(down):
                signs[action] = (stat, 1 if up else -1)
        sums, plain = collections.OrderedDict(), collections.OrderedDict()
        effects = game_text.worn_effects_by_item(conn, [one.id for one in worn])
        groups = {row[0] for row in conn.execute('SELECT DISTINCT group_id FROM effect_groups')}
        for one in worn:
            for effect in effects.get(one.id, ()):
                if not effect.display or not game_text.holds_at(effect, levels[one.id]):
                    continue
                if (effect.id in groups or not effect.params
                        or effect.action == game_text.STATE_ACTION
                        or source.effect_text(effect.id)):
                    for line in game_text.effect_lines(source, [effect], levels[one.id]):
                        plain.setdefault(line.text, line)
                    continue
                rest = tuple(argument.whole for argument in game_text.arguments(
                    effect.params, levels[one.id])[1:])
                sign = signs.get(effect.action)
                key = ('stat', sign[0], rest) if sign else ('action', effect.action, rest)
                value = game_text.arguments(effect.params, levels[one.id])[0].whole
                sums[key] = sums.get(key, 0) + value * (sign[1] if sign else 1)
                opposite.setdefault(key, {})[sign[1] if sign else 1] = effect
        added = []
        for key, value in sums.items():
            wanted = 1 if value > 0 else -1
            model = opposite[key].get(wanted)
            if value and model is not None:
                added.append(model._replace(id=0, params=[abs(value), 0] + list(
                    model.params[2:]), min_level=None, max_level=None))
        lines = game_text.effect_lines(source, added, 0) + list(plain.values())
    return SetTotal(tuple(lines), len(worn), len(pieces) - len(worn))


def names_of(table, key, ident):
    """{language: name} of a row of one of the name tables."""
    with contextlib.closing(data.connect()) as conn:
        return dict(conn.execute('SELECT language, name FROM %s WHERE %s = ?' % (table, key),
                                 (ident,)).fetchall())


def sublimation_names(state):
    one = catalogue(game_text.FALLBACK_LANGUAGE).sublimations_by_id[state]
    top = one.scrolls[-1]
    return {language: _family_name(one.kind, name) for language, name in names_of(
        'sublimation_names', 'item', top.item).items()}


def named_in(lines, states):
    """Each line as [(text, state or None)]: the first place a state's name is written in it."""
    ordered = sorted((one for one in states if one.name), key=lambda one: -len(one.name))
    out = []
    for line in lines:
        parts = [(line.text, None)]
        for state in ordered:
            for place, (text, held) in enumerate(parts):
                found = None if held else re.search(
                    r'(?<!\w)%s(?!\w)' % re.escape(state.name), text)
                if found:
                    parts[place:place + 1] = [
                        one for one in ((text[:found.start()], None),
                                        (found.group(0), state),
                                        (text[found.end():], None)) if one[0]]
                    break
        out.append(parts)
    return out
