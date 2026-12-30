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

"""The owned Wakfu items and the builds kept to them; the folder actions are inventory_view's."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_POST

from chardata import wakfu_build_options, wakfu_items
from chardata import wakfu_encyclopedia_data as data
from chardata.inventory_view import MAX_FOLDERS_PER_VERSION, _counted_folders, _ui_text
from chardata.models import InventoryFolder
from chardata.util import get_char_or_raise, safe_int, set_response
from fashionistapulp.structure import get_structure


@login_required
def inventory(request):
    folders = list(_counted_folders(request.user, data.GAME_VERSION))
    asked = safe_int(request.GET.get('folder'), None)
    selected = next((one for one in folders if one.id == asked), folders[0] if folders else None)
    rows = list(selected.items.order_by('-added_time')) if selected else []
    current = get_structure(data.GAME_VERSION).current_item_id
    cards = wakfu_items.cards({current(row.item_id) for row in rows})
    return set_response(request, 'chardata/wakfu/inventory.html', {
        'request': request, 'char_id': 0, 't': _ui_text(), 'noindex': True,
        'folders': [{'id': one.id, 'name': one.name, 'count': one.item_count,
                     'selected': one == selected} for one in folders],
        'folders_full': len(folders) >= MAX_FOLDERS_PER_VERSION,
        'selected_folder': selected,
        'inventory_items': [{'row_id': row.id, 'item_id': row.item_id,
                             'card': cards.get(current(row.item_id))} for row in rows],
    })


def inventory_items(request):
    """JSON: the items a text finds."""
    return JsonResponse({'items': wakfu_items.search(request.GET.get('q'))})


@require_POST
def piece_source(request, char_id):
    """Keeps the searches of a build to a folder of owned items, or to none."""
    char = get_char_or_raise(request, char_id)
    folder = None
    asked = request.POST.get('folder')
    owned = request.user.is_authenticated and char.owner_id == request.user.id
    if owned:
        folder = InventoryFolder.objects.filter(
            id=safe_int(asked, None), user=request.user,
            game_version=data.GAME_VERSION).first()

    def change(options):
        for name in ('inventory_mode', 'inventory_folder'):
            options.pop(name, None)
        if owned and asked:
            options.update(inventory_mode='only', inventory_folder=folder.id if folder else None)
    wakfu_build_options.write_options(char, change)
    return HttpResponseRedirect(reverse('wakfu:solution', args=(char.id,)))
