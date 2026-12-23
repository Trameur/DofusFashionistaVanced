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

"""Item acquisition (recipe, best drop rate) read from the scraped item DB.

Keyed by ankama_id: an item with OR equip conditions is split into one row per
branch and only the first branch carries the recipe and the drops.
"""

import sqlite3

from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_current_game_version

__all__ = ['get_acquisition_by_ankama_id', 'get_source_ankama_ids',
           'attach_acquisition']


def _table_exists(cursor, name):
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                   (name,))
    return cursor.fetchone() is not None


def get_acquisition_by_ankama_id(ankama_ids, game_version=None):
    """{ankama_id: {'craftable': bool, 'best_drop_rate': float or None, 'drop_conditions': str}}.

    Ids with no known source are left out.
    """
    ankama_ids = [i for i in set(ankama_ids or []) if i is not None]
    if not ankama_ids:
        return {}
    if game_version is None:
        game_version = get_current_game_version()

    placeholders = ','.join('?' * len(ankama_ids))
    result = {}
    conn = sqlite3.connect(get_items_db_path(game_version))
    try:
        cursor = conn.cursor()
        if _table_exists(cursor, 'item_recipes'):
            cursor.execute(
                'SELECT DISTINCT i.ankama_id FROM item_recipes r '
                'JOIN items i ON i.id = r.item '
                'WHERE i.ankama_id IN (%s)' % placeholders, ankama_ids)
            for (ankama_id,) in cursor.fetchall():
                result.setdefault(ankama_id, {})['craftable'] = True
        if _table_exists(cursor, 'item_drops'):
            cursor.execute(
                'SELECT i.ankama_id, MAX(d.rate) AS rate, '
                "MIN(COALESCE(d.conditions, '')) AS conditions "
                'FROM item_drops d JOIN items i ON i.id = d.item '
                'WHERE i.ankama_id IN (%s) '
                'GROUP BY i.ankama_id, d.monster_ankama_id '
                'ORDER BY rate DESC, conditions' % placeholders,
                ankama_ids)
            for ankama_id, rate, conditions in cursor.fetchall():
                sources = result.setdefault(ankama_id, {})
                if rate and 'best_drop_rate' not in sources:
                    sources['best_drop_rate'] = rate
                    sources['drop_conditions'] = conditions
    finally:
        conn.close()

    for sources in result.values():
        sources.setdefault('craftable', False)
        sources.setdefault('best_drop_rate', None)
        sources.setdefault('drop_conditions', '')
    return result


_source_ids_cache = {}


def get_source_ankama_ids(game_version=None):
    """{'craftable': set, 'droppable': set} for the whole version.

    Cached per version: the item DB does not change while the process runs.
    """
    if game_version is None:
        game_version = get_current_game_version()
    cached = _source_ids_cache.get(game_version)
    if cached is not None:
        return cached
    sources = {'craftable': set(), 'droppable': set()}
    conn = sqlite3.connect(get_items_db_path(game_version))
    try:
        cursor = conn.cursor()
        for key, table in (('craftable', 'item_recipes'), ('droppable', 'item_drops')):
            if not _table_exists(cursor, table):
                continue
            cursor.execute(
                'SELECT DISTINCT i.ankama_id FROM %s t '
                'JOIN items i ON i.id = t.item '
                'WHERE i.ankama_id IS NOT NULL' % table)
            sources[key] = {row[0] for row in cursor.fetchall()}
    finally:
        conn.close()
    _source_ids_cache[game_version] = sources
    return sources


def _rate_text(rate, conditions=''):
    """The rate as the encyclopedia prints it, with the condition of the drop when it has one."""
    from django.template.defaultfilters import floatformat
    text = ('< %s%%' % floatformat(0.01, 2) if rate < 0.01
            else '%s%%' % floatformat(rate, 2))
    if not conditions:
        return text
    # Local import: encyclopedia_view reaches this module through the shared builds
    from chardata.encyclopedia_view import _drop_conditions_text, _monster_ui_text
    ui = _monster_ui_text()
    return '%s %s' % (text, _drop_conditions_text(conditions, ui)
                      or ui['drop_conditions_label'])


