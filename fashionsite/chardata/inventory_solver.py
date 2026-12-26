# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""How a project's inventory choice feeds the solver and the solution display.

The Options page / wizard store two keys in the char's options pickle:
inventory_mode ('all' | 'mixed' | 'only') and inventory_folder (id). 'mixed'
keeps the whole encyclopedia but applies the player's saved rolls as stat
overrides; 'only' additionally restricts the item pool to the folder. The
same merged overrides must be used when rendering the solution, so the
displayed items carry the rolls the solver optimized with."""

import copy
from collections import Counter

from chardata.build_import import _can_be_worn_twice
from chardata.char_blobs import read_char_blob

from chardata.lock_forbid import get_inclusions_dict, get_stat_overrides
from fashionistapulp.structure import get_structure


def get_inventory_mode(options):
    """Normalized item-source mode. Projects saved before the mode existed
    only stored a folder, which meant 'only'."""
    mode = options.get('inventory_mode')
    if mode not in ('all', 'mixed', 'only'):
        mode = 'only' if options.get('inventory_folder') else 'all'
    if not options.get('inventory_folder'):
        mode = 'all'
    return mode


def get_inventory_solver_settings(char):
    """('all'|'mixed'|'only', folder) for this project. The folder must still
    belong to the project owner and match the project's game version."""
    if hasattr(char, '_solution_inventory'):
        return char._solution_inventory
    options = read_char_blob(char.options, {}, 'options', char)
    mode = get_inventory_mode(options)
    if mode == 'all':
        return 'all', None
    from chardata.models import InventoryFolder
    folder = InventoryFolder.objects.filter(
        id=options.get('inventory_folder'), user_id=char.owner_id,
        game_version=char.game_version).first()
    if folder is None:
        return 'all', None
    return mode, folder


def inventory_item_ids(folder):
    if hasattr(folder, '_solution_items'):
        return (row.item_id for row in folder._solution_items)
    return folder.items.values_list('item_id', flat=True)


def apply_inventory_restriction(char, exclusions, folder):
    """Exclude every item that is not in the folder. Explicitly locked items
    stay allowed so an inclusion always wins."""
    structure = get_structure()
    owned_ids = {structure.current_item_id(item_id) for item_id in inventory_item_ids(folder)}
    included_ids = set()
    for value in get_inclusions_dict(char).values():
        try:
            included_ids.add(int(value))
        except (TypeError, ValueError):
            pass
    items = list(structure.get_concatenated_items_lists())
    kept_ids = _with_or_siblings(items, owned_ids | included_ids)
    excluded = set(exclusions)
    for item in items:
        if item.id in kept_ids:
            continue
        excluded.add(item.id)
    return list(excluded)


def rings_by_copies(char, folder):
    """(ids of the doublable rings the build may wear once, ids of those it may wear twice) from the folder, a lock counting as a copy owned."""
    structure = get_structure()
    owned = Counter(structure.current_item_id(item_id) for item_id in inventory_item_ids(folder))
    locked = Counter(get_inclusions_dict(char).values())
    groups = {}
    for item in structure.get_concatenated_items_lists():
        if _can_be_worn_twice(structure, item, structure.get_type_name_by_id(item.type),
                              structure.game_version):
            groups.setdefault((item.dofus_touch, item.or_name), []).append(item.id)
    once, twice = [], []
    for ids in groups.values():
        copies = max(sum(owned[item_id] for item_id in ids),
                     sum(locked[item_id] for item_id in ids))
        if copies:
            (once if copies == 1 else twice).extend(ids)
    return sorted(once), sorted(twice)


def _with_or_siblings(items, kept_ids):
    """The kept ids, plus every row that shares an OR name with one of them.

    An item gated behind alternative conditions ships as several rows, and the
    solver forbids the whole group as soon as one row is forbidden. A folder
    only ever holds the row the encyclopedia lists, so excluding the siblings
    took the owned row down with them: 44 Retro items and 20 Touch ones could
    not be equipped from a folder that held them."""
    groups = {}
    for item in items:
        groups.setdefault((item.dofus_touch, item.or_name), []).append(item.id)
    kept = set(kept_ids)
    for group_ids in groups.values():
        if len(group_ids) > 1 and not kept.isdisjoint(group_ids):
            kept.update(group_ids)
    return kept


def get_inventory_stat_overrides(folder):
    """The folder's saved rolls as a stat-override map
    {item_id: {stat_id: value}}. When the user owns several copies of an
    item, the most recently added copy wins."""
    from chardata.inventory_view import parse_custom_stats
    structure = get_structure()
    overrides = {}
    rows = getattr(folder, '_solution_items', None)
    if rows is None:
        rows = folder.items.order_by('added_time', 'id')
    for row in rows:
        custom = parse_custom_stats(row.custom_stats, structure) or {}
        item = structure.get_item_by_id(row.item_id)
        if item is None:
            continue
        overrides.pop(item.id, None)
        per_item = {}
        for key, value in custom.items():
            stat = structure.get_stat_by_key(key)
            if stat is not None:
                per_item[stat.id] = value
        if per_item:
            overrides[item.id] = per_item
    return overrides


def read_solution_rolls(char):
    """Keep the request's folder, rolls and inventory-only restriction together."""
    vars(char).pop('_solution_inventory', None)
    vars(char).pop('_shared_solution_rolls', None)
    char._solution_inventory = get_inventory_solver_settings(char)
    _mode, folder = char._solution_inventory
    if folder is not None:
        folder._solution_items = tuple(folder.items.order_by('added_time', 'id'))
    char._shared_solution_rolls = get_effective_stat_overrides(char)


def get_effective_stat_overrides(char):
    """The overrides the solver runs with and the solution must display:
    inventory rolls (when an inventory mode is active) with the project's
    manual per-item overrides applied on top."""
    if hasattr(char, '_shared_solution_rolls'):
        rolls = char._shared_solution_rolls
        if isinstance(rolls, dict):
            return {item: copy.copy(stats) for item, stats in rolls.items()}
        return copy.copy(rolls)
    stat_overrides = get_stat_overrides(char)
    _mode, folder = get_inventory_solver_settings(char)
    if folder is None:
        return stat_overrides
    merged = get_inventory_stat_overrides(folder)
    for item_id, item_overrides in stat_overrides.items():
        merged.setdefault(item_id, {}).update(item_overrides)
    return merged
