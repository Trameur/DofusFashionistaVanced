# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Every Wakfu name a player can write, in every language of the game, by its words."""

import collections
import contextlib
import difflib
import re
import threading

from django.utils import translation
from django.utils.translation import gettext

from chardata import wakfu_encyclopedia_data as data
from chardata.wakfu_game_text import TextSource
from fashionistapulp.fashion_util import strip_accents
from fashionistapulp.wakfu_slots import RARITIES

(ITEM, RUNE, SUBLIMATION, SPELL, CLASS, RARITY, ELEMENT, LEVEL, HEADING, LABEL) = (
    'item', 'rune', 'sublimation', 'spell', 'class', 'rarity', 'element', 'level', 'heading',
    'label')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
CLOSE = 0.8

_WORD = re.compile(r'[^\W_]+')
_ROMAN = {'i': '1', 'ii': '2', 'iii': '3', 'iv': '4'}
_LEVELS = 'level levels lvl lvls lv niveau niveaux niv nivel nv stufe'
_HEADINGS = {
    RUNE: 'rune runes runa runas runen',
    SUBLIMATION: 'sublimation sublimations sublimacion sublimaciones sublimacao sublimacoes '
                 'subli sublis sublimationen',
    SPELL: 'spell spells sort sorts hechizo hechizos feitico feiticos zauber actif actifs '
           'active actives activo activos ativo ativos aktiv passif passifs passive passives '
           'pasivo pasivos pasiva pasivas passivo passivos passiv deck',
}
_LABELS = (
    'build stuff set equipement equipment equipo equipamento ausrustung item items objet objets '
    'class classe clase klasse element elements elemento elementos elemente emblem embleme '
    'emblema second seconde secondary main hand weapon arme arma waffe left right gauche droite '
    'a an the of with and my on at in to un une le la les l de du des d avec et mon ma mes sur '
    'en au aux je el los las y con mi mis del o os as e com meu minha do da dos das der die das '
    'und mit mein meine')

_COLOURS = {
    1: 'red rouge rouges rojo roja rojos rojas vermelho vermelha vermelhos vermelhas rot rote '
       'roten roter rotes',
    2: 'green vert verte verts vertes verde verdes grun grune grunen gruner grunes',
    3: 'blue bleu bleue bleus bleues azul azules azuis blau blaue blauen blauer blaues',
    4: 'white blanc blanche blancs blanches blanco blanca blancos blancas branco branca brancos '
       'brancas weiß weiße weißen weißer weisse weissen weisser',
}
COLOURS = {word: colour for colour, listed in _COLOURS.items() for word in listed.split()}

Lexicon = collections.namedtuple(
    'Lexicon', 'names shown longest items_with by_letter types by_type')

_lock = threading.Lock()
_held = {}


def words(text):
    """[(plain word, start, end)] of a text."""
    return [(strip_accents(found.group()).lower().replace('œ', 'oe'), *found.span())
            for found in _WORD.finditer(text)]


def key_of(text):
    return tuple(word for word, _start, _end in words(text))


def _rows(conn):
    """(kind, id, name) of everything the game names."""
    yield from ((ITEM, *row) for row in conn.execute('SELECT item, name FROM item_names'))
    yield from ((RUNE, *row) for row in conn.execute('SELECT shard, name FROM shard_names'))
    yield from ((SUBLIMATION, *row) for row in conn.execute(
        'SELECT item, name FROM sublimation_names'))
    yield from ((SPELL, *row) for row in conn.execute(
        'SELECT spell, name FROM spell_names JOIN client_spells ON client_spells.id = spell'))
    yield from ((LABEL, *row) for row in conn.execute(
        'SELECT item_type, name FROM item_type_names'))
    yield from ((RARITY, rarity, name) for rarity, name in conn.execute(
        'SELECT rarity, name FROM rarity_names') if rarity in RARITIES)
    for language in LANGUAGES:
        source = TextSource(conn, language)
        for (breed,) in conn.execute('SELECT id FROM breeds').fetchall():
            yield CLASS, breed, source.breed_name(breed) or ''
        with translation.override(language):
            for key, name in (('fire', gettext('Fire')), ('water', gettext('Water')),
                              ('earth', gettext('Earth')), ('air', gettext('Air'))):
                yield ELEMENT, key, name


