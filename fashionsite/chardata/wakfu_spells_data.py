# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The spells of the Wakfu classes: their texts in the reader's language, read from sqlite
only, and their figures at one level, read by wakfu_turn."""

import collections
import contextlib
import functools
import html
import re
import threading

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text
from chardata.image_store import RETRO_PLACEHOLDER
from fashionistapulp import wakfu_sublimations, wakfu_turn

TOP_LEVEL = wakfu_turn.TEXT_LEVEL
#: The breed the client gives the spells every class can take
EVERY_CLASS = -2
BRANCHES = ('fire', 'water', 'earth', 'air')
SPELL_ICON = 'chardata/spells/wakfu/%s.webp'
STATE_ICON = 'chardata/states/wakfu/%s.webp'
CLASS_ICON = 'chardata/classes/wakfu/portrait80/%s0.webp'
FIGURES_HELD = 64

_TAG = re.compile(r'<[^>]*>')
_SPACES = re.compile(r'\s+')
_LINE_MARK = re.compile(r'\s+-\s+')
_TWO_MINUSES = re.compile(r'--(?=\d)')
_FIRST_NUMBER = re.compile(r'-?\d+(?!\s?%)')
_NUMBER = re.compile(r'\d+')
_GROUPING = re.compile(r'(?<=\d)[\s,.\u00a0\u202f](?=\d{3}(?!\d))')
# What a line of the English text gives, and the lines that only speak of it
_GIVES = {
    'heal': (re.compile(r'\bheal(?:s|ing|ed)?\b|\bhealth st(?:eal|olen)|\brevives\b'
                        r'|\bback to life\b', re.I),
             re.compile(r'heal(?:s|ing) (?:performed|received|resistance|mastery|spell|reduced)'
                        r'|converted to armor|\bhealing is applied', re.I)),
    'armor': (re.compile(r'\barmor\b', re.I),
              re.compile(r'armor (?:received|given|removal|gains|cap|point|is based|is doubled)'
                         r'|(?:removes?|consumes|steals|loses|suffered on) .*armor'
                         r'|(?:penetrates|through|out of|same amount of|\(on|has|have|has no) armor'
                         r'|^(?:if|when)\b[^,]*armor:|armor on the target', re.I))}

SpellText = collections.namedtuple(
    'SpellText', 'id breed name description lines critical_lines picture branch passive ap wp '
                 'mp low high unlock casts resources', defaults=((),))
Index = collections.namedtuple('Index', 'language classes spells by_breed stat_labels states')
Figures = collections.namedtuple('Figures', 'damage heal armor mechanics aura')

_lock = threading.Lock()
_indexes = {}
_figures = collections.OrderedDict()


def clean(text):
    """A client text without its markup, on one line."""
    return _SPACES.sub(' ', html.unescape(_TAG.sub('', text or ''))).strip()


def text_lines(text):
    """The lines of a stored effect text; one kept on one line has ' - ' before each sub-effect."""
    return tuple(_TWO_MINUSES.sub('-', one.strip()) for line in (text or '').split('\n')
                 for one in _LINE_MARK.split(' ' + clean(line)) if one.strip())


def _by_language(conn, sql, language):
    found = {}
    for one in (wakfu_game_text.FALLBACK_LANGUAGE, language):
        found.update({row[0]: row[1:] for row in conn.execute(sql, (one,))})
    return found


def _client_lines(conn, source, spell, kind):
    effects = [wakfu_game_text._effect(conn, row[0]) for row in conn.execute(
        'SELECT s.effect FROM client_spell_effects s JOIN effects e ON e.id = s.effect'
        ' WHERE s.spell = ? AND e.normal_or_critical = ? ORDER BY s.position',
        (spell, kind)).fetchall()]
    lines = (clean(wakfu_game_text.localized(line.text, source.language))
             for line in wakfu_game_text.effect_lines(source, effects, TOP_LEVEL - 1))
    return tuple(line for line in lines if line and not line.isdigit())


def _with_units(lines, client):
    """The lines of the game's site, which drops the unit of a line on a characteristic, each such
    line taken from the client."""
    units = {found.group(1): line for line in client
             for found in [re.match(r'(-?\d+)\s?%', line)] if found}
    return tuple(units.get(found.group(), line) if found else line
                 for line in lines for found in [_FIRST_NUMBER.match(line)])


def _branch_names(conn):
    """{client element id: fire, water, earth or air}, by the spells both sources hold."""
    return {number: name.lower() for number, name in conn.execute(
        'SELECT DISTINCT c.element, s.element FROM client_spells c JOIN spells s'
        ' ON s.id = c.id WHERE s.element IS NOT NULL')}


def _build_index(conn, language):
    source = wakfu_game_text.TextSource(conn, language)
    breeds = [row[0] for row in conn.execute(
        'SELECT DISTINCT breed FROM client_spells WHERE breed IN (SELECT id FROM breeds)')]
    classes = tuple(sorted(((breed, source.breed_name(breed)) for breed in breeds),
                           key=lambda one: data._normalized(one[1])))
    texts = _by_language(conn, 'SELECT spell, name, description FROM client_spell_texts'
                               ' WHERE language = ?', language)
    effects = _by_language(conn, 'SELECT spell, shown, shown_critical FROM spell_text'
                                 ' WHERE language = ?', language)
    pictures = dict(conn.execute(
        "SELECT id, picture FROM client_pictures WHERE family = 'spell'").fetchall())
    block = wakfu_sublimations.load()
    passives = block.PASSIVES if block else {}
    casts, costs = (getattr(block, name, {}) for name in ('SPELL_CASTS', 'SPELL_COSTS'))
    branches = _branch_names(conn)
    unitless = {row[0] for row in conn.execute(
        'SELECT s.spell FROM client_spell_effects s JOIN effects e ON e.id = s.effect'
        ' JOIN effect_texts t ON t.effect = e.id AND t.language = ?'
        " WHERE e.action IN (?, ?) AND trim(t.text, char(10) || ' ') = '[se]'",
        (wakfu_game_text.FALLBACK_LANGUAGE,) + wakfu_game_text.CHARACTERISTIC_ACTIONS)}
    spells, by_breed = {}, collections.defaultdict(list)
    for row in conn.execute('SELECT id, breed, ap, wp, mp, range_min, range_max, element,'
                            ' unlock_level FROM client_spells ORDER BY unlock_level, id'):
        ident, breed, ap, wp, mp, low, high, element, unlock = row
        if breed not in breeds and breed != EVERY_CLASS:
            continue
        name, description = texts.get(ident, (str(ident), ''))
        if ident in effects:
            lines, critical = (text_lines(one) for one in effects[ident])
            if ident in unitless:
                lines = _with_units(lines, _client_lines(conn, source, ident, 'NORMAL'))
        else:
            lines, critical = (_client_lines(conn, source, ident, kind)
                               for kind in ('NORMAL', 'CRITICAL'))
        spells[ident] = SpellText(
            ident, breed, clean(name), clean(description), lines,
            critical if critical != lines else (), pictures.get(ident), branches.get(element),
            ident in passives, int(ap), int(wp), int(mp), int(low), int(high), unlock,
            casts.get(ident), costs.get(ident, ()))
        by_breed[breed].append(ident)
    states = {}
    for french, name in conn.execute(
            'SELECT f.name, t.name FROM state_texts f JOIN state_texts t ON t.state = f.state'
            ' WHERE f.language = ? AND t.language = ? ORDER BY f.state',
            (wakfu_turn.TEXT_LANGUAGE, language)):
        states.setdefault(clean(french), clean(name))
    return Index(language, classes, spells, dict(by_breed), data.stat_labels(conn, language),
                 states)


def index(language):
    """The spell texts of one language, rebuilt when the database file changes."""
    stamp = data._stamp()
    with _lock:
        for held in [one for one in _indexes if one[0] != stamp]:
            del _indexes[held]
        key = (stamp, language)
        if key not in _indexes:
            with contextlib.closing(data.connect()) as conn:
                _indexes[key] = _build_index(conn, language)
        return _indexes[key]


def figures(class_id, level):
    """The damage, heal and armor rows of a class at one level, and its aura."""
    key = (data._stamp(), class_id, level)
    with _lock:
        if key in _figures:
            _figures.move_to_end(key)
            return _figures[key]
    book = wakfu_turn.SpellBook(data.database_path())
    try:
        found = Figures(book.spells(class_id, level),
                        book.family_spells(class_id, level, 'heal'),
                        book.family_spells(class_id, level, 'armor'),
                        book.class_mechanics(class_id) + book.given(class_id, level),
                        book.aura(class_id))
    finally:
        book.close()
    with _lock:
        _figures[key] = found
        while len(_figures) > FIGURES_HELD:
            _figures.popitem(last=False)
    return found


def figures_of_the_text(spell):
    """Every whole number of a spell's effect text, which holds the figures at TOP_LEVEL.

    Two figures side by side ('60 793') read as one grouped number too, so both are kept."""
    return {int(one) for line in spell.lines for text in (line, _GROUPING.sub('', line))
            for one in _NUMBER.findall(text)}


def english_lines(class_id):
    """{spell id: lines of the English text} of a class, the language _GIVES reads."""
    return _english_lines(data._stamp(), class_id)


@functools.lru_cache(maxsize=32)
def _english_lines(_stamp, class_id):
    with contextlib.closing(data.connect()) as conn:
        found = {ident: text_lines(shown) for ident, shown in conn.execute(
            "SELECT t.spell, t.shown FROM spell_text t JOIN client_spells c ON c.id = t.spell"
            " WHERE t.language = 'en' AND c.breed = ?", (class_id,))}
        missing = [ident for ident, in conn.execute(
            'SELECT id FROM client_spells WHERE breed = ?', (class_id,)) if ident not in found]
        source = wakfu_game_text.TextSource(conn, 'en') if missing else None
        for ident in missing:
            found[ident] = _client_lines(conn, source, ident, 'NORMAL')
    return found


def lines_that_give(lines, family):
    """The lines of a spell's English text that give a heal or armor."""
    gives, speaks_of = _GIVES[family]
    return [line for line in lines if gives.search(line) and not speaks_of.search(line)]


