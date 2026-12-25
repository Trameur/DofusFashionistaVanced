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

import json
import pickle
from chardata.char_blobs import read_char_blob

from chardata.inventory_solver import get_inventory_mode
from chardata.lock_forbid import add_items_to_exclusions, remove_items_from_exclusions
from chardata.options import get_options, set_options, DOFUS_OPTIONS,\
    get_dofus_not_for_char, get_available_options
from chardata.required_passives import posted_required_passives
from chardata.build_saves import locks_the_build
from chardata.util import safe_int, get_char_or_raise, HttpResponseJson, redirect_to_build_section
from django.views.decorators.http import require_POST
from fashionistapulp.exo_options import EXO_ON_A_PIECE, EXO_OPTIONS, EXO_PLACEMENT_OPTION, EXO_PLACEMENTS
from fashionistapulp.model import REQUIRED_PASSIVES_OPTION, TRANSCENDENCE_OPTION
from fashionistapulp.structure import get_structure
from chardata.turn_reach import (DISTANCE_OPTION as TURN_DISTANCE, LABELS as TURN_REACHES,
                                 MIN_DISTANCE, MIXED, OPTION as TURN_REACH, RANGED, REACHES,
                                 distance_offered, longest_distance, reach_offered, read_distance,
                                 read_reach, turn_reach)
from chardata.views import forbidden


def _inventory_folders_for(request, char):
    """Folders the project owner can restrict the solver to (own chars only)."""
    if not request.user.is_authenticated or char.owner != request.user:
        return []
    from chardata.inventory_view import get_user_folders
    return [{'id': folder.id, 'name': folder.name,
             'count': folder.items.count()}
            for folder in get_user_folders(request.user, char.game_version)]


def parse_inventory_options(request, char, options):
    """Read the posted item-source choice into `options`; no-op when absent."""
    if ('inventory_mode' not in request.POST
            and 'inventory_folder' not in request.POST):
        return
    mode = request.POST.get('inventory_mode', 'all')
    if mode not in ('all', 'mixed', 'only'):
        mode = 'all'
    folder_id = safe_int(request.POST.get('inventory_folder'), None)
    if folder_id is not None:
        from chardata.models import InventoryFolder
        owned = (request.user.is_authenticated and
                 InventoryFolder.objects.filter(
                     id=folder_id, user=request.user,
                     game_version=char.game_version).exists())
        if not owned:
            folder_id = None
    if folder_id is None:
        mode = 'all'
    options['inventory_mode'] = mode
    options['inventory_folder'] = folder_id


def inventory_source_context(request, char):
    """Template context for the shared item-source widget."""
    options = read_char_blob(char.options, {}, 'options', char)
    return {
        'inventory_folders': _inventory_folders_for(request, char),
        'inventory_mode': get_inventory_mode(options),
        'selected_inventory_folder': options.get('inventory_folder'),
    }


def options_state(char):
    """The options the page replays, with the item source read as the solver reads it."""
    state = get_options(char)
    saved = read_char_blob(char.options, {}, 'options', char)
    state['inventory_mode'] = get_inventory_mode(saved)
    state['inventory_folder'] = saved.get('inventory_folder')
    state[TURN_REACH] = turn_reach(char)
    state[TURN_DISTANCE] = (read_distance(saved.get(TURN_DISTANCE), char.game_version)
                            or MIN_DISTANCE)
    return state


def options(request, char_id):
    return redirect_to_build_section(request, char_id, 'options')

@require_POST
@locks_the_build
def options_post(request, char_id):
    char = get_char_or_raise(request, char_id)

    store_posted_options(request, char)
    apply_posted_dofus(request, char)
    
    return HttpResponseJson(json.dumps(options_state(char)))


def posted_options(request, char):
    """The options a post of the options form stands for, the item source included."""
    options = parse_options_post(request, char)
    parse_inventory_options(request, char, options)
    return options


def store_posted_options(request, char, keys=None):
    """Stores the posted options, only `keys` when given, and returns what was stored."""
    options = posted_options(request, char)
    if keys is not None:
        options = {key: options[key] for key in keys if key in options}
    if options:
        set_options(char, options)
    return options


def apply_posted_dofus(request, char, level=None):
    """Forbids each Dofus whose box was not posted and allows the others, leaving the ones above the level alone."""
    too_high = get_dofus_not_for_char(char, level)
    forbidden_dofus = []
    allowed_dofus = []
    structure = get_structure()
    for (red, item) in DOFUS_OPTIONS.items():
        if red not in too_high:
            forbidden = request.POST.get(red) is None
            dofus = structure.get_item_by_name(item)
            if dofus is None:
                continue  # dofus not in this version (Retro/Dofus 2)
            if forbidden:
                forbidden_dofus.append(int(dofus.id))
            else:
                allowed_dofus.append(int(dofus.id))
    add_items_to_exclusions(char, forbidden_dofus)
    remove_items_from_exclusions(char, allowed_dofus)