def _build(conn):
    names = collections.defaultdict(lambda: collections.defaultdict(set))
    shown = {}
    types, by_type = collections.defaultdict(set), collections.defaultdict(set)
    type_of = dict(conn.execute('SELECT id, type FROM items'))

    def put(kind, ident, key, name):
        if key:
            names[key][kind].add(ident)
            shown.setdefault(key, name)
    for kind, ident, name in _rows(conn):
        key = key_of(name)
        put(kind, ident, key, name)
        if kind == SUBLIMATION and len(key) > 1 and key[-1] in _ROMAN:
            put(kind, ident, key[:-1] + (_ROMAN[key[-1]],), name)
            put(kind, ident, key[:-1], name)
        if kind == ITEM:
            by_type[type_of.get(ident)].add(' '.join(key))
        if kind == LABEL:
            for word in key:
                put(kind, ident, (word,), word)
            for word in key_of(name.partition('(')[0]):
                types[word].add(ident)
    for word in _LEVELS.split():
        put(LEVEL, word, (word,), word)
    for kind, listed in _HEADINGS.items():
        for word in listed.split():
            put(HEADING, kind, (word,), word)
    for word in _LABELS.split():
        put(LABEL, word, (word,), word)
    longest = collections.Counter()
    items_with = collections.Counter()
    by_letter = collections.defaultdict(set)
    for key, kinds in names.items():
        longest[key[0]] = max(longest[key[0]], len(key))
        if kinds.keys() & {ITEM, RUNE, SUBLIMATION, SPELL}:
            by_letter[key[0][0]].add(' '.join(key))
        if ITEM in kinds:
            items_with.update(set(key))
    return Lexicon({key: {kind: frozenset(idents) for kind, idents in kinds.items()}
                    for key, kinds in names.items()}, shown, dict(longest), dict(items_with),
                   {letter: tuple(sorted(keys)) for letter, keys in by_letter.items()},
                   dict(types), {kind: tuple(sorted(keys)) for kind, keys in by_type.items()})


def lexicon():
    """The names, rebuilt when the database file changes."""
    stamp = data._stamp()
    with _lock:
        if stamp not in _held:
            with contextlib.closing(data.connect()) as conn:
                built = _build(conn)
            _held.clear()
            _held[stamp] = built
        return _held[stamp]


def _nearest(typed, keys):
    """The key nearest to one of the texts typed, None when none is near."""
    best = (0, None)
    for one in dict.fromkeys(typed):
        near = [key for key in keys if len(one) > 3 and abs(len(key) - len(one)) < 4]
        for key in difflib.get_close_matches(one, near, 1, CLOSE):
            best = max(best, (difflib.SequenceMatcher(None, key, one).ratio(), key))
    return best[1]


def close_name(book, text):
    """The name of the game nearest to a misspelt one, None when none is near.

    A text that names a type of item gets an item of that type first."""
    typed = key_of(text)
    telling = [word for word in typed if LABEL not in book.names.get((word,), ())]
    forms = [form for form in (' '.join(typed), ' '.join(telling)) if form]
    kinds = set().union(*(book.types.get(word, ()) for word in typed))
    keys = [key for kind in sorted(kinds) for key in book.by_type.get(kind, ())]
    holding = [key for key in keys if telling and set(telling) <= set(key.split())]
    found = min(holding, key=lambda one: (len(one), one), default=None) or _nearest(forms, keys)
    for form in forms:
        found = found or _nearest([form], book.by_letter.get(form[0], ()))
    return book.shown[tuple(found.split(' '))] if found else None
