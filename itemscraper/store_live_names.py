#!/usr/bin/env python3
"""store_live_names.py - give a beta the names its own files still hold in French.

A beta ships some names before Ankama translates them: the French text sits in
every language. The live version of the same game has the translated name of the
same id, taken only when the French text is the same on both sides.

Usage (from itemscraper/):
    python store_live_names.py --game-version retrobeta
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
for path in (CURRENT_DIR, os.path.join(os.path.dirname(CURRENT_DIR), 'fashionistapulp')):
    if path not in sys.path:
        sys.path.insert(0, path)

from fashionistapulp.game_versions import is_beta, main_of  # noqa: E402
from store_item_obtainment import _save_db_to_dump, get_items_db_path  # noqa: E402
from store_retro_pet_bonuses import VARIANT_ID_BASE  # noqa: E402

LANGUAGES = ('en', 'es', 'pt', 'de')
# (label, names table, its owner column, owner table with the English name)
OWNED = (('items', 'item_names', 'item', 'items'), ('sets', 'set_names', 'item_set', 'sets'))
INGREDIENTS = 'item_recipe_ingredient_names'


def _owned_names(conn, names, column, owner):
    """{ankama id: {language: name}} of the owners whose ankama id is theirs alone, a pet's bonus variants aside."""
    found, rows_of = {}, {}
    for row_id, ankama_id, name in conn.execute(
            'SELECT id, ankama_id, name FROM %s WHERE id < ?' % owner, (VARIANT_ID_BASE,)):
        rows_of.setdefault(ankama_id, []).append(row_id)
        found[row_id] = {'en': name}
    for row_id, language, name in conn.execute('SELECT %s, language, name FROM %s' % (column, names)):
        if row_id in found:
            found[row_id][language] = name
    return {ankama_id: (ids[0], found[ids[0]]) for ankama_id, ids in rows_of.items()
            if ankama_id and len(ids) == 1}


def _ingredient_names(conn):
    found = {}
    for ankama_id, subtype, language, name in conn.execute(
            'SELECT ingredient_ankama_id, ingredient_subtype, language, name FROM %s' % INGREDIENTS):
        found.setdefault((ankama_id, subtype), {})[language] = name
    return {key: (key, names) for key, names in found.items()}


def translated_since(beta, live):
    """[(row, language, name)] of the names the beta holds in French and the live version translates."""
    out = []
    for key, (row, names) in beta.items():
        _live_row, live_names = live.get(key, (None, {}))
        french = names.get('fr')
        if not french or live_names.get('fr') != french:
            continue
        out.extend((row, language, live_names[language]) for language in LANGUAGES
                   if names.get(language) == french and live_names.get(language)
                   and live_names[language] != french)
    return out


def store_live_names(beta, live):
    """Writes them on the open beta database; returns {kind: names written}."""
    written = {}
    for label, names, column, owner in OWNED:
        found = translated_since(_owned_names(beta, names, column, owner),
                                 _owned_names(live, names, column, owner))
        for row, language, name in found:
            beta.execute('UPDATE %s SET name = ? WHERE %s = ? AND language = ?' % (names, column),
                         (name, row, language))
            if language == 'en':
                beta.execute('UPDATE %s SET name = ? WHERE id = ?' % owner, (name, row))
        written[label] = len(found)
    found = translated_since(_ingredient_names(beta), _ingredient_names(live))
    for (ankama_id, subtype), language, name in found:
        beta.execute('UPDATE %s SET name = ? WHERE ingredient_ankama_id = ? AND ingredient_subtype = ? '
                     'AND language = ?' % INGREDIENTS, (name, ankama_id, subtype, language))
    written['ingredients'] = len(found)
    beta.commit()
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description='Give a beta the names the live game translates')
    parser.add_argument('--game-version', required=True)
    args = parser.parse_args(argv)
    if not is_beta(args.game_version):
        parser.error('%s is no beta' % args.game_version)
    live_version = main_of(args.game_version)
    path = get_items_db_path(args.game_version)
    beta = sqlite3.connect(path)
    live = sqlite3.connect(get_items_db_path(live_version))
    try:
        written = store_live_names(beta, live)
    finally:
        beta.close()
        live.close()
    print('[%s] names taken from %s, still French in the beta files: %s' % (
        args.game_version, live_version,
        ', '.join('%d %s' % (count, kind) for kind, count in written.items())))
    if any(written.values()):
        _save_db_to_dump(path, args.game_version)


if __name__ == '__main__':
    main()
