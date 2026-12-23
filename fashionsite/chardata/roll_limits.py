# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""How far the rolls of an item go: what the encyclopedia lists, and what smithmagic can add on top."""
import math
import weakref

from chardata.forgemagie_data import OVER_WEIGHT_CAP, get_fm_stat
from fashionistapulp import dracorune_terms, dracorunes
from fashionistapulp.model import readable_runes

_HIGHEST_LISTED = weakref.WeakKeyDictionary()


def encyclopedia_ranges(structure, item):
    """{stat key: (low, high)} of the lines the item is listed with."""
    listed = getattr(item, 'stat_ranges', None) or {}
    ranges = {}
    for stat_id, value in item.stats:
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        ends = [end for end in listed.get(stat_id, ()) if end is not None]
        ends.append(value)
        low, high = ranges.get(stat.key, (0, 0))
        ranges[stat.key] = (low + int(round(min(ends))), high + int(round(max(ends))))
    return ranges


def _over(game_version, key):
    known = get_fm_stat(game_version, key)
    return int(math.floor(OVER_WEIGHT_CAP / known['density'])) if known else None


def _after_a_dracorune(structure, item, highest):
    runes = readable_runes(structure.game_version)
    if not runes or not dracorune_terms.is_eligible(item, structure, runes):
        return {}
    best = {}
    for _, lines in dracorunes.variants(list(highest.items()), runes):
        for key, value in lines:
            best[key] = max(value, best.get(key, value))
    return best


def smithmagic_limits(structure, item, keys):
    """{stat key: highest roll} for the keys that have a rune weight in this version."""
    version = structure.game_version
    listed = {key: high for key, (_, high) in encyclopedia_ranges(structure, item).items()}
    moved = _after_a_dracorune(structure, item, {
        key: high + (_over(version, key) or 0) for key, high in listed.items()})
    limits = {}
    for key in keys:
        over = _over(version, key)
        if over is not None:
            limits[key] = max(listed.get(key, 0) + over, moved.get(key, 0))
    return limits


def rolls_out_of_reach(structure, item, rolls, saved=None):
    """{stat key: limit} of the rolls smithmagic cannot reach, except those already saved as they are."""
    saved = saved or {}
    changed = [key for key, value in rolls.items() if saved.get(key) != value]
    limits = smithmagic_limits(structure, item, changed)
    return {key: limits[key] for key in changed
            if key in limits and rolls[key] > limits[key]}


def _highest_listed(structure):
    """{stat key: highest roll any piece of the version is listed with}."""
    found = _HIGHEST_LISTED.get(structure)
    if found is None:
        found = {}
        for item in structure.get_items_list():
            for key, (_low, high) in encyclopedia_ranges(structure, item).items():
                found[key] = max(high, found.get(key, 0))
        _HIGHEST_LISTED[structure] = found
    return found


def rolls_no_piece_reaches(structure, item, rolls):
    """{stat key: limit} of the rolls above what smithmagic reaches on any piece of the version: an old piece keeps rolls its listing no longer has."""
    limits = {}
    for key, limit in rolls_out_of_reach(structure, item, rolls).items():
        limit = max(limit, _highest_listed(structure).get(key, 0) + _over(structure.game_version, key))
        if rolls[key] > limit:
            limits[key] = limit
    return limits
