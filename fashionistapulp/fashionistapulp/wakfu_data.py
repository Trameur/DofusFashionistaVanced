# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Whether the generated Wakfu files, which git does not hold, are there and of this code's shape."""

import contextlib
import importlib
import os
import sqlite3
from pathlib import Path

from .fashionista_config import get_items_db_path
from .wakfu_db import create_tables

#: Tables the steps of update_data_wakfu.py fill beside those of wakfu_db.SCHEMA
FILLED_TABLES = (
    'item_craft_jobs', 'item_descriptions', 'item_flags', 'item_names',
    'item_recipe_ingredient_names', 'item_recipes', 'item_types', 'items', 'job_names',
    'max_stat_to_equip', 'min_stat_to_equip', 'set_names', 'sets', 'stats', 'stats_of_item',
    'sublimation_craft_jobs', 'sublimation_descriptions', 'sublimation_ingredient_names',
    'sublimation_names', 'sublimation_recipes', 'sublimations')
#: Tables of wakfu_db.SCHEMA the game data leaves empty
EMPTY_TABLES = ('max_level_to_equip', 'min_level_to_equip')
BLOCK_NAMES = ('DATA_VERSION', 'STATES', 'SUBLIMATIONS', 'GEAR_STATES', 'ITEM_SHARES',
               'PASSIVES', 'SPELL_CASTS', 'SPELL_COSTS', 'GAUGES')


def _columns(connection):
    tables = [name for name, in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {table: {row[1] for row in connection.execute('PRAGMA table_info("%s")' % table)}
            for table in tables}


def _expected():
    with contextlib.closing(sqlite3.connect(':memory:')) as connection:
        create_tables(connection)
        return _columns(connection)


def read_database(path):
    """(data version, problems) of an items_wakfu.db, opened read only."""
    if not os.path.isfile(path):
        return None, ['items_wakfu.db is missing']
    found = []
    version = None
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    try:
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as connection:
            held = _columns(connection)
            expected = _expected()
            for table, columns in sorted(expected.items()):
                missing = sorted(columns - held.get(table, set()))
                if table in held and missing:
                    found.append('table %s has no column %s' % (table, ', '.join(missing)))
            for table in sorted(set(expected) | set(FILLED_TABLES)):
                if table not in held:
                    found.append('table %s is missing' % table)
                elif (connection.execute('SELECT 1 FROM "%s" LIMIT 1' % table).fetchone() is None
                      and table not in EMPTY_TABLES):
                    found.append('table %s is empty' % table)
            if 'data_version' in held:
                row = connection.execute('SELECT version FROM data_version').fetchone()
                version = row[0] if row else None
    except sqlite3.Error as error:
        found.append('items_wakfu.db cannot be read: %s' % error)
    return version, found


def problems(path=None):
    """What stops this code from serving Wakfu, one line each; empty when it can."""
    version, found = read_database(path or get_items_db_path('wakfu'))
    try:
        block = importlib.import_module('.wakfu_special_items', __package__)
    except Exception as error:
        return found + ['wakfu_special_items.py cannot be read: %s' % type(error).__name__]
    missing = [name for name in BLOCK_NAMES if not getattr(block, name, None)]
    if missing:
        found.append('wakfu_special_items.py has no %s' % ', '.join(missing))
    elif version and block.DATA_VERSION != version:
        found.append('wakfu_special_items.py is of version %s and items_wakfu.db of %s'
                     % (block.DATA_VERSION, version))
    return found
