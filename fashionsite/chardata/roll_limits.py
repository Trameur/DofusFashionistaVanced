# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Item roll ranges and smithmagic limits."""
import math
import weakref

from chardata.forgemagie_data import OVER_WEIGHT_CAP, get_fm_stat, get_malus_ceiling
from fashionistapulp import dracorune_terms, dracorunes
from fashionistapulp.model import readable_runes

_HIGHEST_LISTED = weakref.WeakKeyDictionary()


def encyclopedia_ranges(structure, item):
    """Return {stat key: (low, high)} from the item's listed rolls."""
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
    """Return {stat key: smithmagic limit} for stats with a rune weight."""
    version = structure.game_version
    listed = {key: high for key, (_, high) in encyclopedia_ranges(structure, item).items()}
    moved = _after_a_dracorune(structure, item, {
        key: high + (_over(version, key) or 0) for key, high in listed.items()})
    limits = {}
    for key in keys:
        over = _over(version, key)
        if over is not None:
            best = listed.get(key, 0)
            limits[key] = max(best + over, moved.get(key, 0))
            if best < 0:
                limits[key] = max(limits[key], get_malus_ceiling(version, key, best))
    return limits


def rolls_out_of_reach(structure, item, rolls, saved=None):
    """Return {stat key: limit} for rolls above the cap, excluding unchanged saved rolls."""
    saved = saved or {}
    changed = [key for key, value in rolls.items() if saved.get(key) != value]
    limits = smithmagic_limits(structure, item, changed)
    return {key: limits[key] for key in changed
            if key in limits and rolls[key] > limits[key]}


def _highest_listed(structure):
    """Return {stat key: highest listed roll} across the version's items."""
    found = _HIGHEST_LISTED.get(structure)
    if found is None:
        found = {}
        for item in structure.get_items_list():
            for key, (_low, high) in encyclopedia_ranges(structure, item).items():
                found[key] = max(high, found.get(key, 0))
        _HIGHEST_LISTED[structure] = found
    return found


def rolls_no_piece_reaches(structure, item, rolls):
    """Return {stat key: limit} for rolls above the smithmagic cap across all items."""
    limits = {}
    for key, limit in rolls_out_of_reach(structure, item, rolls).items():
        limit = max(limit, _highest_listed(structure).get(key, 0) + _over(structure.game_version, key))
        if rolls[key] > limit:
            limits[key] = limit
    return limits
