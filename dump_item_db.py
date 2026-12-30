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
import subprocess
import sqlite3
import sys

# PYTHONPATH may name the repository root, the package root or both
import importlib

try:
    _config = importlib.import_module('fashionistapulp.fashionista_config')
    _versions = importlib.import_module('fashionistapulp.game_versions')
except ModuleNotFoundError:
    _config = importlib.import_module(
        'fashionistapulp.fashionistapulp.fashionista_config')
    _versions = importlib.import_module(
        'fashionistapulp.fashionistapulp.game_versions')

get_items_db_path = _config.get_items_db_path
get_items_dump_path = _config.get_items_dump_path
version_keys = _versions.version_keys

def main():
    parser = argparse.ArgumentParser(description="Dump an items db to its SQL dump file")
    parser.add_argument("--game-version", default="dofus3",
                        choices=version_keys(include_experimental=True),
                        help="Which version's db/dump pair to use (default dofus3; "
                             "the argument used to be silently ignored)")
    args = parser.parse_args()

    items_db_path = get_items_db_path(args.game_version)
    dump_path = get_items_dump_path(args.game_version)

    # The tracked dump must never be left truncated: write aside, then os.replace
    tmp_dump_path = '%s.tmp.%d' % (dump_path, os.getpid())
    if os.path.exists(tmp_dump_path):
        os.remove(tmp_dump_path)

    try:
        _write_dump(items_db_path, tmp_dump_path)
        os.replace(tmp_dump_path, dump_path)
        print("Database dump completed successfully.")
    except Exception as e:
        print(f"Error during database dump: {e}")
        if os.path.exists(tmp_dump_path):
            try:
                os.remove(tmp_dump_path)
            except OSError:
                pass
        sys.exit(1)


def _iterdump_to(items_db_path, target_path):
    conn = sqlite3.connect(items_db_path)
    try:
        with open(target_path, 'w', encoding='utf-8') as out_file:
            for statement in conn.iterdump():
                out_file.write(statement)
                out_file.write('\n')
    finally:
        conn.close()


def _write_dump(items_db_path, target_path):
    print(f"Dumping database from {items_db_path} to {target_path}")

    # sqlite3 may be missing from PATH
    try:
        with open(target_path, 'w', encoding='utf-8') as f:
            subprocess.run(['sqlite3', items_db_path, '.dump'],
                           stdout=f, stderr=subprocess.PIPE, check=True)
    except (OSError, subprocess.SubprocessError):
        _iterdump_to(items_db_path, target_path)


if __name__ == '__main__':
    main()
