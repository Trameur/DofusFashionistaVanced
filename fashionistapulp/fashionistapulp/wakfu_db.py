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

"""SQLite tables for Wakfu client data and encyclopedia records."""

import collections
import json
import math
import re
import struct

ITEM_RARITY_TABLE = 'item_rarity'
STAT_ELEMENT_COUNT_TABLE = 'stat_element_count'
ITEM_TYPE_POSITION_TABLE = 'item_type_position'
ITEM_PICTURE_TABLE = 'item_picture'
ITEM_LEVEL_CAP_TABLE = 'item_level_caps'
ITEM_LEVEL_LINE_TABLE = 'item_level_lines'
SHARD_TABLE = 'shards'
SHARD_NAME_TABLE = 'shard_names'
SHARD_DOUBLE_POSITION_TABLE = 'shard_double_positions'
SHARD_LEVEL_TABLE = 'shard_levels'
SHARD_LINE_TABLE = 'shard_lines'
ITEM_SHARD_SLOT_TABLE = 'item_shard_slots'
EFFECT_GROUP_TABLE = 'effect_groups'
STATE_TABLE = 'states'
ABILITY_TABLE = 'abilities'
ABILITY_CATEGORY_TABLE = 'ability_categories'
PET_TABLE = 'pets'
MOUNT_TABLE = 'mounts'
MONSTER_TABLE = 'monsters'
LOOT_LIST_TABLE = 'loot_lists'

