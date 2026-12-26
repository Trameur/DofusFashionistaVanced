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

"""Find stats absent from a game's items and set bonuses."""
import sqlite3

from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.item_effects import versions_with_effect_table
from fashionistapulp.structure import get_structure

_CACHE = {}


def stats_with_no_source(game_version):
    if game_version in _CACHE:
        return _CACHE[game_version]

    structure = get_structure(game_version)
    by_id = {stat.id: stat.key for stat in structure.get_stats_list()}
    granted = set()
    connection = None
    try:
        connection = sqlite3.connect(
            'file:%s?mode=ro' % get_items_db_path(game_version), uri=True)
        for table in ('stats_of_item', 'set_bonus'):
            try:
                rows = connection.execute(
                    'SELECT DISTINCT stat FROM "%s" WHERE value <> 0' % table)
            except sqlite3.Error:
                continue
            for (stat_id,) in rows:
                granted.add(stat_id)
    except sqlite3.Error:
        _CACHE[game_version] = frozenset()
        return _CACHE[game_version]
    finally:
        if connection is not None:
            connection.close()

    missing = frozenset(key for stat_id, key in by_id.items()
                        if stat_id not in granted)
    _CACHE[game_version] = missing
    return missing

# Versions with an effect table can use weights for stats absent from item lines.
def stats_not_worth_offering(game_version):
    if game_version in versions_with_effect_table():
        return frozenset()
    return stats_with_no_source(game_version)