def acquisition_text(craftable, best_drop_rate, drop_conditions=''):
    """"Craftable", "Drop rate: 2.50%", or both. Empty when no source is known."""
    from django.utils.translation import gettext as _
    parts = []
    if craftable:
        parts.append(_('Craftable'))
    if best_drop_rate:
        parts.append(_('Drop rate: %(rate)s')
                     % {'rate': _rate_text(best_drop_rate, drop_conditions)})
    return ' · '.join(parts)


def format_acquisition_counts(craftable, drop_only, unknown, rarest_rate=None,
                              rarest_conditions=''):
    from django.utils.translation import ngettext
    parts = []
    if craftable:
        parts.append(ngettext('%(count)s craftable piece',
                              '%(count)s craftable pieces',
                              craftable) % {'count': craftable})
    if drop_only:
        if rarest_rate:
            rate = _rate_text(rarest_rate, rarest_conditions)
            parts.append(
                ngettext('%(count)s piece by drop only, the rarest at %(rate)s',
                         '%(count)s pieces by drop only, the rarest at %(rate)s',
                         drop_only) % {'count': drop_only, 'rate': rate})
        else:
            parts.append(ngettext('%(count)s piece by drop only',
                                  '%(count)s pieces by drop only',
                                  drop_only) % {'count': drop_only})
    if unknown:
        parts.append(ngettext('%(count)s piece with no known source',
                              '%(count)s pieces with no known source',
                              unknown) % {'count': unknown})
    return ' · '.join(parts)


def summarize_by_ankama_id(entries, game_version=None):
    """Counts for a build known only as (ankama_id, type name) pairs."""
    sources = get_source_ankama_ids(game_version)
    craftable = drop_only = unknown = 0
    for ankama_id, type_name in entries:
        if ankama_id in sources['craftable']:
            craftable += 1
        elif ankama_id in sources['droppable']:
            drop_only += 1
        elif type_name in ('Dofus', 'Pet'):
            continue
        else:
            unknown += 1
    return {'craftable': craftable, 'drop_only': drop_only, 'unknown': unknown}


def acquisition_summary(result_items):
    """One line for the whole set: craftable count, drop-only count, rarest rate."""
    craftable = 0
    drop_only = []
    unknown = 0
    for item in result_items:
        if not getattr(item, 'item_added', False):
            continue
        if getattr(item, 'craftable', False):
            craftable += 1
        elif getattr(item, 'best_drop_rate', None):
            drop_only.append((item.best_drop_rate,
                              getattr(item, 'drop_conditions', '')))
        elif getattr(item, 'type', None) in ('Dofus', 'Pet'):
            # Dofus come from quests or dungeon bosses and pets from breeding:
            # neither has a recipe or a drop.
            continue
        else:
            unknown += 1

    rarest_rate, rarest_conditions = min(drop_only) if drop_only else (None, '')
    return format_acquisition_counts(craftable, len(drop_only), unknown,
                                     rarest_rate, rarest_conditions)


def source_id(item):
    """The id the source tables know the item by; None on a mount, whose id can be another piece's."""
    return None if getattr(item, 'ankama_type', None) == 'mounts' else getattr(item, 'ankama_id', None)


def attach_acquisition(result_items, game_version=None):
    """Set craftable / best_drop_rate / drop_conditions / acquisition_text on result items."""
    acquisition = get_acquisition_by_ankama_id(
        [source_id(item) for item in result_items], game_version)
    for item in result_items:
        sources = acquisition.get(source_id(item)) or {}
        item.craftable = sources.get('craftable', False)
        item.best_drop_rate = sources.get('best_drop_rate')
        item.drop_conditions = sources.get('drop_conditions', '')
        item.acquisition_text = acquisition_text(
            item.craftable, item.best_drop_rate, item.drop_conditions)
