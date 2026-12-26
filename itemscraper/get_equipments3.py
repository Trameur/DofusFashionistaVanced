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
import json
import pickle
import os
import re
import sys
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

current_directory = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_directory)
sys.path.append(project_root)
sys.path.insert(0, current_directory)
from max_effects import load_cap_stats, max_caps  # noqa: E402
from untranslated_tag import clean_display_name  # noqa: E402

_parser = argparse.ArgumentParser(description="Build SQLite dump from transformed equipment JSON")
_parser.add_argument("--dump-output", default=None, help="Output path for the dump file (default: item_db_dumped.dump)")
_parser.add_argument("--input-dir", default=None, help="Directory containing transformed_equipment.json and transformed_sets.json (default: script directory)")
_parser.add_argument("--raw-dir", default=None, help="Client extraction holding characteristics.json, which names the characteristics a Max. effect caps")
_parser.add_argument("--touch-counts", type=Path, help="Previous row counts for the two later Touch stores")
_args = _parser.parse_args()
CAP_STAT_BY_ID, CAP_KEYWORD_BY_ID = load_cap_stats(_args.raw_dir)

_default_dump = os.path.join(current_directory, '..', 'fashionistapulp', 'fashionistapulp', 'item_db_dumped.dump')
dump_output_path = _args.dump_output if _args.dump_output else _default_dump
input_dir = os.path.abspath(_args.input_dir) if _args.input_dir else current_directory

from fashionistapulp.fashionistapulp.dofus_constants import (
    EXTRA_TYPE_NAMES,
    SETS_EQUIPPED_LIMIT_FROM_ID,
    STAT_NAME_TO_KEY,
    STAT_ORDER,
    TYPE_NAME_TO_SLOT
)

SETS_EQUIPPED_ID = {limit + 1: condition_id
                    for condition_id, limit in SETS_EQUIPPED_LIMIT_FROM_ID.items()}
#current_directory = os.path.dirname(__file__)

LANGUAGES = ['en', 'fr', 'es', 'pt', 'de']

# Mounts and equipment share ankama_ids, and one ankama_id can cover several
# items (same id, different conditions), so both get an offset.
MOUNT_ID_OFFSET = 1000000
DUPLICATE_ID_OFFSET = 100000000

ankama_id_counter = {}

def get_item_id(item):
    """Get the database ID for an item, accounting for mount and duplicate offsets"""
    ankama_id = item['ankama_id']
    
    # Track duplicates
    if ankama_id not in ankama_id_counter:
        ankama_id_counter[ankama_id] = 0
    else:
        ankama_id_counter[ankama_id] += 1
    
    # Calculate ID
    if item.get('ankama_type') == 'mounts':
        new_id = MOUNT_ID_OFFSET + ankama_id
        if ankama_id_counter[ankama_id] > 0:
            new_id += DUPLICATE_ID_OFFSET * ankama_id_counter[ankama_id]
    else:
        new_id = ankama_id
        if ankama_id_counter[ankama_id] > 0:
            new_id += DUPLICATE_ID_OFFSET * ankama_id_counter[ankama_id]
    
    return new_id

WEAPON_TYPES = {
    'Hammer': 'hammer',
    'Axe': 'axe',
    'Shovel': 'shovel',
    'Staff': 'staff',
    'Sword': 'sword',
    'Dagger': 'dagger',
    'Bow': 'bow',
    'Wand': 'wand',
    'Pickaxe': 'pickaxe',
    'Scythe': 'scythe',
    'Lance': 'lance',
    # Retro-only, kept last: the dumps store weapon_weapontype by list position.
    'Crossbow': 'crossbow',
    'Magic Weapon': 'magic_weapon',
}

