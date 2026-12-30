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

"""Votes, comments, tags, ownership and inventory on Wakfu build pages."""

from chardata import wakfu_builds
from chardata.comment_view import get_comments_for_build
from chardata.encoded_char_id import encode_char_id
from chardata.inventory_solver import get_inventory_solver_settings
from chardata.inventory_view import get_user_folders
from chardata.solution_view import _get_live_vote_data
from chardata.supporters import shows_badge
from chardata.util import get_alias


def facts(request, char, is_owner):
    encoded = encode_char_id(int(char.id))
    signed_in = request.user.is_authenticated
    return {
        'build_id': char.id, 'encoded_char_id': encoded,
        'compare_id': char.id if is_owner else 's' + encoded,
        'build_label': wakfu_builds.display_name(char),
        'build_class': wakfu_builds.class_label(char.char_class),
        'build_picture': wakfu_builds.class_picture(char.char_class),
        'build_level': wakfu_builds.shown_level(char), 'link_shared': char.link_shared,
        'owner_alias': get_alias(char.owner) if char.owner_id else '',
        'owner_supporter': shows_badge(char.owner_id),
        'comments': get_comments_for_build(char, request.user) if char.link_shared or is_owner else [],
        'build_tags': list(char.tags.order_by('created_time')),
        'can_edit_tags': signed_in and char.owner_id == request.user.id,
        **_get_live_vote_data(request, char),
    }


def piece_source(request, char):
    """Return inventory choices and the active folder for the build owner, or an empty dict."""
    if not request.user.is_authenticated or char.owner_id != request.user.id:
        return {}
    mode, folder = get_inventory_solver_settings(char)
    return {
        'inventory_folders': get_user_folders(request.user, char.game_version),
        'inventory_folder': folder.id if folder and mode == 'only' else None,
        'whole_inventory': mode == 'only' and folder.id is None,
        'inventory_folder_name': folder.name if folder and mode == 'only' else '',
        'shows_piece_source': True,
    }
