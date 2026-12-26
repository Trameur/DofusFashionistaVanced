#!/usr/bin/env python3
"""Store the drop index in the item database and dump.

Usage (from repo root, after get_monsters.py produced the index):
    python itemscraper/store_drops.py \
        --drops itemscraper/transformed_drops.json --game-version dofus3
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sqlite3  # noqa: E402

from store_item_obtainment import (  # noqa: E402
    _load_db_from_dump, _save_db_to_dump, get_items_db_path)
from untranslated_tag import clean_display_name  # noqa: E402

LANGUAGES = ("en", "fr", "es", "pt", "de")


def _load_drops(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def store_drops(drops_path, game_version="dofus3"):
    drops = _load_drops(drops_path)
    # Monster grades and subareas use the IDs stored in monster_names.
    if not drops:
        raise SystemExit(
            '%s holds no drops at all; refusing to empty item_drops, '
            'resource_drops and monster_names for %s.'
            % (drops_path, game_version))
    items_db_path = get_items_db_path(game_version)
    # Dofus 3 rebuilds its item database from the dump at runtime.
    if game_version == 'dofus3':
        _load_db_from_dump(items_db_path, game_version)
    conn = sqlite3.connect(items_db_path)
    try:
        cursor = conn.cursor()
        # Alternate conditions and pet bonuses give one Ankama ID several internal rows.
        # Touch and Retro reuse Ankama IDs across item types.
        ankama_to_ids = {}
        columns = [row[1] for row in cursor.execute('PRAGMA table_info(items)')]
        query = ("SELECT id, ankama_id FROM items WHERE ankama_id IS NOT NULL"
                 + (" AND ankama_type = 'equipment'"
                    if 'ankama_type' in columns else '')
                 + " ORDER BY id")
        for item_id, ankama_id in cursor.execute(query):
            ankama_to_ids.setdefault(ankama_id, []).append(item_id)
        resource_ankama_ids = set()
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' "
            "AND name = 'item_recipe_ingredient_names'")
        if cursor.fetchone() is not None:
            resource_ankama_ids = {
                row[0] for row in cursor.execute(
                    "SELECT DISTINCT ingredient_ankama_id FROM item_recipe_ingredient_names "
                    "WHERE ingredient_subtype = 'resources'")
            }

        cursor.execute("DROP TABLE IF EXISTS item_drops")
        cursor.execute("DROP TABLE IF EXISTS resource_drops")
        cursor.execute("DROP TABLE IF EXISTS monster_names")
        # conditions stores the raw Ankama criterion. Unconditional drops use NULL.
        cursor.execute(
            "CREATE TABLE item_drops (item INTEGER, monster_ankama_id INTEGER, rate REAL, "
            "conditions TEXT)")
        cursor.execute(
            "CREATE TABLE resource_drops (resource_ankama_id INTEGER, monster_ankama_id INTEGER, "
            "rate REAL, conditions TEXT)")
        cursor.execute(
            "CREATE TABLE monster_names (monster_ankama_id INTEGER, language TEXT, name TEXT)")

        drop_rows = []
        resource_drop_rows = []
        name_rows = []
        seen_monster = set()
        matched_items = 0
        matched_resources = 0
        for object_id_str, monsters in drops.items():
            object_id = int(object_id_str)
            item_ids = ankama_to_ids.get(object_id) or []
            is_resource = object_id in resource_ankama_ids
            if not item_ids and not is_resource:
                continue
            if item_ids:
                matched_items += 1
            if is_resource:
                matched_resources += 1
            for m in monsters:
                mid = m["monster_ankama_id"]
                rate = max(m.get("rates") or [0]) or 0
                conditions = m.get("conditions") or None
                for item_id in item_ids:
                    drop_rows.append((item_id, mid, rate, conditions))
                if is_resource:
                    resource_drop_rows.append((object_id, mid, rate, conditions))
                if mid not in seen_monster:
                    seen_monster.add(mid)
                    names = m.get("names") or {}
                    for lang in LANGUAGES:
                        if names.get(lang):
                            name_rows.append(
                                (mid, lang, clean_display_name(names[lang])))

        cursor.executemany(
            "INSERT INTO item_drops (item, monster_ankama_id, rate, conditions) "
            "VALUES (?, ?, ?, ?)",
            drop_rows)
        cursor.executemany(
            "INSERT INTO resource_drops (resource_ankama_id, monster_ankama_id, rate, conditions) "
            "VALUES (?, ?, ?, ?)",
            resource_drop_rows)
        cursor.executemany(
            "INSERT INTO monster_names (monster_ankama_id, language, name) VALUES (?, ?, ?)",
            name_rows)
        cursor.execute("CREATE INDEX idx_item_drops_item ON item_drops (item)")
        cursor.execute("CREATE INDEX idx_resource_drops_res ON resource_drops (resource_ankama_id)")
        cursor.execute(
            "CREATE INDEX idx_monster_names_id ON monster_names (monster_ankama_id)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_item_names_item ON item_names (item, language)")
        conn.commit()
        print("[%s] item_drops: %d rows / %d items; resource_drops: %d rows / %d resources; "
              "monster_names: %d rows (%d monsters)"
              % (game_version, len(drop_rows), matched_items, len(resource_drop_rows),
                 matched_resources, len(name_rows), len(seen_monster)))
    finally:
        conn.close()

    _save_db_to_dump(get_items_db_path(game_version), game_version)


def main():
    parser = argparse.ArgumentParser(description="Load the item->drops index into items.db")
    parser.add_argument("--drops", default="itemscraper/transformed_drops.json")
    parser.add_argument("--game-version", default="dofus3")
    args = parser.parse_args()
    store_drops(args.drops, args.game_version)


if __name__ == "__main__":
    main()