STAT_NAME_TO_KEY_LOCAL = {
    'Power': 'pow',
    'Damage': 'dam',
    'Heals': 'heals',
    'AP': 'ap',
    'MP': 'mp',
    'Critical Hits': 'ch',
    'Agility': 'agi',
    'Strength': 'str',
    'Neutral Damage': 'neutdam',
    'Earth Damage': 'earthdam',
    'Intelligence': 'int',
    'Fire Damage': 'firedam',
    'Air Damage': 'airdam',
    'Chance': 'cha',
    'Water Damage': 'waterdam',
    'Vitality': 'vit',
    'Initiative': 'init',
    'Summon': 'summon',
    'Range': 'range',
    'Wisdom': 'wis',
    'Neutral Resist': 'neutres',
    'Water Resist': 'waterres',
    'Air Resist': 'airres',
    'Fire Resist': 'fireres',
    'Earth Resist': 'earthres',
    '% Neutral Resist': 'neutresper',
    '% Air Resist': 'airresper',
    '% Fire Resist': 'fireresper',
    '% Water Resist': 'waterresper',
    '% Earth Resist': 'earthresper',
    'Neutral Resist in PVP': 'pvpneutres',
    'Water Resist in PVP': 'pvpwaterres',
    'Air Resist in PVP': 'pvpairres',
    'Fire Resist in PVP': 'pvpfireres',
    'Earth Resist in PVP': 'pvpearthres',
    '% Neutral Resist in PVP': 'pvpneutresper',
    '% Air Resist in PVP': 'pvpairresper',
    '% Fire Resist in PVP': 'pvpfireresper',
    '% Water Resist in PVP': 'pvpwaterresper',
    '% Earth Resist in PVP': 'pvpearthresper',
    'Prospecting': 'pp',
    'Pods': 'pod',
    'AP Reduction': 'apred',
    'MP Reduction': 'mpred',
    'Lock': 'lock',
    'Dodge': 'dodge',
    'Reflects': 'ref',
    'Pushback Damage': 'pshdam',
    'Trap Damage': 'trapdam',
    '% Trap Damage': 'trapdamper',
    'Critical Resist': 'crires',
    'Pushback Resist': 'pshres',
    'MP Loss Resist': 'mpres',
    'AP Loss Resist': 'apres',
    'Critical Damage': 'cridam',
    'Critical Failure': 'cf',
    '% Melee Damage': 'permedam',
    '% Ranged Damage': 'perrandam',
    '% Weapon Damage': 'perweadam',
    '% Spell Damage': 'perspedam',
    '% Melee Resist': 'respermee',
    '% Ranged Resist': 'resperran',
    'HP': 'hp',
    '% Weapon Resist': 'resperwea'
}

def escape_single_quotes(s):
    return s.replace("'", "''")

def best_roll(first, second):
    # The larger end is the best roll on a bonus and on a malus alike: -1 beats
    # -100. The scrapers do not agree on which end comes first.
    return max(v for v in (first, second) if v is not None)


def table_counts(db):
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    return {name: db.execute('SELECT COUNT(*) FROM "%s"' % name.replace('"', '""')).fetchone()[0]
            for (name,) in tables}


def previous_catalogue(path):
    aliases = []
    match = re.fullmatch(r'item_db_dumped(_beta|_dofus2)?\.dump', path.name)
    if match:
        database = path.with_name('items%s.db' % (match.group(1) or ''))
        if database.is_file():
            with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as old:
                if old.execute("SELECT 1 FROM sqlite_master WHERE name='legacy_item_ids'").fetchone():
                    aliases.extend(old.execute('SELECT old_id, item FROM legacy_item_ids ORDER BY old_id'))
    if not path.is_file():
        return {}, aliases
    with closing(sqlite3.connect(':memory:')) as old:
        old.executescript(path.read_text(encoding='utf-8'))
        counts = table_counts(old)
        # The Touch pet step restores its own aliases after creating the variants.
        if path.stem not in ('item_db_dumped_touch', 'item_db_dumped_touchbeta') and 'legacy_item_ids' in counts:
            aliases.extend(old.execute('SELECT old_id, item FROM legacy_item_ids ORDER BY old_id'))
    return counts, aliases


@contextmanager
def checked_dump(path, previous):
    temp = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False)
    try:
        with temp:
            yield temp
        with closing(sqlite3.connect(':memory:')) as check:
            check.executescript(Path(temp.name).read_text(encoding='utf-8'))
            counts = table_counts(check)
            # Later steps add their own tables. These two equipment tables are optional.
            for table in counts.keys() | {'item_class_conditions', 'forgeable_items'}:
                before, after = previous.get(table, 0), counts.get(table, 0)
                if after * 10 < before * 9:
                    raise ValueError(f"warning: {path}: {table} fell from {before} rows to {after}")
        os.replace(temp.name, path)
    finally:
        if os.path.exists(temp.name):
            os.remove(temp.name)


# Read the original JSON file
with open(os.path.join(input_dir, 'transformed_equipment.json'), 'r', encoding='utf-8') as f:
    original_data = json.load(f)

with open(os.path.join(input_dir, 'transformed_sets.json'), 'r', encoding='utf-8') as f:
    original_sets = json.load(f)

dump_path = Path(dump_output_path).absolute()
for kind, records in (('item', original_data), ('set', original_sets)):
    source = 'transformed_equipment.json' if kind == 'item' else 'transformed_sets.json'
    for record in records:
        name = record.get('name_en')
        if (kind == 'set' and dump_path.name == 'item_db_dumped_dofus2.dump'
                and record.get('ankama_id') == 934 and name == ''):
            continue
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"warning: {source}: missing name_en for {kind} {record.get('ankama_id')}")

