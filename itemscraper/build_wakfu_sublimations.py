#!/usr/bin/env python3
"""Store the Wakfu sublimation scrolls from Ankama's mirrored data.

    python build_wakfu_sublimations.py  (after build_wakfu_db.py, which wipes the db)

A scroll the open data still lists but the client holds no record of is left out.
"""

from __future__ import annotations

import argparse
import collections
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), 'fashionistapulp'))
from fashionistapulp.fashionista_config import get_items_db_path  # noqa: E402
try:
    from itemscraper.build_wakfu_recipes import chosen_recipes, every_name, read, titles
    from itemscraper.wakfu_mirror import current_build_dir  # noqa: E402
except ImportError:
    from build_wakfu_recipes import chosen_recipes, every_name, read, titles
    from wakfu_mirror import current_build_dir  # noqa: E402

SUBLIMATION_TYPE = 812
STATE_ACTION = 304

TABLES = (
    ('sublimations', 'item INTEGER PRIMARY KEY, state INTEGER, state_level INTEGER,'
     ' kind TEXT, colours TEXT, rarity INTEGER, gfx INTEGER,'
     ' FOREIGN KEY(state) REFERENCES states(id)'),
    ('sublimation_names', 'item INTEGER, language TEXT, name TEXT,'
     ' PRIMARY KEY (item, language)'),
    ('sublimation_descriptions', 'item INTEGER, language TEXT, description TEXT,'
     ' PRIMARY KEY (item, language)'),
    ('sublimation_recipes', 'item INTEGER, position INTEGER, ingredient_ankama_id INTEGER,'
     ' quantity INTEGER, PRIMARY KEY (item, position)'),
    ('sublimation_craft_jobs', 'item INTEGER PRIMARY KEY, job_ankama_id INTEGER,'
     ' level INTEGER'),
    ('sublimation_ingredient_names', 'ingredient_ankama_id INTEGER, language TEXT,'
     ' name TEXT, PRIMARY KEY (ingredient_ankama_id, language)'),
)


def kind_of(parameters):
    if parameters['isEpic']:
        return 'epic'
    return 'relic' if parameters['isRelic'] else 'normal'


def state_of(definition):
    """(state, level) of a scroll's one equip effect."""
    effects = [one['effect']['definition'] for one in definition['equipEffects']]
    given = [one['params'] for one in effects if one['actionId'] == STATE_ACTION]
    if len(given) != 1:
        raise ValueError('sublimation %s gives %d states'
                         % (definition['item']['id'], len(given)))
    return int(given[0][0]), int(given[0][2])


def scrolls(raw_dir):
    for row in read(raw_dir, 'items.json'):
        if row['definition']['item']['baseParameters']['itemTypeId'] == SUBLIMATION_TYPE:
            yield row


def build(db_path, raw_dir):
    counts = collections.Counter()
    recipes = chosen_recipes(raw_dir, collections.Counter())
    ingredients = collections.defaultdict(list)
    for row in read(raw_dir, 'recipeIngredients.json'):
        ingredients[row['recipeId']].append(row)
    names = every_name(raw_dir)

    conn = sqlite3.connect(str(db_path))
    try:
        for table, columns in TABLES:
            conn.execute('DROP TABLE IF EXISTS %s' % table)
            conn.execute('CREATE TABLE %s (%s)' % (table, columns))
        conn.execute('CREATE INDEX IF NOT EXISTS idx_effects_container'
                     ' ON effects(container_type, container)')
        held = {row[0] for row in conn.execute(
            "SELECT id FROM client_pictures WHERE family = 'item'")}
        mentioned = set()
        for row in scrolls(raw_dir):
            definition = row['definition']
            item = definition['item']
            ident = item['id']
            if ident not in held:
                counts['scroll the client has no record of'] += 1
                continue
            state, level = state_of(definition)
            conn.execute('INSERT INTO sublimations VALUES (?, ?, ?, ?, ?, ?, ?)', (
                ident, state, level, kind_of(item['sublimationParameters']),
                ','.join(map(str, item['sublimationParameters']['slotColorPattern'])),
                item['baseParameters']['rarity'], item['graphicParameters']['gfxId']))
            counts['scrolls'] += 1
            for statement, node in (
                    ('INSERT INTO sublimation_names VALUES (?, ?, ?)', row.get('title')),
                    ('INSERT INTO sublimation_descriptions VALUES (?, ?, ?)',
                     row.get('description'))):
                conn.executemany(
                    statement,
                    [(ident, language, text) for language, text in sorted(
                        titles(node).items())])
            recipe = recipes.get(ident)
            lines = sorted(ingredients.get(recipe['id']) or (), key=lambda one: (
                one['ingredientOrder'], one['itemId'])) if recipe else []
            if not lines:
                continue
            for position, line in enumerate(lines):
                conn.execute('INSERT INTO sublimation_recipes VALUES (?, ?, ?, ?)',
                             (ident, position, line['itemId'], line['quantity']))
                mentioned.add(line['itemId'])
            conn.execute('INSERT INTO sublimation_craft_jobs VALUES (?, ?, ?)',
                         (ident, recipe['categoryId'], recipe['level']))
            counts['craftable scrolls'] += 1
        for ingredient in sorted(mentioned):
            said = names.get(ingredient) or {}
            if not said:
                counts['ingredient nobody names'] += 1
            conn.executemany(
                'INSERT INTO sublimation_ingredient_names VALUES (?, ?, ?)',
                [(ingredient, language, name) for language, name in sorted(said.items())])
        conn.commit()
    finally:
        conn.close()
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', default=None,
                        help='the mirrored build (default: the one in transformed_wakfu.json)')
    parser.add_argument('--db', default=None)
    args = parser.parse_args(argv)

    raw_dir = args.raw or current_build_dir()
    if raw_dir is None:
        parser.error('no mirrored build; run get_items_wakfu.py first')
    db_path = Path(args.db or get_items_db_path('wakfu'))
    if not db_path.exists():
        parser.error('%s is missing; run build_wakfu_db.py first' % db_path)

    counts = build(db_path, raw_dir)
    print('filled the sublimation tables of %s' % db_path)
    for name, count in sorted(counts.items()):
        print('   %-44s %6d' % (name, count))
    return 0


if __name__ == '__main__':
    sys.exit(main())