SCHEMA = (
    """CREATE TABLE item_rarity
             (item INTEGER PRIMARY KEY, rarity INTEGER,
              FOREIGN KEY(item) REFERENCES items(id))""",
    """CREATE TABLE stat_element_count
             (item INTEGER, line INTEGER, stat INTEGER, value INTEGER,
              elements INTEGER,
              PRIMARY KEY (item, line),
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id))""",
    """CREATE TABLE item_type_position
             (item_type INTEGER, position TEXT,
              PRIMARY KEY (item_type, position),
              FOREIGN KEY(item_type) REFERENCES item_types(id))""",
    """CREATE TABLE item_type_names
             (item_type INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (item_type, language),
              FOREIGN KEY(item_type) REFERENCES item_types(id))""",
    # gfx is Ankama's shared gfxId, distinct from skin.
    """CREATE TABLE item_picture
             (item INTEGER PRIMARY KEY, gfx INTEGER,
              FOREIGN KEY(item) REFERENCES items(id))""",
    # Companion level caps come from the client field emm.
    """CREATE TABLE item_level_caps
             (item INTEGER PRIMARY KEY, slot TEXT, cap INTEGER,
              FOREIGN KEY(item) REFERENCES items(id))""",
    # line is the index in the dump's lines.
    """CREATE TABLE item_level_lines
             (item INTEGER, line INTEGER, stat INTEGER, base REAL, per_level REAL,
              PRIMARY KEY (item, line),
              FOREIGN KEY(item) REFERENCES items(id),
              FOREIGN KEY(stat) REFERENCES stats(id))""",
    # Client rune colours are red 1, green 2 and blue 3. Action 400 has no stat ID.
    """CREATE TABLE shards
             (id INTEGER PRIMARY KEY, colour INTEGER, action INTEGER, stat INTEGER,
              FOREIGN KEY(stat) REFERENCES stats(id))""",
    """CREATE TABLE shard_names
             (shard INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (shard, language),
              FOREIGN KEY(shard) REFERENCES shards(id))""",
    # Rune bonuses double at the named wakfu_slots position.
    """CREATE TABLE shard_double_positions
             (shard INTEGER, position TEXT,
              PRIMARY KEY (shard, position),
              FOREIGN KEY(shard) REFERENCES shards(id))""",
    # A level L rune holds sum(cost[:L]) shards and requires item_level.
    """CREATE TABLE shard_levels
             (shard INTEGER, level INTEGER, cost INTEGER, item_level INTEGER,
              PRIMARY KEY (shard, level),
              FOREIGN KEY(shard) REFERENCES shards(id))""",
    # min_level and max_level are the inclusive rune tiers for the effect.
    """CREATE TABLE shard_lines
             (shard INTEGER, effect INTEGER, min_level INTEGER, max_level INTEGER,
              base REAL, per_level REAL,
              PRIMARY KEY (shard, effect),
              FOREIGN KEY(shard) REFERENCES shards(id))""",
    """CREATE TABLE item_shard_slots
             (item INTEGER PRIMARY KEY, minimum INTEGER, maximum INTEGER,
              FOREIGN KEY(item) REFERENCES items(id))""",
    # Spell costs and range do not vary with spell level.
    """CREATE TABLE spells
             (id INTEGER PRIMARY KEY, class INTEGER, element TEXT,
              ap INTEGER, mp INTEGER, wp INTEGER, range TEXT)""",
    """CREATE TABLE spell_names
             (spell INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (spell, language),
              FOREIGN KEY(spell) REFERENCES spells(id))""",
    # conditional marks an alternative with ": -" in the text. Alternatives do not stack.
    # critical is NULL when the normal and critical texts do not pair.
    """CREATE TABLE spell_effects
             (spell INTEGER, level INTEGER, position INTEGER, kind TEXT,
              element TEXT, value INTEGER, is_percent INTEGER,
              conditional INTEGER, critical INTEGER,
              PRIMARY KEY (spell, level, position),
              FOREIGN KEY(spell) REFERENCES spells(id))""",
    # wakfu_turn reads the raw normal and critical text.
    # The shown columns include icon labels and level 245 values.
    """CREATE TABLE spell_text
             (spell INTEGER, language TEXT, normal TEXT, critical TEXT,
              shown TEXT, shown_critical TEXT,
              PRIMARY KEY (spell, language),
              FOREIGN KEY(spell) REFERENCES spells(id))""",
    # params is JSON float data. criterion is client condition text or an empty string.
    # container_type is the client name. normal_or_critical selects an item-use outcome.
    # record_order is the client effect table order. display is its visibility flag.
    # target_mask is the first 64-bit target filter value, or 0.
    # triggers encodes seven lists as a JSON array. The three trigger bytes default to 0.
    # chance + chance_per_level * level is a percentage.
    """CREATE TABLE effects
             (id INTEGER PRIMARY KEY, action INTEGER, container_type TEXT,
              container INTEGER, root_container_type TEXT,
              normal_or_critical TEXT, area_shape INTEGER, area_size TEXT,
              params TEXT, criterion TEXT, display INTEGER, record_order INTEGER,
              target_mask INTEGER, triggers TEXT, trigger_side INTEGER,
              trigger_target INTEGER, trigger_caster INTEGER,
              min_level INTEGER, max_level INTEGER,
              chance REAL, chance_per_level REAL)""",
    # An effect with a group ID runs that group's effects in order.
    """CREATE TABLE effect_groups
             (group_id INTEGER, position INTEGER, effect INTEGER,
              PRIMARY KEY (group_id, position),
              FOREIGN KEY(effect) REFERENCES effects(id))""",
    # A state's effects use container_type STATE and its ID as container.
    # For cumulable states, levels add up to max_level.
    """CREATE TABLE states
             (id INTEGER PRIMARY KEY, key TEXT, max_level INTEGER, cumulable INTEGER)""",
    # category is the ability's fixed client category. Its effects use container_type ABILITY.
    """CREATE TABLE abilities
             (id INTEGER PRIMARY KEY, category INTEGER, ddl INTEGER,
              cgi INTEGER,
              FOREIGN KEY(category) REFERENCES ability_categories(id))""",
    # The JSON arrays are independent: unlock_levels lists character levels and ability_ids lists abilities.
    """CREATE TABLE ability_categories
             (id INTEGER PRIMARY KEY, unlock_levels TEXT, ability_ids TEXT)""",
    # The client set table includes unnamed sets and sets without bonuses.
    """CREATE TABLE client_sets
             (id INTEGER PRIMARY KEY, item_count INTEGER)""",
    # item is the client item ID, which can be absent from the equipment table.
    """CREATE TABLE client_set_members
             (item_set INTEGER, position INTEGER, item INTEGER,
              PRIMARY KEY (item_set, position),
              FOREIGN KEY(item_set) REFERENCES client_sets(id))""",
    # Set bonuses start at pieces worn and stack with lower tiers.
    """CREATE TABLE set_bonuses
             (item_set INTEGER, pieces INTEGER, effect INTEGER,
              PRIMARY KEY (item_set, pieces, effect),
              FOREIGN KEY(item_set) REFERENCES client_sets(id),
              FOREIGN KEY(effect) REFERENCES effects(id))""",
    # Spell level values come from the effect parameters.
    # client_spells includes class and monster spells. breed can be 0, -1 or -2 for unowned spells.
    # Range is in cells. Element codes are fire 1, water 2, earth 3, air 4 and none 9.
    """CREATE TABLE client_spells
             (id INTEGER PRIMARY KEY, breed INTEGER, ap REAL, mp REAL, wp REAL,
              range_min REAL, range_max REAL, element INTEGER,
              unlock_level INTEGER, max_level INTEGER)""",
    # The spell's own ordered effect list can omit SPELL rows that still point to it.
    """CREATE TABLE client_spell_effects
             (spell INTEGER, position INTEGER, effect INTEGER,
              PRIMARY KEY (spell, position),
              FOREIGN KEY(spell) REFERENCES client_spells(id),
              FOREIGN KEY(effect) REFERENCES effects(id))""",
    # item can be NULL for a companion without a client item. Equip effects use that item ID.
    # emm is the level cap, eop is experience per level and eoq is a feeding byte.
    """CREATE TABLE pets
             (id INTEGER PRIMARY KEY, item INTEGER, eoq INTEGER, eop INTEGER,
              emm INTEGER)""",
    # Some mounts have no client item and use NULL.
    """CREATE TABLE mounts
             (id INTEGER PRIMARY KEY, item INTEGER, eop INTEGER, emm INTEGER,
              eoq INTEGER)""",
    """CREATE TABLE monsters
             (id INTEGER PRIMARY KEY, family INTEGER)""",
    # Direct drop rates are probabilities.
    """CREATE TABLE monster_drops
             (monster INTEGER, position INTEGER, item INTEGER, rate REAL,
              quantity_min INTEGER, quantity_max INTEGER,
              PRIMARY KEY (monster, position),
              FOREIGN KEY(monster) REFERENCES monsters(id))""",
    # The condition text determines whether the harvested loot list applies.
    """CREATE TABLE monster_harvests
             (monster INTEGER, position INTEGER, loot_list INTEGER,
              condition TEXT,
              PRIMARY KEY (monster, position),
              FOREIGN KEY(monster) REFERENCES monsters(id),
              FOREIGN KEY(loot_list) REFERENCES loot_lists(id))""",
    """CREATE TABLE loot_lists
             (id INTEGER PRIMARY KEY)""",
    # Each row names an item or a sub-list. A rate below 1 is a probability, above 1 a weight, and -1 always drops.
    # Item ID 0 means no item. Some IDs are absent from the client item table.
    """CREATE TABLE loot_list_rows
             (loot_list INTEGER, position INTEGER, id INTEGER, item INTEGER,
              sub_list INTEGER, rate REAL, quantity_min INTEGER,
              quantity_max INTEGER,
              PRIMARY KEY (loot_list, position),
              FOREIGN KEY(loot_list) REFERENCES loot_lists(id),
              FOREIGN KEY(sub_list) REFERENCES loot_lists(id))""",
    # The de column holds English because the client has no German.
    # Missing texts have no row. Placeholders such as {...} and %s are stored raw.
    """CREATE TABLE state_texts
             (state INTEGER, language TEXT, name TEXT, description TEXT,
              PRIMARY KEY (state, language),
              FOREIGN KEY(state) REFERENCES states(id))""",
    """CREATE TABLE client_spell_texts
             (spell INTEGER, language TEXT, name TEXT, description TEXT,
              PRIMARY KEY (spell, language),
              FOREIGN KEY(spell) REFERENCES client_spells(id))""",
    """CREATE TABLE client_set_names
             (item_set INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (item_set, language),
              FOREIGN KEY(item_set) REFERENCES client_sets(id))""",
    """CREATE TABLE client_monster_names
             (monster INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (monster, language),
              FOREIGN KEY(monster) REFERENCES monsters(id))""",
    """CREATE TABLE monster_family_names
             (family INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (family, language))""",
    """CREATE TABLE ability_names
             (ability INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (ability, language),
              FOREIGN KEY(ability) REFERENCES abilities(id))""",
    """CREATE TABLE ability_category_names
             (category INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (category, language),
              FOREIGN KEY(category) REFERENCES ability_categories(id))""",
    """CREATE TABLE effect_texts
             (effect INTEGER, language TEXT, text TEXT,
              PRIMARY KEY (effect, language),
              FOREIGN KEY(effect) REFERENCES effects(id))""",
    """CREATE TABLE action_texts
             (action INTEGER, language TEXT, text TEXT,
              PRIMARY KEY (action, language))""",
    # picture is the client file number or key, without a path.
    """CREATE TABLE client_pictures
             (family TEXT NOT NULL, id INTEGER NOT NULL, picture TEXT NOT NULL,
              PRIMARY KEY (family, id))""",
    # Text keys can lack a corresponding client table row. breed.<number> is keyed by class ID.
    # Breed roles and long texts keep their full keys. item_type is the content.14 ID.
    """CREATE TABLE client_job_names
             (job INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (job, language))""",
    """CREATE TABLE client_breed_names
             (breed INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (breed, language))""",
    """CREATE TABLE client_breed_texts
             (key TEXT, language TEXT, text TEXT,
              PRIMARY KEY (key, language))""",
    """CREATE TABLE client_aptitude_texts
             (key TEXT, language TEXT, text TEXT,
              PRIMARY KEY (key, language))""",
    """CREATE TABLE client_enchantment_texts
             (key TEXT, language TEXT, text TEXT,
              PRIMARY KEY (key, language))""",
    """CREATE TABLE client_item_type_names
             (item_type INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (item_type, language))""",
    # rarity is the client enum ID stored in item_rarity.rarity.
    """CREATE TABLE rarity_names
             (rarity INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (rarity, language))""",
    # Client sidekicks are monsters, named in client_monster_names. free is 1 without a subscription.
    """CREATE TABLE client_elements
             (id INTEGER PRIMARY KEY, name TEXT NOT NULL)""",
    """CREATE TABLE sidekicks
             (id INTEGER PRIMARY KEY, level_min INTEGER, level_max INTEGER, free INTEGER,
              FOREIGN KEY(id) REFERENCES monsters(id))""",
    # Sidekick stats use client characteristic names. Lines that are 0 at all levels are omitted.
    """CREATE TABLE sidekick_characteristics
             (sidekick INTEGER, position INTEGER, characteristic TEXT, base INTEGER,
              per_level REAL,
              PRIMARY KEY (sidekick, position),
              FOREIGN KEY(sidekick) REFERENCES sidekicks(id))""",
    # Level -1 uses the sidekick's level. passive comes from the client spell kind.
    """CREATE TABLE sidekick_spells
             (sidekick INTEGER, position INTEGER, spell INTEGER, level INTEGER,
              passive INTEGER, casts_per_turn INTEGER, casts_per_target INTEGER,
              cooldown INTEGER,
              PRIMARY KEY (sidekick, position),
              FOREIGN KEY(sidekick) REFERENCES sidekicks(id),
              FOREIGN KEY(spell) REFERENCES client_spells(id))""",
    """CREATE TABLE sidekick_states
             (sidekick INTEGER, position INTEGER, state INTEGER, level INTEGER,
              PRIMARY KEY (sidekick, position),
              FOREIGN KEY(sidekick) REFERENCES sidekicks(id),
              FOREIGN KEY(state) REFERENCES states(id))""",
    # The sidekick unlock item is not equipment.
    """CREATE TABLE sidekick_items
             (item INTEGER PRIMARY KEY, sidekick INTEGER,
              FOREIGN KEY(sidekick) REFERENCES sidekicks(id))""",
    """CREATE TABLE sidekick_item_texts
             (item INTEGER, language TEXT, name TEXT, description TEXT,
              PRIMARY KEY (item, language),
              FOREIGN KEY(item) REFERENCES sidekick_items(item))""",
    # slot is the client position ID, in client order.
    """CREATE TABLE sidekick_slots
             (position INTEGER PRIMARY KEY, slot INTEGER UNIQUE, item_type INTEGER)""",
    """CREATE TABLE sidekick_slot_names
             (slot INTEGER, language TEXT, name TEXT,
              PRIMARY KEY (slot, language),
              FOREIGN KEY(slot) REFERENCES sidekick_slots(slot))""",
    """CREATE TABLE sidekick_texts
             (sidekick INTEGER, language TEXT, text TEXT,
              PRIMARY KEY (sidekick, language),
              FOREIGN KEY(sidekick) REFERENCES sidekicks(id))""",
    # primary_action marks the action with the most positive rows, breaking ties by lower ID.
    """CREATE TABLE stat_actions
             (stat INTEGER, action INTEGER, positive_lines INTEGER,
              negative_lines INTEGER, primary_action INTEGER,
              PRIMARY KEY (stat, action),
              FOREIGN KEY(stat) REFERENCES stats(id))""",
    # The single row records the CDN item and client table versions.
    """CREATE TABLE data_version
             (version TEXT NOT NULL, client_version TEXT)""",
    # Dofus databases can also contain these equip condition tables.
    "CREATE TABLE IF NOT EXISTS item_criteria"
    " (item INTEGER PRIMARY KEY, criteria TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS item_other_criteria"
    " (item INTEGER, kind TEXT, criteria TEXT)",
    "CREATE TABLE IF NOT EXISTS item_properties (item INTEGER, property INTEGER)",
    "CREATE TABLE IF NOT EXISTS breeds (id INTEGER PRIMARY KEY, name TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS breed_base_values"
    " (breed INTEGER, stat INTEGER, value INTEGER)",
    "CREATE TABLE IF NOT EXISTS item_class_conditions (item INTEGER, class TEXT)",
    "CREATE TABLE IF NOT EXISTS items_not_worn_together"
    " (item INTEGER, other INTEGER)",
    "CREATE TABLE IF NOT EXISTS items_worn_with (item INTEGER, other INTEGER)",
    "CREATE TABLE IF NOT EXISTS unusable_items (item INTEGER)",
    "CREATE TABLE IF NOT EXISTS min_level_to_equip (item INTEGER, value INTEGER)",
    "CREATE TABLE IF NOT EXISTS max_level_to_equip (item INTEGER, value INTEGER)",
    "CREATE TABLE IF NOT EXISTS item_state_conditions"
    " (item INTEGER, option TEXT, nation INTEGER, operator TEXT, value INTEGER)",
    "CREATE TABLE IF NOT EXISTS criteria_labels"
    " (key TEXT, language TEXT, text TEXT)",
    "CREATE TABLE IF NOT EXISTS nations (id INTEGER, language TEXT, name TEXT)",
)

