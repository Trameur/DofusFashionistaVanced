# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Link and profanity filtering for user-submitted text."""

import contextlib
import pathlib
import re
import sqlite3
import unicodedata

from django.utils.translation import gettext_lazy as _

from fashionistapulp.fashionista_config import get_items_db_path


ALLOWED_HOSTS = {
    'dofusfashionista.gg',
    'www.dofusfashionista.gg',
    'fashionistavanced.com',
    'www.fashionistavanced.com',
}

_URL_RE = re.compile(
    r'\b(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s]*)?',
    re.IGNORECASE,
)

# A full stop with no space before the next sentence, not an address
_SENTENCE_BREAK = re.compile(r'(?!www\.)[^\W\d_]+\.(?!(?:Com|Net|Org|Info|Gg|Io|Ru|Me|Tv|Xyz|Shop|Site|Top|App)$)'
                             r'[A-Z][a-z]+')

# Use lowercase ASCII entries and avoid class names and stat terms.
_PROFANITY_WORDS = {
    'putain', 'pute', 'putes', 'merde', 'merdique', 'connard', 'connards',
    'connasse', 'connasses', 'salope', 'salopes', 'encule', 'encules',
    'enculer', 'enculee', 'enculees', 'fdp', 'ntm', 'tg', 'pd', 'pede',
    'pedes', 'tarlouze', 'tapette', 'petasse', 'petasses', 'batard',
    'batards', 'cul', 'couille', 'couilles', 'fiotte', 'fiottes',
    'fuck', 'fucking', 'fucker', 'fuckers', 'shit', 'shitty', 'bitch',
    'bitches', 'asshole', 'assholes', 'cunt', 'cunts', 'dick', 'dicks',
    'whore', 'whores', 'slut', 'sluts', 'retarded',
    'mierda', 'mierdas', 'joder', 'puta', 'putas', 'puto', 'putos', 'cabron',
    'cabrones', 'cabrona', 'cabronas', 'gilipollas', 'polla', 'pollas',
    'maricon', 'maricones', 'marica', 'maricas', 'mariconazo',
    'pendejo', 'pendejos', 'pendeja', 'pendejas', 'culero', 'culeros',
    'chinga', 'chingar', 'chingada', 'chingadera', 'chingate', 'pinche',
    'verga', 'vergas', 'mamon', 'mamones', 'imbecil', 'imbeciles',
    'zorra', 'zorras', 'perra', 'perras', 'puton', 'putones',
    'porra', 'caralho', 'caralhos', 'merdas', 'viado', 'viados', 'bicha',
    'bichas', 'cuzao', 'cuzoes', 'babaca', 'babacas', 'corno', 'cornos',
    'corna', 'cornas', 'vagabunda', 'vagabundas', 'vagabundo', 'vagabundos',
    'buceta', 'bucetas', 'piranha', 'piranhas', 'foda', 'foder', 'fodase',
    'fodam', 'fodido', 'fodida', 'fodidos', 'fodidas', 'caralha', 'porras', 'pqp',
    'puta que pariu', 'arrombado', 'arrombados', 'otario', 'otarios',
    'faggot', 'faggots', 'fag', 'nigger', 'niggers', 'nigga', 'niggas',
    'kike', 'spic', 'chink', 'gook',
}

# Without their accent these are everyday words
_ACCENTED_PROFANITY = re.compile(r'\bcoños?\b', re.IGNORECASE)

_NAME_TABLES = ('item_names', 'item_recipe_ingredient_names', 'set_names', 'monster_names')


def _normalize(text):
    folded = unicodedata.normalize('NFKD', text)
    folded = ''.join(c for c in folded if not unicodedata.combining(c))
    return folded.lower()


def _extract_hosts(content):
    hosts = []
    for match in _URL_RE.finditer(content):
        if _SENTENCE_BREAK.fullmatch(match.group(0)):
            continue
        url = match.group(0).lower()
        url_no_scheme = re.sub(r'^https?://', '', url)
        host = url_no_scheme.split('/', 1)[0]
        hosts.append(host)
    return hosts


def check_links(content):
    return [h for h in _extract_hosts(content) if h not in ALLOWED_HOSTS]


def check_profanity(content):
    """Match banned words at word boundaries."""
    text = _normalize(content)
    for word in _PROFANITY_WORDS:
        if re.search(r'\b' + re.escape(word) + r'\b', text):
            return True
    return bool(_ACCENTED_PROFANITY.search(unicodedata.normalize('NFC', content)))


def _without_game_names(content, game_version):
    """The text less the item, set and monster names of this game that would be refused."""
    names = set()
    try:
        uri = pathlib.Path(get_items_db_path(game_version)).resolve().as_uri() + '?mode=ro'
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
            for table in _NAME_TABLES:
                names.update(name for name, in db.execute('SELECT name FROM %s' % table) if name)
    except sqlite3.Error:
        return content
    folded = content.lower()
    for name in sorted(names, key=len, reverse=True):
        if name.lower() in folded and (check_links(name) or check_profanity(name)):
            content = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(name), ' ', content, flags=re.IGNORECASE)
    return content


def validate_comment(content, game_version=None):
    """Return (is_clean, error_message). The names the game itself uses are never refused."""
    if game_version and (check_links(content) or check_profanity(content)):
        content = _without_game_names(content, game_version)
    bad_hosts = check_links(content)
    if bad_hosts:
        return False, _("Please remove external links. Only dofusfashionista.gg links are allowed.")
    if check_profanity(content):
        return False, _("Please keep your comment respectful.")
    return True, ''
