# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu sidekicks (compagnons): their values, spells, equipment slots and item, read from
sqlite only. In this code a companion is a pet or a mount; these characters are sidekicks."""

import collections
import contextlib

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text
from chardata import wakfu_spells_data as spells_data

Sidekick = collections.namedtuple(
    'Sidekick', 'id name family level_min level_max free picture search')
Index = collections.namedtuple('Index', 'sidekicks stat_labels')
State = collections.namedtuple('State', 'id name level lines')
Detail = collections.namedtuple(
    'Detail', 'description characteristics slots items spells states elements stat_labels')

_indexes = {}


def _spell_lines(source, spell, level):
    """(normal lines, critical lines) of a spell. A sidekick's spells take its own level, where
    those of a class stand one level below the character."""
    found = []
    for kind in ('NORMAL', 'CRITICAL'):
        effects = [game_text._effect(source.conn, row[0]) for row in source.conn.execute(
            'SELECT s.effect FROM client_spell_effects s JOIN effects e ON e.id = s.effect'
            ' WHERE s.spell = ? AND e.normal_or_critical = ? ORDER BY s.position',
            (spell, kind)).fetchall()]
        lines = (spells_data.clean(line.text)
                 for line in game_text.effect_lines(source, effects, level))
        found.append(tuple(line for line in lines if line and not line.isdigit()))
    normal, critical = found
    return normal, critical if critical != normal else ()


def _build_index(conn, language):
    names = catalogue_data._in_language(conn, 'client_monster_names', 'monster, name', language)
    families = catalogue_data._in_language(conn, 'monster_family_names', 'family, name', language)
    spell_names = catalogue_data._in_language(conn, 'client_spell_texts', 'spell, name', language)
    pictures = dict(conn.execute(
        "SELECT id, picture FROM client_pictures WHERE family = 'sidekick'"))
    spells = collections.defaultdict(list)
    for sidekick, spell in conn.execute(
            'SELECT sidekick, spell FROM sidekick_spells ORDER BY sidekick, position'):
        spells[sidekick].append(spell)
    source = game_text.TextSource(conn, language)
    found = []
    for ident, low, high, free, family in conn.execute(
            'SELECT s.id, s.level_min, s.level_max, s.free, m.family FROM sidekicks s'
            ' JOIN monsters m ON m.id = s.id').fetchall():
        name, family = names[ident], families.get(family, '')
        texts = [name, family]
        for spell in spells[ident]:
            texts.append(spell_names[spell])
            texts.extend(_spell_lines(source, spell, high)[0])
        found.append(Sidekick(ident, name, family, low, high, bool(free), pictures.get(ident),
                              data._normalized(' '.join(texts))))
    found.sort(key=lambda one: (data._normalized(one.name), one.id))
    return Index(tuple(found), data.stat_labels(conn, language))


def index(language):
    """Every sidekick by name, rebuilt when the database file changes."""
    def build():
        with contextlib.closing(data.connect()) as conn:
            return _build_index(conn, language)
    return catalogue_data._held(_indexes, data._stamp(), language, build)


def sidekick(ident, language):
    return next((one for one in index(language).sidekicks if one.id == ident), None)


def _characteristics(conn, one, level):
    """[(stat key, value)] at a level, without the turns before death, no stat of the site."""
    known = {row[0] for row in conn.execute('SELECT key FROM stats')}
    return [(key.lower(), base + int((level - one.level_min) * per_level))
            for key, base, per_level in conn.execute(
                'SELECT characteristic, base, per_level FROM sidekick_characteristics'
                ' WHERE sidekick = ? ORDER BY position', (one.id,))
            if key.lower() in known]


def _spells(conn, source, one, level, language):
    texts = {}
    for held in (game_text.FALLBACK_LANGUAGE, language):
        texts.update({row[0]: row[1:] for row in conn.execute(
            'SELECT t.spell, t.name, t.description FROM client_spell_texts t'
            ' JOIN sidekick_spells s ON s.spell = t.spell'
            ' WHERE s.sidekick = ? AND t.language = ?', (one.id, held))})
    pictures = dict(conn.execute("SELECT id, picture FROM client_pictures WHERE family = 'spell'"))
    found = []
    for ident, passive, turn, target, cooldown, ap, wp, mp, low, high in conn.execute(
            'SELECT s.spell, s.passive, s.casts_per_turn, s.casts_per_target, s.cooldown,'
            ' c.ap, c.wp, c.mp, c.range_min, c.range_max FROM sidekick_spells s'
            ' JOIN client_spells c ON c.id = s.spell WHERE s.sidekick = ?'
            ' ORDER BY s.position', (one.id,)).fetchall():
        name, description = texts[ident]
        normal, critical = _spell_lines(source, ident, level)
        if passive:
            low = high = 0
        found.append(spells_data.SpellText(
            ident, None, spells_data.clean(name), spells_data.clean(description), normal,
            critical, pictures.get(ident), None, bool(passive), int(ap), int(wp), int(mp),
            int(low), int(high), None, (turn, target, cooldown)))
    return found


def _states(source, one, level, spells):
    """The states the spell lines name, at the level of the sidekick when they grow with it and
    at their highest level otherwise. A state whose text holds a word the site cannot read is
    left out."""
    written = [game_text.Line(line, None) for spell in spells
               for line in spell.lines + spell.critical_lines]
    named = [State(ident, source.state_name(ident), 0, ())
             for ident in sorted(source.named_states) if source.state_name(ident)]
    shown = {held.id for parts in catalogue_data.named_in(written, named)
             for _text, held in parts if held}
    found = []
    for state in named:
        if state.id not in shown:
            continue
        highest, cumulable = source.state_levels(state.id) or (1, 0)
        at = level if highest == one.level_max and not cumulable else highest
        source.unknown.clear()
        lines = catalogue_data._state_lines(source, state.id, at)
        if lines and not source.unknown:
            found.append(State(state.id, state.name, at if highest > 1 else None, lines))
    return found


def detail(one, language, level):
    with contextlib.closing(data.connect()) as conn:
        source = game_text.TextSource(conn, language, keep_elements=True)
        spells = _spells(conn, source, one, level, language)
        items = {}
        for held in (game_text.FALLBACK_LANGUAGE, language):
            items.update({row[0]: row[1:] for row in conn.execute(
                'SELECT i.item, t.name, t.description FROM sidekick_items i'
                ' JOIN sidekick_item_texts t ON t.item = i.item'
                ' WHERE i.sidekick = ? AND t.language = ? ORDER BY i.item', (one.id, held))})
        slot_names = catalogue_data._in_language(
            conn, 'sidekick_slot_names', 'slot, name', language)
        return Detail(
            catalogue_data._in_language(
                conn, 'sidekick_texts', 'sidekick, text', language).get(one.id, ''),
            _characteristics(conn, one, level),
            [slot_names[row[0]] for row in conn.execute(
                'SELECT slot FROM sidekick_slots ORDER BY position')],
            list(items.values()), spells, _states(source, one, level, spells),
            dict(conn.execute('SELECT id, name FROM client_elements')),
            index(language).stat_labels)