# "Anneau{[~1]?x:}": {[~N]?A:B} is A when the quantity differs from N, else B
PLURAL_TEMPLATE = re.compile(r'\{\[~(\d+)\]\?([^:{}]*):([^:{}]*)\}')


def singular(text):
    """Resolve a plural template for one item, keeping the input if a brace remains."""
    def pick(found):
        equal_count, differs, equals = found.groups()
        return equals if equal_count == '1' else differs
    resolved = PLURAL_TEMPLATE.sub(pick, text or '')
    return text if '{' in resolved else resolved


def create_tables(conn):
    for statement in SCHEMA:
        conn.execute(statement)


def float32(number):
    return struct.unpack('<f', struct.pack('<f', number))[0]


def effect_value(params, index, level):
    """Evaluate a float32 parameter pair. Client state levels start at 1 and tooltip levels start at 0."""
    product = float32(params[2 * index + 1] * level)
    if abs(product - round(product)) < 1e-5:
        product = float(round(product))
    return float32(params[2 * index] + product)


# The encyclopedia gives Makabra items a level range of 0 to 100.
OFFICIAL_LEVEL_CAPS = dict.fromkeys((12178, *range(12183, 12198)), 100)


def level_value(base, per_level, level):
    """Floor lines with nonnegative slopes and ceil lines with negative slopes."""
    value = effect_value((base, per_level), 0, level)
    return int(math.floor(value) if per_level >= 0 else math.ceil(value))