def parse_options_post(request, char=None):
    options = {}
    options['ap_exo'] = (request.POST.get('ap_exo', 'no') == 'yes')
    if 'range_exo' in request.POST:
        options['range_exo'] = (request.POST.get('range_exo', 'no') == 'yes')
    if 'shields' in request.POST:
        options['shields'] = (request.POST.get('shields', 'no') == 'yes')
    
    options['dragoturkey'] = request.POST.get('dragoturkey', None) == 'on'
    options['seemyool'] = request.POST.get('seemyool', None) == 'on'
    options['rhineetle'] = request.POST.get('rhineetle', None) == 'on'
    options['prysmaradite'] = request.POST.get('prysmaradite', None) == 'on'
    options['trophies'] = request.POST.get('trophies', None) == 'on'
    # Both pages that post here show the TemporiX box wherever the version
    # has the mode; elsewhere the key is left alone.
    if get_available_options().get('temporix'):
        options['temporix'] = request.POST.get('temporix', None) == 'on'
        
    if 'dofus' in request.POST:
        dofus_trophy = request.POST.get('dofus', 'no')   
        if dofus_trophy == 'lightset':
            options['dofus'] = dofus_trophy
        elif dofus_trophy == 'cawwot':
            options['dofus'] = dofus_trophy
        else:
            options['dofus'] = (dofus_trophy == 'yes')

    mp_exo = request.POST.get('mp_exo', 'no')   
    if mp_exo == 'gelano':
        options['mp_exo'] = mp_exo
    else:
        options['mp_exo'] = (mp_exo == 'yes')

    available = get_available_options()
    if available.get('exo_per_item'):
        for _key, option in EXO_OPTIONS:
            if option in request.POST or option != 'range_exo':
                options[option] = _posted_exo_count(request.POST.get(option),
                                                    available['exo_slots'])

    placement = _posted_exo_placement(request.POST, available, char)
    if placement is not None:
        options[EXO_PLACEMENT_OPTION] = placement

    count = _posted_dracorunes(request.POST, available.get('dracorune_slots'), char)
    if count is not None:
        options['dracorunes'] = count

    count = _posted_transcendence(request.POST, available.get('transcendence_slots'), char)
    if count is not None:
        options[TRANSCENDENCE_OPTION] = count

    passives = posted_required_passives(request.POST, char)
    if passives is not None:
        options[REQUIRED_PASSIVES_OPTION] = passives

    options.update(posted_turn_choice(request.POST, char))

    return options


def posted_turn_choice(post, char):
    """The Best turn reach keys a posted form stores, the same from the options page and the setup page."""
    choice = {}
    reach = _posted_turn_reach(post, char)
    if reach is not None:
        choice[TURN_REACH] = reach
    distance = _posted_turn_distance(post, char)
    if distance is not None:
        choice[TURN_DISTANCE] = distance
    return choice


def turn_reach_choice(char, game_version):
    """What the Best turn reach control shows for the build, None where the version does not offer it."""
    if not reach_offered(game_version):
        return None
    saved = read_char_blob(char.options, {}, 'options', char) if char.options else {}
    return {'reach': read_reach(saved.get(TURN_REACH)),
            'distance': read_distance(saved.get(TURN_DISTANCE), game_version) or MIN_DISTANCE,
            'reaches': TURN_REACHES,
            'bounds': (MIN_DISTANCE, longest_distance(game_version)),
            'distance_offered': distance_offered(game_version)}


def _posted_turn_reach(post, char):
    """The posted mode, None when nothing is to be stored: Mixed on a build that never chose one."""
    reach = post.get(TURN_REACH)
    if reach not in REACHES or not reach_offered(getattr(char, 'game_version', None)):
        return None
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if reach == MIXED and TURN_REACH not in stored:
        return None
    return reach


def _posted_turn_distance(post, char):
    """The posted distance, None when nothing is to be stored: outside Ranged, out of bounds, or the default on a build that never chose one."""
    version = getattr(char, 'game_version', None)
    if post.get(TURN_REACH) != RANGED or not distance_offered(version):
        return None
    distance = read_distance(post.get(TURN_DISTANCE), version)
    if distance is None:
        return None
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if distance == MIN_DISTANCE and TURN_DISTANCE not in stored:
        return None
    return distance


def _posted_exo_placement(post, available, char):
    """Where the build's exos go, None when nothing is to be stored: not offered, not posted, or on a piece for a build that never chose."""
    value = post.get(EXO_PLACEMENT_OPTION)
    if not available.get('exo_placed') or value not in EXO_PLACEMENTS:
        return None
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if value == EXO_ON_A_PIECE and EXO_PLACEMENT_OPTION not in stored:
        return None
    return value


def _posted_dracorunes(post, slots, char):
    """The runes the build allows, None when nothing is to be stored: a build that never set the option keeps its options as they are."""
    if not slots or 'dracorunes' not in post:
        return None
    count = min(max(safe_int(post.get('dracorunes'), 0), 0), slots)
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if count == 0 and 'dracorunes' not in stored:
        return None
    return count


def _posted_transcendence(post, slots, char):
    """The transcendence runes the build allows, None when nothing is to be stored: a build that never set the option keeps its options as they are."""
    if not slots or TRANSCENDENCE_OPTION not in post:
        return None
    count = min(max(safe_int(post.get(TRANSCENDENCE_OPTION), 0), 0), slots)
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if count == 0 and TRANSCENDENCE_OPTION not in stored:
        return None
    return count


def _posted_exo_count(value, slots):
    """How many pieces carry the exo, between 0 and the forgeable slots."""
    if value == 'yes':
        return 1
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return min(max(count, 0), slots)

