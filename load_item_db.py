#!/usr/bin/env python

# Copyright (C) 2020 The Dofus Fashionista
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

import argparse
import os
import platform
import sqlite3
import sys
import importlib
import time
from contextlib import closing
from data_file_ops import replace_file

try:
    fashionista_config = importlib.import_module('fashionistapulp.fashionista_config')
except ModuleNotFoundError:
    fashionista_config = importlib.import_module('fashionistapulp.fashionistapulp.fashionista_config')

try:
    game_versions = importlib.import_module('fashionistapulp.game_versions')
except ModuleNotFoundError:
    game_versions = importlib.import_module(
        'fashionistapulp.fashionistapulp.game_versions')

get_items_db_path = fashionista_config.get_items_db_path
get_items_dump_path = fashionista_config.get_items_dump_path
version_keys = game_versions.version_keys


def _sanitize_dump_sql(sql_script):
    sanitized_lines = []
    for line in sql_script.splitlines():
        if 'sqlite_sequence' in line.lower():
            continue
        sanitized_lines.append(line)
    return '\n'.join(sanitized_lines)

def _build_db_file(target_path, dumped_db_path):
    if platform.system() == 'Windows':
        # Executescript handles semicolons in SQL strings correctly.
        with open(dumped_db_path, 'r', encoding='utf-8') as f:
            sql_script = _sanitize_dump_sql(f.read())
        with closing(sqlite3.connect(target_path)) as conn:
            conn.executescript("PRAGMA foreign_keys = OFF;")
            conn.executescript(sql_script)
            conn.commit()
    else:
        # The dump carries its own transaction; a crash only loses the private temp file, so no fsync is needed.
        return_code = os.system(
            '{ echo "PRAGMA synchronous=OFF; PRAGMA journal_mode=MEMORY;"; cat %s; } | sqlite3 %s'
            % (dumped_db_path, target_path))
        if return_code != 0:
            raise RuntimeError('sqlite3 import failed (exit %d)' % return_code)
        os.system('chmod 666 %s' % target_path)


def _replace_db_file(source, destination, timeout=60):
    replace_file(source, destination, timeout)


def main():
    parser = argparse.ArgumentParser(description="Load item dump into SQLite database")
    parser.add_argument("--game-version", default="dofus3",
                        choices=version_keys(include_experimental=True),
                        help="Which version's db/dump pair to build")
    parser.add_argument("--force", action="store_true",
                        help="rebuild even when the database is already current")
    args = parser.parse_args()

    items_db_path = get_items_db_path(args.game_version)
    dumped_db_path = get_items_dump_path(args.game_version)

    # structure.py runs this on import: rebuilding a current database could discard a scraper's write
    if not args.force and os.path.exists(items_db_path):
        try:
            if os.path.getmtime(items_db_path) >= os.path.getmtime(dumped_db_path):
                print("Database %s is newer than its dump, nothing to import"
                      % items_db_path)
                return
        except OSError:
            pass

    # Gunicorn workers can rebuild at once: build aside, then os.replace, so none reads half a database
    tmp_db_path = '%s.tmp.%d' % (items_db_path, os.getpid())
    if os.path.exists(tmp_db_path):
        os.remove(tmp_db_path)

    # Only old temp files: a concurrent rebuild may own a recent one
    import glob
    import time
    for stale in glob.glob('%s.tmp.*' % items_db_path):
        try:
            if time.time() - os.path.getmtime(stale) > 3600:
                os.remove(stale)
        except OSError:
            pass

    print(f"Importing database from {dumped_db_path} to {items_db_path}")
    try:
        _build_db_file(tmp_db_path, dumped_db_path)
        _replace_db_file(tmp_db_path, items_db_path)
        print("Database import completed successfully.")
    except Exception as e:
        print(f"Error during database import: {e}")
        if os.path.exists(tmp_db_path):
            try:
                os.remove(tmp_db_path)
            except OSError:
                pass
        # Callers read the exit code
        sys.exit(1)

    try:
        if platform.system() == 'Windows':
            import stat
            os.chmod(items_db_path, stat.S_IWRITE | stat.S_IREAD)
        print(f"Permissions set on {items_db_path}")
    except Exception as e:
        print(f"Warning: Could not set permissions on database: {e}")

if __name__ == '__main__':
    main()