def heals_left_out(lines, bases):
    """Whether a text heals by more than the figures of bases, each good for one line."""
    held = collections.Counter(bases)
    for line in lines_that_give(lines, 'heal'):
        figure = next((int(one) for one in _NUMBER.findall(_GROUPING.sub('', line))
                       if held[int(one)] > 0), None)
        if figure is None:
            return True
        held[figure] -= 1
    return False


def spell_icon(spell):
    """(static path, whether it is the placeholder) of a spell's icon."""
    if spell.picture is None:
        return RETRO_PLACEHOLDER, True
    return SPELL_ICON % spell.picture, False


def state_looks(idents, language):
    """{state id: (name, static path of its picture, whether that is the placeholder)}"""
    looks = {}
    with contextlib.closing(data.connect()) as conn:
        source = wakfu_game_text.TextSource(conn, language)
        for ident in idents:
            row = conn.execute("SELECT picture FROM client_pictures WHERE family = 'state'"
                               ' AND id = ?', (ident,)).fetchone()
            looks[ident] = (clean(source.state_name(ident)),
                            STATE_ICON % row[0] if row else RETRO_PLACEHOLDER, row is None)
    return looks


def cast_limits(idx):
    """{spell id: casts in one turn on one target, None where the game sets no limit}, or None
    where the generated block does not hold them."""
    known = wakfu_sublimations.cast_limits() or {}
    return {ident: known[ident] for ident in idx.spells if ident in known} or None


def active_unlocks(idx, class_id):
    """{active spell id: unlock level} of a class, the spells of every class included."""
    return {ident: idx.spells[ident].unlock
            for breed in (class_id, EVERY_CLASS) for ident in idx.by_breed.get(breed, ())
            if not idx.spells[ident].passive}


def class_of_name(name):
    """The class id a stored class name stands for in any language, or None."""
    wanted = data._normalized(name)
    if not wanted:
        return None
    with contextlib.closing(data.connect()) as conn:
        source = {language: wakfu_game_text.TextSource(conn, language) for (language,) in
                  conn.execute('SELECT DISTINCT language FROM client_breed_names').fetchall()}
        for (breed,) in conn.execute('SELECT id FROM breeds ORDER BY id').fetchall():
            if any(data._normalized(one.breed_name(breed)) == wanted
                   for one in source.values()):
                return breed
    return None