previous_counts, previous_aliases = previous_catalogue(dump_path)
if dump_path.stem in ('item_db_dumped_touch', 'item_db_dumped_touchbeta'):
    deferred = {table: previous_counts.pop(table, 0) for table in ('legacy_item_ids', 'extra_lines')}
    if _args.touch_counts:
        _args.touch_counts.write_text(json.dumps(deferred), encoding='utf-8')
with checked_dump(dump_path, previous_counts) as f:
    # Write initial SQL commands
    f.write("PRAGMA foreign_keys=OFF;\nBEGIN TRANSACTION;\nCREATE TABLE item_types\n             (id INTEGER PRIMARY KEY AUTOINCREMENT, name text);\n")

    # Write item_types INSERT commands, a version-only type when the version has one
    worn_types = {item.get('w_type') for item in original_data}
    for index, item in enumerate(TYPE_NAME_TO_SLOT, start=1):
        if item in EXTRA_TYPE_NAMES and item not in worn_types:
            continue
        f.write(f"INSERT INTO item_types VALUES ({index},'{item}');\n")

    # Write CREATE TABLE for stats
    f.write("CREATE TABLE stats\n             (id INTEGER PRIMARY KEY AUTOINCREMENT, name text,\n             key text);\n")

    # Write stats INSERT commands
    for index, item in enumerate(STAT_NAME_TO_KEY_LOCAL, start=1):
        f.write(f"INSERT INTO stats VALUES({index},'{item}','{STAT_NAME_TO_KEY_LOCAL[item]}');\n")

    # Write CREATE TABLE for stats_of_items
    #f.write("CREATE TABLE stats_of_items\n             (item INTEGER, stat INTEGER, value INTEGER,\n             FOREIGN KEY(item) REFERENCES items(id),\n             FOREIGN KEY(stat) REFERENCES stats(id));\n")

    # Write CREATE TABLE for sets
    f.write("""CREATE TABLE "sets" (
	    `id`	INTEGER PRIMARY KEY,
	    `name`	text,
	    `ankama_id`	INTEGER,
	    `dofustouch`	INTEGER
    );\n""")

    #INSERT INTO sets VALUES(1,'Pink Piwi Set',70,NULL);

    for item in original_sets:
        set_id = item['ankama_id']
        f.write(f"INSERT INTO sets VALUES({set_id},'{escape_single_quotes(item['name_en'])}',{item['ankama_id']},NULL);\n")

    # Write CREATE TABLE for items
    f.write("""CREATE TABLE "items" (
        `id` INTEGER PRIMARY KEY,
        `name` text,
        `level` INTEGER,
        `type` INTEGER,
        `item_set` INTEGER,
        `ankama_id` INTEGER,
        `ankama_type` text,
        `removed` INTEGER,
        `dofustouch` INTEGER,
        FOREIGN KEY(`type`) REFERENCES item_types (id),
        FOREIGN KEY(`item_set`) REFERENCES sets (id)
    );\n""")

    #INSERT INTO items VALUES(6854,'Leurnettes',12,1,NULL,340,'equipment',0,1);
    
    # Dictionary to store item_id for each item (to reuse when writing stats)
    item_to_id = {}
    
    for item in original_data:
        # Write INSERT command for items
        if item['w_type'] == 'Trophy':
            item['w_type'] = 'Dofus'
            item['is_trophy'] = True
        if item['w_type'] == 'Prysmaradite':
            item['w_type'] = 'Dofus'
            item['is_prysmaradite'] = True
        if item['w_type'] == 'Backpack':
            item['w_type'] = 'Cloak'
        _MOUNT_SUBTYPES = ('Petsmount', 'Dragoturkey', 'Seemyool', 'Rhineetle',
                           'Dragodinde', 'Muldo', 'Volkorne', 'Mount')
        if any(t in item.get('w_type', '') for t in _MOUNT_SUBTYPES):
            item['w_type'] = 'Pet'

        if item['w_type'] not in TYPE_NAME_TO_SLOT and item['w_type'] != '':
            item['weapon_type'] = item['w_type']
            item['w_type'] = 'Weapon'
        
        if item['w_type'] == '':
            item['w_type'] = 'Dofus'

        set_id = None
        
        for set_item in original_sets:
            if item['ankama_type'] != 'mounts' and item['ankama_id'] in set_item['equipment_ids']:
                set_id = set_item['ankama_id']  # Using the set's ankama_id
                break

        # Use 'NULL' if set_id is None, otherwise use the set_id
        set_id_or_null = 'NULL' if set_id is None else set_id
        # Use ankama_id as the primary key (id), with offset for mounts
        item_id = get_item_id(item)
        # Store the item_id for later use in stats
        item_to_id[id(item)] = item_id
        f.write(f"INSERT INTO items VALUES({item_id},'{escape_single_quotes(item['name_en'])}',{item['level']},{list(TYPE_NAME_TO_SLOT.values()).index(item['w_type'].lower()) + 1},{set_id_or_null},{item['ankama_id']},'{item['ankama_type']}',NULL,NULL);\n")

    # Write CREATE TABLE for stats_of_items
    # value is the best roll, the higher end on a bonus and the end nearest zero
    # on a malus; min_value/max_value are the two ends of the range, NULL when
    # the item has a single fixed value.
    f.write("""CREATE TABLE stats_of_item
            (item INTEGER, stat INTEGER, value INTEGER,
            min_value INTEGER, max_value INTEGER,
            FOREIGN KEY(item) REFERENCES items(id),
            FOREIGN KEY(stat) REFERENCES stats(id));\n""")

    # Track skipped stats
    skipped_stats = []
    # Write INSERT commands for stats_of_items
    for item in original_data:
        # Reuse the item_id that was calculated during item insertion
        item_id = item_to_id[id(item)]
        for stat in item['stats']:
            if stat[2] not in STAT_NAME_TO_KEY_LOCAL:
                if stat[2] not in skipped_stats:
                    print(f"Skipping {stat[2]}")
                    skipped_stats.append(stat[2])
                continue
            stat_value = best_roll(stat[0], stat[1])
            if stat[0] is not None and stat[1] is not None and stat[0] != stat[1]:
                low, high = min(stat[0], stat[1]), max(stat[0], stat[1])
            else:
                low = high = 'NULL'
            f.write(f"INSERT INTO stats_of_item VALUES({item_id},{list(STAT_NAME_TO_KEY_LOCAL).index(stat[2]) + 1},{stat_value},{low},{high});\n")

    # Write CREATE TABLE for set_bonus
    f.write("""CREATE TABLE set_bonus
             (item_set INTEGER, num_pieces_used INTEGER, stat INTEGER, value INTEGER,
              FOREIGN KEY(item_set) REFERENCES sets(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")
    
    # Write INSERT commands for set_bonus
    for set_data in original_sets:
        set_id = set_data['ankama_id']
        if 'stats_list' in set_data:
            for effect_data in set_data['stats_list']:
                effect_key = int(effect_data['effect_key'])  # Number of pieces used
                for bonus in effect_data['effects']:
                    if bonus[2] not in STAT_NAME_TO_KEY_LOCAL:
                        if bonus[2] not in skipped_stats:
                            print(f"Skipping {bonus[2]}") # Skip unknown stats, Title, Emote or Pet mostly
                            skipped_stats.append(bonus[2])
                        continue
                    f.write(f"INSERT INTO set_bonus VALUES({set_id},{effect_key},{list(STAT_NAME_TO_KEY_LOCAL).index(bonus[2]) + 1},{bonus[0]});\n")

    # Write CREATE TABLE for set_max_caps
    f.write("""CREATE TABLE set_max_caps
             (item_set INTEGER, num_pieces_used INTEGER, stat INTEGER, max_value INTEGER,
              FOREIGN KEY(item_set) REFERENCES sets(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")

    for set_data in original_sets:
        set_id = set_data['ankama_id']
        if 'stats_list' in set_data:
            for effect_data in set_data['stats_list']:
                effect_key = int(effect_data['effect_key'])
                for mapped, max_value in max_caps(effect_data['effects'], CAP_STAT_BY_ID, CAP_KEYWORD_BY_ID):
                    stat_index = list(STAT_NAME_TO_KEY_LOCAL).index(mapped) + 1
                    f.write(f"INSERT INTO set_max_caps VALUES({set_id},{effect_key},{stat_index},{max_value});\n")

    f.write("""CREATE TABLE item_max_caps
             (item INTEGER, stat INTEGER, max_value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        for mapped, max_value in max_caps(item['stats'], CAP_STAT_BY_ID, CAP_KEYWORD_BY_ID):
            stat_index = list(STAT_NAME_TO_KEY_LOCAL).index(mapped) + 1
            f.write(f"INSERT INTO item_max_caps VALUES({item_id},{stat_index},{max_value});\n")

    f.write("""CREATE TABLE set_extra_lines
             (item_set INTEGER, num_pieces_used INTEGER, line text, language text,
              FOREIGN KEY(item_set) REFERENCES sets(id));\n""")

    for set_data in original_sets:
        for effect_data in set_data.get('stats_list') or []:
            effect_key = int(effect_data['effect_key'])
            for lang in LANGUAGES:
                description = effect_data.get(f'special_spell_{lang}')
                if description:
                    lines = [clean_display_name(line) for line in description.split('\n')]
                    hex_data = pickle.dumps(lines).hex()
                    f.write(f"INSERT INTO set_extra_lines VALUES({set_data['ankama_id']},{effect_key},X'{hex_data}','{lang}');\n")

    # Write CREATE TABLE for min_stat_to_equip
    f.write("""CREATE TABLE min_stat_to_equip
             (item INTEGER, stat INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")
    
    # Write INSERT commands for min_stat_to_equip
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'conditions' in item:
            for condition_string in item['conditions']:
                parts = condition_string.split(' ')  # Split the string by spaces
                if len(parts) > 3:  # Some stat names have multiple words like "Alignment Level > 20"
                    joined_name = " ".join(parts[:-2])
                    parts = [joined_name, parts[-2], parts[-1]]
                if len(parts) == 3 and parts[0] in STAT_NAME_TO_KEY_LOCAL:
                    stat_name = parts[0]  # The stat name, e.g., "Strength"
                    operator = parts[1]  # The operator, e.g., ">"
                    stat_value = parts[2]  # The value, e.g., "34"
                    stat_index = list(STAT_NAME_TO_KEY_LOCAL).index(stat_name) + 1
                    if operator == '>':
                        f.write(f"INSERT INTO min_stat_to_equip VALUES({item_id},{stat_index},{int(stat_value)+1});\n")
                    elif operator == '=':
                        f.write(f"INSERT INTO min_stat_to_equip VALUES({item_id},{stat_index},{int(stat_value)});\n")

    # Write CREATE TABLE for max_stat_to_equip
    f.write("""CREATE TABLE max_stat_to_equip
             (item INTEGER, stat INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")
    
    # Write INSERT commands for max_stat_to_equip
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'conditions' in item:
            for condition_string in item['conditions']:
                parts = condition_string.split(' ')  # Split the string by spaces
                if len(parts) == 3 and parts[0] in STAT_NAME_TO_KEY_LOCAL:
                    stat_name = parts[0]  # The stat name, e.g., "Strength"
                    operator = parts[1]
                    stat_value = parts[2]  # The value, e.g., "34"
                    stat_index = list(STAT_NAME_TO_KEY_LOCAL).index(stat_name) + 1
                    if operator == '<':
                        f.write(f"INSERT INTO max_stat_to_equip VALUES({item_id},{stat_index},{int(stat_value)-1});\n")
                    elif operator == '=':
                        f.write(f"INSERT INTO max_stat_to_equip VALUES({item_id},{stat_index},{int(stat_value)});\n")

    # An item the game lets you wear when EITHER gate holds, "MP < 6 | AP < 12".
    # The two tables above can only AND, so such a condition used to be dropped
    # and the item went unconstrained; branch groups them for the solver.
    f.write("""CREATE TABLE item_or_conditions
             (item INTEGER, branch INTEGER, stat INTEGER, is_max INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id));\n""")

    def _gates(text):
        parts = text.split()
        if len(parts) > 3:
            parts = [" ".join(parts[:-2]), parts[-2], parts[-1]]
        if len(parts) != 3 or parts[0] not in STAT_NAME_TO_KEY_LOCAL:
            return None
        stat_index = list(STAT_NAME_TO_KEY_LOCAL).index(parts[0]) + 1
        if parts[1] == '<':
            return [(stat_index, 1, int(parts[2]) - 1)]
        if parts[1] == '>':
            return [(stat_index, 0, int(parts[2]) + 1)]
        if parts[1] == '=':
            return [(stat_index, bound, int(parts[2])) for bound in (0, 1)]
        return None

    for item in original_data:
        item_id = item_to_id[id(item)]
        for condition_string in item.get('conditions', []):
            if '|' not in condition_string:
                continue
            branches = []
            for branch in condition_string.split('|'):
                groups = [_gates(text) for text in branch.split('&')]
                if None in groups:
                    print(f"warning: unsupported alternative for item {item_id}: {condition_string}")
                    branches = []
                    break
                branches.append([gate for group in groups for gate in group])
            for number, gates in enumerate(branches):
                for stat_index, is_max, value in gates:
                    f.write(f"INSERT INTO item_or_conditions VALUES({item_id},{number},{stat_index},{is_max},{value});\n")

    # An item whose branches used to ship as one row each keeps those rows'
    # ids pointing at it, so a build saved before the change still finds every
    # piece it stored. The old numbering was ankama_id + 100000000 * n.
    f.write("""CREATE TABLE legacy_item_ids
             (old_id INTEGER PRIMARY KEY, item INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    physical_ids = set(item_to_id.values())
    aliases = {}

    def add_alias(old_id, target):
        if old_id in physical_ids:
            raise ValueError(f"warning: legacy item id {old_id} for {target} conflicts with an item row")
        if old_id in aliases and aliases[old_id] != target:
            raise ValueError(f"warning: conflicting targets for legacy item id {old_id}: {aliases[old_id]} and {target}")
        aliases[old_id] = target

    for item in original_data:
        branch_count = item.get('or_branch_count') or 0
        if branch_count < 2:
            continue
        item_id = item_to_id[id(item)]
        for number in range(1, branch_count):
            old_id = item['ankama_id'] + DUPLICATE_ID_OFFSET * number
            if old_id != item_id:
                add_alias(old_id, item_id)
    for old_id, target in previous_aliases:
        if target in physical_ids or old_id in aliases or old_id in physical_ids:
            add_alias(old_id, target)
    for old_id, item_id in aliases.items():
        f.write(f"INSERT OR IGNORE INTO legacy_item_ids VALUES({old_id},{item_id});\n")

    # Write CREATE TABLE for min_rank_to_equip
    f.write("""CREATE TABLE min_rank_to_equip
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    f.write("""CREATE TABLE min_align_level_to_equip
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    f.write("""CREATE TABLE min_prof_level_to_equip
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    f.write("""CREATE TABLE weapon_is_onehanded
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    f.write("""CREATE TABLE weapon_crit_hits
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'crit_chance' in item:
            f.write(f"INSERT INTO weapon_crit_hits VALUES({item_id},{item['crit_chance']});\n")

    f.write("""CREATE TABLE weapon_crit_bonus
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'crit_bonus' in item:
            f.write(f"INSERT INTO weapon_crit_bonus VALUES({item_id},{item['crit_bonus']});\n")

    f.write("""CREATE TABLE weapon_ap
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'ap' in item:
            f.write(f"INSERT INTO weapon_ap VALUES({item_id},{item['ap']});\n")

    f.write("""CREATE TABLE weapon_uses_per_turn
             (item INTEGER, value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")

    # How many swings the turn allows. Retro never limited a weapon and writes
    # no row at all.
    for item in original_data:
        item_id = item_to_id[id(item)]
        if item.get('uses_per_turn'):
            f.write(f"INSERT INTO weapon_uses_per_turn VALUES({item_id},{item['uses_per_turn']});\n")

    f.write("""CREATE TABLE weapon_range
             (item INTEGER, min_value INTEGER, max_value INTEGER,
              FOREIGN KEY(item) REFERENCES items(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        lowest, farthest = item.get('range') or (None, None)
        if lowest is not None and farthest is not None:
            f.write(f"INSERT INTO weapon_range VALUES({item_id},{lowest},{farthest});\n")

    f.write("""CREATE TABLE weapontype
             (id INTEGER PRIMARY KEY AUTOINCREMENT, name text, key text);\n""")
    
    for index, item in enumerate(WEAPON_TYPES, start=1):
        f.write(f"INSERT INTO weapontype VALUES({index},'{item}','{WEAPON_TYPES[item]}');\n")

    f.write("""CREATE TABLE weapon_weapontype
             (item INTEGER, weapontype INTEGER,
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(weapontype) REFERENCES weapontype(id));\n""")
    
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'weapon_type' in item:
            if item['weapon_type'] in WEAPON_TYPES:
                f.write(f"INSERT INTO weapon_weapontype VALUES({item_id},{list(WEAPON_TYPES).index(item['weapon_type']) + 1});\n")

    f.write("""CREATE TABLE weapon_hits
             (item INTEGER, hit INTEGER, min_value INTEGER, max_value INTEGER, steals INTEGER,
              heals INTEGER, element text,
              FOREIGN KEY(item) REFERENCES items(id));\n""")
    
    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'stats' in item:
            i = 0
            for stat in item['stats']:
                # Extract values and description
                min_value, max_value, description = stat

                if max_value is None:
                    max_value = min_value

                # Hit lines come parenthesized, "(Fire heals)"; the dofus2 source
                # double-wraps them, and legacy lines read "Fire Steal".
                normalized_description = description.strip()
                is_parenthesized_hit = (
                    normalized_description.startswith("(")
                    and normalized_description.endswith(")")
                )
                # Strip every surrounding parenthesis layer (single or double).
                while (normalized_description.startswith("(")
                       and normalized_description.endswith(")")):
                    normalized_description = normalized_description[1:-1].strip()

                parts = normalized_description.lower().split()
                # Retro and Touch write the weapon heal with no element, modern
                # types it "Fire heals". Intelligence scales it in every version,
                # so it is stored as fire either way.
                if is_parenthesized_hit and parts == ['heals']:
                    f.write(f"INSERT INTO weapon_hits VALUES({item_id},{i},{min_value},{max_value},0,1,'fire');\n")
                    i += 1
                    continue
                # "Best Element" arrives as two words; the element set uses "best-element".
                if len(parts) >= 2 and parts[0] == 'best' and parts[1] == 'element':
                    parts = ['best-element'] + parts[2:]
                if len(parts) >= 2:
                    element = parts[0]
                    damage_type = parts[1]

                    if element in {'neutral', 'earth', 'fire', 'water', 'air', 'best-element'} and damage_type in {'damage', 'steal', 'steals', 'heal', 'heals', 'healing'}:
                        # Unparenthesized "Fire Damage" is a stat, not a hit line.
                        if not is_parenthesized_hit and damage_type == 'damage':
                            continue

                        steals = 0
                        heals = 0

                        if damage_type in {'steal', 'steals'}:
                            steals = 1
                        elif damage_type in {'heal', 'heals', 'healing'}:
                            heals = 1

                        if element == 'neutral':
                            element = 'neut'
                        elif element == 'best-element':
                            element = 'best'

                        f.write(f"INSERT INTO weapon_hits VALUES({item_id},{i},{min_value},{max_value},{steals},{heals},'{element}');\n")

                        i += 1

                    elif is_parenthesized_hit and parts:
                        special_element = None
                        if parts[0] == 'attracts':
                            special_element = 'attracts'
                        elif parts[0] in {'pushes', 'push'}:
                            special_element = 'pushes'
                        elif parts[0] == 'advances':
                            special_element = 'advances'
                        elif parts[0] == 'steals' and len(parts) >= 2 and parts[1] == 'mp':
                            special_element = 'steals_mp'
                        elif parts[0] == 'removes' and len(parts) >= 2 and parts[1] == 'ap':
                            special_element = 'removes_ap'
                        elif parts[0] == 'removes' and len(parts) >= 2 and parts[1] == 'mp':
                            special_element = 'removes_mp'
                        if special_element:
                            f.write(f"INSERT INTO weapon_hits VALUES({item_id},{i},{min_value},{max_value},0,0,'{special_element}');\n")
                            i += 1

    f.write("""CREATE TABLE item_flags (item INTEGER, flag TEXT, FOREIGN KEY(item) REFERENCES items(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'stats' in item:
            for stat in item['stats']:
                min_value, max_value, description = stat
                if min_value is None and max_value is None:
                    desc = clean_display_name(str(description).strip())
                    if not (desc.startswith('(') and desc.endswith(')')):
                        f.write(f"INSERT INTO item_flags VALUES({item_id}, '{escape_single_quotes(desc)}');\n")

    # Trophies share the Dofus slot and internal type, so only this flag tells
    # them apart once w_type has been overwritten to 'Dofus'.
    for item in original_data:
        if item.get('is_trophy'):
            item_id = item_to_id[id(item)]
            f.write(f"INSERT INTO item_flags VALUES({item_id}, 'Trophy');\n")

    # The classes allowed to wear a piece, for the pieces the game restricts
    if any(item.get('classes') for item in original_data):
        f.write("""CREATE TABLE item_class_conditions (item INTEGER, class text, FOREIGN KEY(item) REFERENCES items(id));\n""")
        for item in original_data:
            item_id = item_to_id[id(item)]
            for char_class in item.get('classes') or ():
                f.write(f"INSERT INTO item_class_conditions VALUES({item_id}, '{escape_single_quotes(char_class)}');\n")

    # The equip criteria as the game writes them, and what the solver reads from them
    f.write("""CREATE TABLE item_criteria (item INTEGER, criteria text, FOREIGN KEY(item) REFERENCES items(id));\n""")
    f.write("""CREATE TABLE max_level_to_equip (item INTEGER, value INTEGER, FOREIGN KEY(item) REFERENCES items(id));\n""")
    f.write("""CREATE TABLE unusable_items (item INTEGER, FOREIGN KEY(item) REFERENCES items(id));\n""")
    f.write("""CREATE TABLE items_not_worn_together (item INTEGER, other INTEGER, FOREIGN KEY(item) REFERENCES items(id), FOREIGN KEY(other) REFERENCES items(id));\n""")
    f.write("""CREATE TABLE item_sex_conditions (item INTEGER, sex INTEGER, FOREIGN KEY(item) REFERENCES items(id));\n""")
    f.write("""CREATE TABLE item_name_conditions (item INTEGER, name text, FOREIGN KEY(item) REFERENCES items(id));\n""")
    ids_by_ankama_id = {}
    for item in original_data:
        if item.get('ankama_type') != 'mounts':
            ids_by_ankama_id.setdefault(item['ankama_id'], []).append(item_to_id[id(item)])
    for item in original_data:
        item_id = item_to_id[id(item)]
        if item.get('criteria'):
            f.write(f"INSERT INTO item_criteria VALUES({item_id}, '{escape_single_quotes(item['criteria'])}');\n")
        if item.get('max_level') is not None:
            f.write(f"INSERT INTO max_level_to_equip VALUES({item_id}, {int(item['max_level'])});\n")
        if item.get('unusable'):
            f.write(f"INSERT INTO unusable_items VALUES({item_id});\n")
        for other_ankama_id in item.get('not_worn_with') or ():
            for other_id in ids_by_ankama_id.get(other_ankama_id, ()):
                f.write(f"INSERT INTO items_not_worn_together VALUES({item_id}, {other_id});\n")
        for sex in item.get('sexes') or ():
            f.write(f"INSERT INTO item_sex_conditions VALUES({item_id}, {int(sex)});\n")
        for name in item.get('names') or ():
            f.write(f"INSERT INTO item_name_conditions VALUES({item_id}, '{escape_single_quotes(name)}');\n")

    # Pieces a smithmagic rune can go on
    if any('forgeable' in item for item in original_data):
        f.write("""CREATE TABLE forgeable_items (item INTEGER, FOREIGN KEY(item) REFERENCES items(id));\n""")
        for item in original_data:
            if item.get('forgeable'):
                f.write(f"INSERT INTO forgeable_items VALUES({item_to_id[id(item)]});\n")

    f.write("""CREATE TABLE extra_lines (item INTEGER, line text, language text, FOREIGN KEY(item) REFERENCES items(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        if any(f'special_spell_{lang}' in item for lang in LANGUAGES):
            for lang in LANGUAGES:
                special_spell_key = f'special_spell_{lang}'
                if special_spell_key in item:
                    description = item[special_spell_key]
                    
                    # Split the description into lines and store in a list
                    description_lines = [clean_display_name(line) for line in description.split('\n')]

                    # Serialize the list using pickle
                    pickled_data = pickle.dumps(description_lines)

                    # Convert the pickled data to a hexadecimal string
                    hex_data = pickled_data.hex()

                    f.write(f"INSERT INTO extra_lines VALUES({item_id}, X'{hex_data}', '{lang}');\n")

    f.write("""CREATE TABLE item_names (item INTEGER, language text, name text, FOREIGN KEY(item) REFERENCES items(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        for lang in LANGUAGES:
            if lang == 'en':
                continue
            name_key = f'name_{lang}'
            if item.get(name_key) is not None:
                name = item[name_key]
                f.write(f"INSERT INTO item_names VALUES({item_id}, '{lang}', '{escape_single_quotes(name)}');\n")

    # Every encyclopedia page resolves a localized name with a correlated
    # subquery on (item, language), twice per row: once for the reader and once
    # for the English fallback. Without this the drop-preview query is 10 ms
    # instead of 0.3 ms.
    f.write("""CREATE INDEX IF NOT EXISTS idx_item_names_item ON item_names (item, language);\n""")

    f.write("""CREATE TABLE set_names (item_set INTEGER, language text, name text, FOREIGN KEY(item_set) REFERENCES sets(id));\n""")

    for item in original_sets:
        set_id = item['ankama_id']
        for lang in LANGUAGES:
            if lang == 'en':
                continue
            name_key = f'name_{lang}'
            if item.get(name_key) is not None:
                name = item[name_key]
                f.write(f"INSERT INTO set_names VALUES({set_id}, '{lang}', '{escape_single_quotes(name)}');\n")

    f.write("""CREATE TABLE item_weird_conditions (item INTEGER, condition_id INTEGER, FOREIGN KEY(item) REFERENCES items(id));\n""")

    for item in original_data:
        item_id = item_to_id[id(item)]
        if 'conditions' in item:
            _conds = item["conditions"]
            _cond_text = _conds if isinstance(_conds, str) else ' '.join(str(c) for c in _conds)
            # light_set: "Set bonus < 3" -> id 1 (cap 2); the stricter
            # "Set bonus < 2" -> id 3 (cap 1). See LIGHT_SET_LIMIT_FROM_ID.
            if 'Set bonus < 2' in _cond_text:
                f.write(f"INSERT INTO item_weird_conditions VALUES({item_id}, 3);\n")
            elif 'Set bonus <' in _cond_text:
                f.write(f"INSERT INTO item_weird_conditions VALUES({item_id}, 1);\n")
            for bound in re.findall(r'Sets equipped < (\d+)', _cond_text):
                f.write(f"INSERT INTO item_weird_conditions VALUES({item_id}, {SETS_EQUIPPED_ID[int(bound)]});\n")
        if 'is_prysmaradite' in item:
            if item['is_prysmaradite']:
                f.write(f"INSERT INTO item_weird_conditions VALUES({item_id}, 2);\n")

    f.write("""COMMIT;\n""")
    
