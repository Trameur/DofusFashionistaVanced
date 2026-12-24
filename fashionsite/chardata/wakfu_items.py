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

"""Cards of Wakfu items for the tools that store ids: workshop, inventory, comparison."""

import contextlib

from chardata import wakfu_encyclopedia_data as data
from chardata.wakfu_encyclopedia_view import _item_path, _picture
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static

FOUND_ITEMS = 30
MONSTERS_SHOWN = 3


def card(item, index):
    """What a list shows of an item of `wakfu_encyclopedia_data.index`."""
    held_set = index.sets_by_id.get(item.set_id)
    return {
        'id': item.id, 'name': item.name, 'level': item.level,
        'type_name': dict(index.types).get(item.type) or '',
        'rarity_name': dict(index.rarities).get(item.rarity) or '',
        'image_url': _picture(item.name, item.gfx)[0],
        'frame_url': (static('chardata/rarity/wakfu/%d.webp' % item.rarity)
                      if item.rarity is not None else ''),
        'url': _item_path(item.id, item.name),
        'set_id': item.set_id, 'set_name': held_set.name if held_set else None,
    }


def cards(idents, language=None):
    """{id: card} read from the Wakfu database, the ids it does not hold left out."""
    index = data.index(language or get_supported_language())
    return {ident: card(index.by_id[ident], index) for ident in idents if ident in index.by_id}


def picture(ident):
    item = data.index('en').by_id.get(ident)
    return _picture(item.name, item.gfx)[0] if item else None


def search(text, craftable_only=False, language=None):
    """The cards a text finds, the highest levels first."""
    if len((text or '').strip()) < 2:
        return []
    index = data.index(language or get_supported_language())
    found = data.filter_items(index, {'q': text, 'orders': [('level', 'desc')]})
    if craftable_only:
        with contextlib.closing(data.connect()) as conn:
            craftable = {row[0] for row in conn.execute('SELECT DISTINCT item FROM item_recipes')}
        found = [item for item in found if item.id in craftable]
    return [card(item, index) for item in found[:FOUND_ITEMS]]


def drops(idents, language):
    """{item id: [{name, rate in percent}]}, the best rates first. Monsters that share a name
    are one line, at the best of their rates."""
    idents = sorted(set(idents))
    if not idents:
        return {}
    out = {}
    with contextlib.closing(data.connect()) as conn:
        names = {}
        for held in ('en', language):
            names.update(conn.execute(
                'SELECT monster, name FROM client_monster_names WHERE language = ?', (held,)))
        rows = conn.execute(
            'SELECT item, monster, MAX(rate) FROM monster_drops WHERE item IN (%s)'
            ' GROUP BY item, monster ORDER BY item, MAX(rate) DESC, monster'
            % ','.join('?' * len(idents)), idents).fetchall()
        for item, monster, rate in rows:
            held = out.setdefault(item, [])
            if len(held) == MONSTERS_SHOWN:
                continue
            name = names.get(monster)
            if name and name not in [one['name'] for one in held]:
                held.append({'name': name, 'rate': round(rate * 100, 4)})
    return out


def left_out(char, choices):
    """The pieces "only my items" forbids: all but the folder's and the locked ones."""
    from chardata.inventory_solver import get_inventory_solver_settings
    from chardata.models import InventoryItem
    mode, folder = get_inventory_solver_settings(char)
    if mode != 'only':
        return frozenset()
    structure = get_structure(data.GAME_VERSION)
    kept = {structure.current_item_id(ident) for ident in
            InventoryItem.objects.filter(folder=folder).values_list('item_id', flat=True)}
    kept.update(ident for ident, _position in choices.locked)
    return frozenset(item.id for item in structure.get_items_list() if item.id not in kept)
