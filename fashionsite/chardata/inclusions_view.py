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
import jsonpickle

from chardata.translation_util import localized_stat_name, singular_stat_label
from chardata.dracorune_locks import lock_rune, locked_runes, rune_slots
from chardata.piece_additions import locked_additions
from chardata.fashionista_build import MAX_STAT_VALUE
from chardata.inventory_view import refused_roll_template, refused_rolls_text
from chardata.lock_forbid import (get_all_exclusions_ids, get_inclusions_dict, repeats_ring,
    set_inclusions_dict_and_check_exclusions,
    get_stat_overrides, set_item_stat_override, remove_item_stat_override)
from chardata.roll_limits import rolls_out_of_reach, smithmagic_limits
from chardata.wear_conditions import (not_locked_text,
                                      reasons_the_build_cannot_wear,
                                      retired_lock_text,
                                      still_locked_text, unlocked_text)
from chardata.build_saves import locks_the_build
from chardata.util import (get_char_or_raise, HttpResponseJson, HttpResponseText,
                           redirect_to_build_section)
from django.http import JsonResponse
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, slots_for
from fashionistapulp.structure import get_structure
from chardata.image_store import get_image_url
from chardata.stat_icons import get_stat_icon_path
from static_s3.templatetags.static_s3 import static
from fashionistapulp.translation import get_supported_language
from chardata.themes import get_ajax_loader_URL
from chardata.user_settings_view import swap_account
from django.utils.translation import gettext as _, ngettext
from django.views.decorators.http import require_POST


def inclusions(request, char_id):
    return redirect_to_build_section(request, char_id, 'locks')

@require_POST
def get_item_details(request):
    item_id = request.POST.get('item', None)

    info = {}
    if item_id is not None:
        structure = get_structure()
        try:
            item = structure.get_item_by_id(int(item_id))
        except (TypeError, ValueError):
            item = None
    else:
        item = None
    if item is not None:
        info.update(_piece(structure, item))
        info['stats'] = []
        for stat_id, value in item.stats:
            stat = structure.get_stat_by_id(stat_id)
            if stat is None:
                continue
            icon_path = get_stat_icon_path(stat.key)
            info['stats'].append({
                'stat_id': stat_id,
                'name': localized_stat_name(stat.name),
                'name_one': singular_stat_label(stat.name, 1),
                'value': value,
                'icon_url': static(icon_path) if icon_path else None,
            })
        most = smithmagic_limits(structure, item, [stat.key for stat in structure.get_stats_list()])
        info['limits'] = {str(structure.get_stat_by_key(key).id): limit for key, limit in most.items()}
        info['limit_text'] = refused_roll_template()

    json_response = jsonpickle.encode(info, unpicklable=False)

    return HttpResponseJson(json_response)

def _posted_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return ''


def _lock_notes(char, structure, stored, posted=None):
    """{slot: {text, locked}} for a stored lock the build cannot wear or the game removed, and a posted one left out."""
    notes = {}
    locked = {slot: item_id for slot, item_id in stored.items() if item_id != ''}
    wanted = {slot: _posted_id(value) for slot, value in (posted or {}).items()}
    for slot in sorted(set(locked) | set(wanted)):
        item_id = wanted.get(slot) or locked.get(slot)
        item = structure.get_item_by_id(item_id) if item_id else None
        if item is None:
            continue
        kept = locked.get(slot) == item_id
        if not kept and repeats_ring(char, slot, item_id, locked):
            notes[slot] = {'text': _('The game does not let you wear this item twice.'), 'locked': False}
            continue
        if kept and item.removed:
            notes[slot] = {'text': retired_lock_text(), 'locked': True}
            continue
        beside = {other for other_slot, other in locked.items() if other_slot != slot}
        reasons = reasons_the_build_cannot_wear(char, item, beside)
        if not reasons:
            continue
        notes[slot] = {'text': (still_locked_text(reasons) if kept
                                else not_locked_text(reasons)),
                       'locked': kept}
    return notes


