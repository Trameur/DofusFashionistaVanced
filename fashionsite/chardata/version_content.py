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

"""Tell whether a version's item page repeats the one it is compared with, by its data."""

import hashlib
import sqlite3
import time

from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.game_versions import DEFAULT_VERSION, is_beta, main_of

_TTL = 6 * 3600

_CACHE = {}


def _rows_by(cursor, key, left_out=()):
    """id -> every row of every table that has a `key` column, but the tables of left_out."""
    rows = {}
    tables = [name for (name,) in cursor.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall()]
    for table in tables:
        columns = [column[1] for column in cursor.execute('PRAGMA table_info(%s)' % table)]
        if table in left_out or key not in columns:
            continue
        place = columns.index(key)
        for row in cursor.execute('SELECT * FROM %s' % table):
            rows.setdefault(row[place], []).append(repr((table, row)))
    return {row_id: sorted(found) for row_id, found in rows.items()}


def _digest(*parts):
    return hashlib.sha1(repr(parts).encode('utf-8')).hexdigest()


def _signatures(version):
    """(ankama_type, ankama_id) -> digest of everything the page shows."""
    conn = sqlite3.connect(get_items_db_path(version))
    try:
        cursor = conn.cursor()
        of_item = _rows_by(cursor, 'item', ('legacy_item_ids',))
        of_set = _rows_by(cursor, 'item_set', ('items',))
        type_names = dict(cursor.execute('SELECT id, name FROM item_types'))

        signatures = {}
        # Pets and mounts share one ankama id across stat variants
        ambiguous = set()
        for item_id, ankama_type, ankama_id, level, kind, item_set, name in cursor.execute(
                'SELECT id, ankama_type, ankama_id, level, type, item_set, name '
                'FROM items WHERE ankama_id IS NOT NULL '
                'AND COALESCE(removed, 0) = 0'):
            key = (ankama_type, ankama_id)
            if key in signatures:
                ambiguous.add(key)
            signatures[key] = (
                _digest(level, kind, item_set, of_item.get(item_id), of_set.get(item_set)),
                name,
                type_names.get(kind, ''),
            )
        for key in ambiguous:
            del signatures[key]
        return signatures
    finally:
        conn.close()


def _set_digests(cursor):
    of_item = _rows_by(cursor, 'item', ('legacy_item_ids',))
    pieces = {}
    for row in cursor.execute(
            'SELECT item_set, id, ankama_type, ankama_id, level, type, name, removed FROM items '
            'WHERE item_set IS NOT NULL ORDER BY id'):
        pieces.setdefault(row[0], []).append((row, of_item.get(row[1])))
    return {set_id: _digest(rows, pieces.get(set_id))
            for set_id, rows in _rows_by(cursor, 'item_set', ('items',)).items()}


def _resource_digests(cursor):
    used_in = {}
    for row in cursor.execute(
            'SELECT r.ingredient_subtype, r.ingredient_ankama_id, r.quantity, i.ankama_type, '
            'i.ankama_id, i.level, i.name FROM item_recipes r JOIN items i ON i.id = r.item '
            'WHERE COALESCE(i.removed, 0) = 0 ORDER BY 1, 2, 4, 5, 3'):
        used_in.setdefault(row[:2], []).append(row[2:])
    names = {}
    for row in cursor.execute(
            'SELECT ingredient_subtype, ingredient_ankama_id, language, name '
            'FROM item_recipe_ingredient_names ORDER BY 1, 2, 3, 4'):
        names.setdefault(row[:2], []).append(row[2:])
    drops = _rows_by(cursor, 'resource_ankama_id')
    return {key: _digest(found, used_in.get(key),
                         drops.get(key[1]) if key[0] == 'resources' else None)
            for key, found in names.items()}


def _monster_digests(cursor):
    of_spell = {spell_id: _digest(rows) for spell_id, rows
                in _rows_by(cursor, 'spell_ankama_id', ('monster_spells',)).items()}
    spells = {}
    for monster_id, spell_id in cursor.execute(
            'SELECT monster_ankama_id, spell_ankama_id FROM monster_spells ORDER BY 1, position, 2'):
        spells.setdefault(monster_id, []).append(of_spell.get(spell_id))
    return {monster_id: _digest(rows, spells.get(monster_id))
            for monster_id, rows in _rows_by(cursor, 'monster_ankama_id').items()}


_PAGE_DIGESTS = {'set': _set_digests, 'resource': _resource_digests, 'monster': _monster_digests}


def _cached_page_digests(version, page):
    entry = _CACHE.get((version, page))
    now = time.time()
    if entry is not None and now - entry[0] < _TTL:
        return entry[1]
    try:
        conn = sqlite3.connect(get_items_db_path(version))
        try:
            digests = _PAGE_DIGESTS[page](conn.cursor())
        finally:
            conn.close()
    except Exception:
        # Unreadable catalogue: the page stays canonical
        digests = {}
    _CACHE[(version, page)] = (now, digests)
    return digests


def canonical_page_version(game_version, page, page_id):
    """The main of a beta whose set, resource or monster page repeats it, else game_version."""
    try:
        if not is_beta(game_version):
            return game_version
    except KeyError:
        return game_version
    main = main_of(game_version)
    mine = _cached_page_digests(game_version, page).get(page_id)
    return main if mine and mine == _cached_page_digests(main, page).get(page_id) else game_version


def _cached_signatures(version):
    entry = _CACHE.get(version)
    now = time.time()
    if entry is not None and now - entry[0] < _TTL:
        return entry[1]
    try:
        signatures = _signatures(version)
    except Exception:
        # Unreadable catalogue: the page stays canonical
        signatures = {}
    _CACHE[version] = (now, signatures)
    return signatures


def _compared_with(game_version):
    """The version a page is compared with: its game's main for a beta, else Dofus 3."""
    try:
        if is_beta(game_version):
            return main_of(game_version)
    except KeyError:
        pass
    return DEFAULT_VERSION


def repeats_the_live_version(game_version, ankama_type, ankama_id):
    """True when the page repeats its reference one: its main for a beta, else Dofus 3 with the same picture."""
    if not game_version or game_version == DEFAULT_VERSION:
        return False

    reference = _compared_with(game_version)
    key = (ankama_type, ankama_id)
    live = _cached_signatures(reference).get(key)
    mine = _cached_signatures(game_version).get(key)
    if live is None or mine is None:
        return False

    live_digest, live_name, live_type = live
    digest, name, type_name = mine
    if digest != live_digest or name != live_name:
        return False

    if is_beta(game_version):
        return True

    from chardata.image_store import get_image_url
    return (get_image_url(type_name, name, game_version)
            == get_image_url(live_type, live_name, reference))


def canonical_version(game_version, ankama_type, ankama_id):
    """The version whose page is the canonical one, following a beta to its main's."""
    if repeats_the_live_version(game_version, ankama_type, ankama_id):
        return canonical_version(_compared_with(game_version),
                                 ankama_type, ankama_id)
    return game_version