EffectRow = collections.namedtuple(
    'EffectRow',
    'id action container_type container normal_or_critical params criterion')

EFFECT_COLUMNS = ('id, action, container_type, container, normal_or_critical, params,'
                  ' criterion')


def _effect_row(row):
    return EffectRow(*row[:5], json.loads(row[5]), row[6])


def effects_of(conn, container_type, container):
    """Return the container's effects by ID."""
    return [_effect_row(row) for row in conn.execute(
        'SELECT %s FROM effects WHERE container_type = ? AND container = ?'
        ' ORDER BY id' % EFFECT_COLUMNS, (container_type, container))]


def expand_effect(conn, effect_id, _seen=()):
    """Return the effect followed by the effects of any nested groups."""
    if effect_id in _seen:
        raise ValueError('effect group %d contains itself' % effect_id)
    row = conn.execute('SELECT %s FROM effects WHERE id = ?' % EFFECT_COLUMNS,
                       (effect_id,)).fetchone()
    if row is None:
        raise KeyError(effect_id)
    out = [_effect_row(row)]
    for (member,) in conn.execute(
            'SELECT effect FROM effect_groups WHERE group_id = ? ORDER BY position',
            (effect_id,)).fetchall():
        out.extend(expand_effect(conn, member, _seen + (effect_id,)))
    return out