def unlocked_notes(char, unlocked):
    """The notes of the slots a new level or class emptied, for {slot: item}."""
    structure = get_structure()
    stored = get_inclusions_dict(char)
    return {slot: {'text': unlocked_text(_piece(structure, item)['name'],
                                         reasons_the_build_cannot_wear(char, item)),
                   'locked': False}
            for slot, item in unlocked.items() if stored.get(slot, '') == ''}


def store_locks(char, wanted):
    """Locks the posted {slot: value} over the stored locks; the stored locks, the notes and the forbids it lifted."""
    slots = slots_for(char.game_version)
    structure = get_structure()
    stored = get_inclusions_dict(char)
    refused = {slot: {'text': _('Item not found'), 'locked': False}
               for slot, value in wanted.items()
               if value not in ('', None) and _unknown_item(structure, value)}
    inclusions = {slot: wanted[slot] if slot in wanted and slot not in refused else stored.get(slot, '')
                  for slot in slots}
    forbidden = set(get_all_exclusions_ids(char))

    set_inclusions_dict_and_check_exclusions(char, inclusions)

    stored = get_inclusions_dict(char)
    for slot in slots:
        stored.setdefault(slot, '')
    lifted = forbidden - set(get_all_exclusions_ids(char))
    notes = _lock_notes(char, structure, stored, inclusions)
    notes.update(refused)
    return stored, notes, lifted


def _unknown_item(structure, value):
    item_id = _posted_id(value)
    return item_id == '' or structure.get_item_by_id(item_id) is None


@require_POST
@locks_the_build
def inclusions_post(request, char_id):
    char = get_char_or_raise(request, char_id)

    slots = slots_for(char.game_version)
    stored, notes, _lifted = store_locks(char, {slot: request.POST.get(slot, '') for slot in slots})

    answer = dict(stored)
    answer['_notes'] = notes
    return HttpResponseJson(json.dumps(answer))


def store_stat_override(char, item_id, stat_id, value):
    """Sets or ('' or None) removes one customized stat of a piece. None once stored, else why it is refused, '' for an input that cannot be read."""
    if item_id is None or stat_id is None:
        return ''
    try:
        item_id = int(item_id)
        stat_id = int(stat_id)
        override = None if value is None or value == '' else int(value)
    except ValueError:
        return ''

    if override is not None and abs(override) > MAX_STAT_VALUE:
        return ''
    if override is not None:
        structure = get_structure()
        item, stat = structure.get_item_by_id(item_id), structure.get_stat_by_id(stat_id)
        if item is None or stat is None:
            return ''
        saved = get_stat_overrides(char).get(item_id, {}).get(stat_id)
        out_of_reach = rolls_out_of_reach(structure, item, {stat.key: override}, {stat.key: saved})
        if out_of_reach:
            return refused_rolls_text(structure, out_of_reach)

    if override is None:
        remove_item_stat_override(char, item_id, stat_id)
    else:
        set_item_stat_override(char, item_id, stat_id, override)
    return None


@require_POST
@locks_the_build
def set_item_stat_override_view(request, char_id):
    char = get_char_or_raise(request, char_id)

    refused = store_stat_override(char, request.POST.get('item_id', None),
                                  request.POST.get('stat_id', None), request.POST.get('value', None))
    if refused:
        return JsonResponse({'ok': False, 'message': refused}, status=400)
    return HttpResponseText('ok' if refused is None else 'error')


LOCK_GROUP_FIELD = 'setup_locks'
LOCK_SLOT_FIELD = 'setup_locks_slot'
LOCK_VALUE_PREFIX = 'lock_'
OVERRIDE_FIELD = 'setup_locks_override'


def apply_edit_lock_group(char, post):
    """The build details page's Lock items section: only the slots and the customized stats it marked."""
    groups = set(post.getlist(LOCK_GROUP_FIELD))
    answer = None
    if 'slots' in groups:
        slots = slots_for(char.game_version)
        posted = {slot: _lock_value(post.get(LOCK_VALUE_PREFIX + slot, ''))
                  for slot in post.getlist(LOCK_SLOT_FIELD) if slot in slots}
        wanted = {slot: value for slot, (value, _key) in posted.items()}
        if wanted:
            before = get_inclusions_dict(char)
            _stored, notes, lifted = store_locks(char, wanted)
            _lock_runes(char, posted, before)
            answer = {'notes': notes, 'lifted': _lifted_text(lifted)}
    refused = []
    if 'overrides' in groups:
        for line in post.getlist(OVERRIDE_FIELD):
            parts = line.split(':')
            if len(parts) == 3:
                refused.append(store_stat_override(char, *parts))
    refused = [text for text in refused if text]
    if refused:
        answer = answer or {}
        answer['lifted'] = ' '.join(filter(None, [answer.get('lifted')] + refused))
    return answer


