# -*- coding: utf-8 -*-
"""Pick the most valuable transcendence rune for an item."""
from chardata.forgemagie_data import OVER_WEIGHT_CAP, get_fm_stat
from chardata.forgemagie_transcendance import get_transcendence_runes
from fashionistapulp.transcendence_terms import takes_transcendence_rune


def _fits(game_version, rune, item_stats):
    stat = get_fm_stat(game_version, rune['stat_key'])
    if stat is None:
        return False
    current = max(item_stats.get(rune['stat_key'], 0) or 0, 0)
    return rune['weight'] + current * stat['density'] <= OVER_WEIGHT_CAP


def best_transcendence(game_version, item_stats, weights, item_type,
                       weapon_key=None, locked=False):
    if not weights or locked or not takes_transcendence_rune(item_type, weapon_key):
        return None
    best = None
    for rune in get_transcendence_runes(game_version):
        gain = rune['bonus'] * (weights.get(rune['stat_key'], 0) or 0)
        if gain <= 0 or not _fits(game_version, rune, item_stats):
            continue
        if best is None or (gain, rune['bonus']) > (best[0], best[1]['bonus']):
            best = (gain, rune)
    return best[1] if best else None
