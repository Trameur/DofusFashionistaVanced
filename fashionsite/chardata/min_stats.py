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

import pickle
from chardata.char_blobs import read_char_blob
from chardata.temporix_mode import char_uses_temporix
from fashionistapulp.dofus_constants import get_stat_maximum
from fashionistapulp.model import MAXIMUM_ABSOLUTE, MAXIMUM_MODES, _minimum_dependencies
from fashionistapulp.structure import get_structure

MAXIMUMS_KEY = 'maximums'


def get_min_stats(char):
    return read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)


def clean_maximums(maximums):
    """Return {stat name: {value, mode}} for valid entries."""
    s = get_structure()
    kept = {}
    for name, entry in (maximums or {}).items() if isinstance(maximums, dict) else ():
        if not isinstance(entry, dict) or s.get_stat_by_name(name) is None:
            continue
        value = entry.get('value')
        mode = entry.get('mode', MAXIMUM_ABSOLUTE)
        if isinstance(value, bool) or not isinstance(value, int) or mode not in MAXIMUM_MODES:
            continue
        kept[name] = {'value': value, 'mode': mode}
    return kept


def counts_up_to_offered(version, stat_name):
    return stat_name not in _minimum_dependencies(version)


def get_max_stats(char):
    """Return {stat name: {value, mode}}. Older builds have no maximums."""
    return clean_maximums(get_min_stats(char).get(MAXIMUMS_KEY))


def get_max_stats_by_key(char):
    s = get_structure()
    return {s.get_stat_by_name(name).key: entry for name, entry in get_max_stats(char).items()}


def solver_maximums(char):
    """Return {stat name: (value, mode)} for ModelInput.maximum_stats."""
    return {name: (entry['value'], entry['mode'])
            for name, entry in get_max_stats(char).items()}


def set_max_stats(char, maximums):
    stored = dict(get_min_stats(char))
    kept = clean_maximums(maximums)
    if kept:
        stored[MAXIMUMS_KEY] = kept
    else:
        stored.pop(MAXIMUMS_KEY, None)
    set_min_stats(char, stored)

def convert_dict_index_name_to_key(mins):
    s = get_structure()
    new_mins = {}
    if 'HP' in mins:
        new_mins['hp'] = mins['HP']
    for min_stat, min_value in mins.items():
        stat = s.get_stat_by_name(min_stat)
        if stat is not None:
            stat_key = stat.key
            new_mins[stat_key] = min_value
        elif min_stat == 'adv_mins':
            new_mins['adv_mins'] = {}
            for adv_min_stat, adv_min_value in mins['adv_mins'].items():
                stat = s.get_adv_min_stat_by_name(adv_min_stat)
                if stat is not None:
                    stat_key = stat['key']
                    new_mins['adv_mins'][stat_key] = adv_min_value
    return new_mins


def get_min_stats_by_key(char):
    return convert_dict_index_name_to_key(get_min_stats(char))

def set_min_stats(char, minimum_values):
    if 'Range' in minimum_values:
        if minimum_values['Range'] == 0:
            del minimum_values['Range']
    # Modern and Touch cap AP, MP and Range at 12, 6 and 6. Retro has no cap.
    caps = get_stat_maximum(getattr(char, 'game_version', 'dofus3'),
                            temporix=char_uses_temporix(char))
    for stat_name, stat_value in minimum_values.items():
        # An unset minimum is stored as None or an empty string.
        if not isinstance(stat_value, int):
            continue
        if stat_name in ('AP', 'MP', 'Range') and stat_name in caps:
            minimum_values[stat_name] = min(caps[stat_name], stat_value)
        if stat_value and stat_name != 'adv_mins':
            assert type(stat_value) == int
    char.minimum_stats = pickle.dumps(minimum_values)
    char.save()

def get_min_stats_digested(char):
    min_stats = get_min_stats(char)
    return {k: v for k, v in min_stats.items()
            if v != '' and v is not None and k != MAXIMUMS_KEY}

def get_min_stats_digested_by_key(char):
    return convert_dict_index_name_to_key(get_min_stats_digested(char))

def minimums_above_their_cap(char):
    """Return each unreachable minimum with its cap."""
    caps = get_stat_maximum(getattr(char, 'game_version', 'dofus3'),
                            temporix=char_uses_temporix(char))
    over = []
    for stat_name, value in get_min_stats_digested(char).items():
        cap = caps.get(stat_name)
        if cap is not None and isinstance(value, int) and value > cap:
            over.append({'name': stat_name, 'max': cap})
    over.sort(key=lambda entry: entry['name'])
    return over


def maximums_below_their_minimum(char):
    """[{name, min, max}] for each absolute maximum set below the minimum of the same stat."""
    minimums = get_min_stats_digested(char)
    conflicts = []
    for name, entry in get_max_stats(char).items():
        minimum = minimums.get(name)
        if entry['mode'] != MAXIMUM_ABSOLUTE or isinstance(minimum, bool):
            continue
        if isinstance(minimum, int) and entry['value'] < minimum:
            conflicts.append({'name': name, 'min': minimum, 'max': entry['value']})
    conflicts.sort(key=lambda entry: entry['name'])
    return conflicts