def _lock_value(value):
    """(item id, variant key) of a posted lock: "<id>" gives None, "<id>|" the plain copy '', "<id>|<key>" the key."""
    item_id, bar, key = (value or '').partition('|')
    return item_id, key if bar else None


def _lock_runes(char, posted, before):
    """Locks the posted rune on each slot now locked on its piece; only a plain copy picked as such ("<id>|") drops the rune of the piece locked before."""
    stored = get_inclusions_dict(char)
    for slot, (value, key) in sorted(posted.items()):
        item_id = _posted_id(value)
        if item_id == '' or stored.get(slot) != item_id:
            continue
        if key:
            lock_rune(char, slot, item_id, key)
        elif key == '' and before.get(slot) == item_id:
            lock_rune(char, slot, item_id, None)


def _lifted_text(lifted):
    if not lifted:
        return ''
    structure = get_structure()
    names = sorted(_piece(structure, structure.get_item_by_id(item_id))['name']
                   for item_id in lifted if structure.get_item_by_id(item_id) is not None)
    if not names:
        return ''
    return ngettext('Locked, so no longer forbidden: %(names)s',
                    'Locked, so no longer forbidden: %(names)s',
                    len(names)) % {'names': ', '.join(names)}


def _piece(structure, item):
    return {'id': item.id,
            'name': structure.get_item_name_in_language(item, get_supported_language()),
            'level': item.level,
            'file': static(get_image_url(structure.get_type_name_by_id(item.type), item.name))}


def _slot_images(slots):
    return {slot: static('chardata/%s.png' % SLOT_NAME_TO_TYPE[slot]) for slot in slots}


def lock_section_state(char):
    """The locked pieces, customized stats, notes and summary the build details page replays on Discard and after a save."""
    structure = get_structure()
    slots = slots_for(char.game_version)
    stored = get_inclusions_dict(char)
    stored = {slot: stored.get(slot, '') for slot in slots}
    pieces = {}
    runes = locked_runes(char)
    additions = locked_additions(char)
    for slot in slots:
        item = structure.get_item_by_id(stored[slot]) if stored[slot] != '' else None
        pieces[slot] = _piece(structure, item) if item is not None else None
        if pieces[slot] is not None and slot in runes:
            pieces[slot]['dracorune'], pieces[slot]['dracorune_label'] = runes[slot]
        if pieces[slot] is not None and slot in additions:
            pieces[slot]['addition_labels'] = additions[slot]
    names = [pieces[slot]['name'] for slot in slots if pieces[slot] is not None]
    if names:
        summary = _('%(name)s: %(value)s') % {
            'name': ngettext('%(count)s locked', '%(count)s locked', len(names)) % {'count': len(names)},
            'value': ', '.join(names)}
    else:
        summary = _('None')
    overrides = {str(item_id): {str(stat_id): value for stat_id, value in stats.items()}
                 for item_id, stats in get_stat_overrides(char).items()}
    return {'pieces': pieces,
            'overrides': overrides,
            'notes': _lock_notes(char, structure, stored),
            'lifted': '',
            'summary': summary}


def lock_section(request, char):
    """The Lock items section of the build details page: no catalogue, only the build's own pieces."""
    slots = slots_for(char.game_version)
    state = lock_section_state(char)
    return {'summary': state['summary'],
            'has_emblem_slots': 'emblem1' in slots,
            'data': {'slots': slots,
                     'dracorune_slots': rune_slots(char.game_version),
                     'swap_account': swap_account(request),
                     'state': state,
                     'images': _slot_images(slots),
                     'loader': get_ajax_loader_URL(request),
                     'max_stat_value': MAX_STAT_VALUE}}

