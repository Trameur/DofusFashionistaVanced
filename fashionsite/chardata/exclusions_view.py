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

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.views.decorators.http import require_POST, require_safe
from django.utils import translation
from django.utils.cache import patch_cache_control
from django.utils.translation import gettext, gettext_lazy, ngettext

import json
import re

from chardata import resource_ban
from chardata.data_versions import current_data_version
from chardata.lock_forbid import (_every_row_of, _item_id_to_local_or_name, add_items_to_exclusions,
                                  get_all_exclusions_ids, get_all_exclusions_with_names,
                                  get_default_exclusions, get_inclusions_dict,
                                  remove_items_from_exclusions,
                                  set_exclusions_list_and_check_inclusions)
from chardata.options import DOFUS_OPTIONS, get_available_options
from chardata.setup_options import edit_options_state
from chardata.translation_util import localized_stat_name
from chardata.build_saves import locks_the_build
from chardata.util import (get_char_or_raise, HttpResponseJson, redirect_to_build_section,
                           remove_cache_for_char)
from fashionistapulp.dofus_constants import TYPE_NAMES, type_names_for
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language


FORBID_GROUP_FIELD = 'setup_forbids'
FORBID_ADD_FIELD = 'forbid_add'
FORBID_REMOVE_FIELD = 'forbid_remove'
RESOURCE_ADD_FIELD = 'resource_add'
RESOURCE_REMOVE_FIELD = 'resource_remove'
CATALOGUE_CACHE_ENTRIES = 40
CATALOGUE_CACHE_SECONDS = 3600
_STAMP = re.compile(r'[0-9A-Za-z._+-]{1,40}')

TYPE_COLUMNS = [
    [{'id': 'Weapon', 'name': gettext_lazy('Weapon')}, 
     {'id': 'Shield', 'name': gettext_lazy('Shield')},
     {'id': 'Hat', 'name': gettext_lazy('Hat')}, 
     {'id': 'Cloak', 'name': gettext_lazy('Cloak')},
     {'id': 'Pet', 'name': gettext_lazy('Pet')}],
    [{'id': 'Amulet', 'name': gettext_lazy('Amulet')}, 
     {'id': 'Ring', 'name': gettext_lazy('Ring')},
     {'id': 'Boots', 'name': gettext_lazy('Boots')}, 
     {'id': 'Belt', 'name': gettext_lazy('Belt')},
     {'id': 'Dofus', 'name': gettext_lazy('Dofus')}]
]


def _type_columns(game_version):
    """TYPE_COLUMNS, the version's extra slot types at the end of the last column."""
    extra = [{'id': type_name, 'name': gettext_lazy(type_name)}
             for type_name in type_names_for(game_version)
             if type_name not in TYPE_NAMES]
    return TYPE_COLUMNS[:-1] + [TYPE_COLUMNS[-1] + extra] if extra else TYPE_COLUMNS


def _localized(label, language):
    if not label:
        return ''
    with translation.override(language):
        return gettext(label)


def _stats_text(structure, item, language):
    """What the piece gives, short. The last thing that can tell two pieces
    apart: if their values matched too they would be one piece."""
    parts = []
    with translation.override(language):
        for stat_id, value in (item.stats or ())[:3]:
            stat = structure.get_stat_by_id(stat_id)
            if stat is None:
                continue
            parts.append('%+d %s'
                         % (value, localized_stat_name(stat.name,
                                                       structure.game_version)))
    return ', '.join(parts)


def _what_could_tell_them_apart(structure, item, language):
    """The marks a label can add, in the order a reader would look for them."""
    type_name = _localized(structure.get_type_name_by_id(item.type), language)
    marks = ['%s | %s %s'
             % (type_name, _localized('Lvl.', language), item.level)]
    item_set = (structure.get_set_by_id(item.set)
                if item.set is not None else None)
    if item_set is not None:
        marks.append(item_set.localized_names.get(language, item_set.name))
    marks.append(item.name)
    marks.append(_stats_text(structure, item, language))
    return [mark for mark in marks if mark]


def _one_door_per_piece(structure, language, forbiddable_id):
    """{what the reader types: every piece id that door closes}.

    A door is a name the reader can type into the forbid box. The page used to
    receive a plain {name: id} map, so two different pieces sharing a name in
    his language overwrote each other and one of them had no door at all: 45
    pieces on Dofus 2 in Spanish, 66 on Retro. And 20 of the Retro collisions
    are one ring per set, which a player picks between every day.

    Each piece now gets its own door, and the door says what separates it from
    its namesake: its type and level, then its set, then the name Ankama gives
    it, then what it carries. Pieces that even those four cannot separate are
    indistinguishable to this reader, so they share one door that closes every
    one of them rather than a row he cannot choose between.
    """
    def door(item_ids):
        # One number when the door closes one piece, a list when it closes
        # several: the page carries one of these per catalogue entry, and the
        # brackets alone cost 8 to 12 kB on every load.
        return item_ids[0] if len(item_ids) == 1 else item_ids

    # An item gated behind alternative conditions ships as several rows under
    # one name: the Gelano is one ring the reader forbids once, not two. The
    # suite caught this one; the catalogue's repeated rows are the other way a
    # piece spans several ids.
    or_families = structure.get_available_or_items()

    def which_piece(item):
        family = or_families.get(item.or_name)
        if family is not None and len(family) > 1:
            return ('or', item.or_name)
        rows = structure.get_rows_of_the_same_item(item.id)
        return min(rows) if rows else item.id

    doors = {}
    for name, item_ids in structure.get_all_unique_items_ids_by_name(
            language).items():
        pieces = {}
        for item_id in item_ids:
            item = structure.get_item_by_id(item_id)
            if item is None:
                continue
            pieces.setdefault(which_piece(item), []).append(item)
        if len(pieces) < 2:
            # One id per piece is enough: the solver closes the other rows of
            # the same piece by itself.
            doors[name] = door([forbiddable_id(item_ids[0])])
            continue
        marks = {key: _what_could_tell_them_apart(structure, items[0], language)
                 for key, items in pieces.items()}
        labels = None
        for depth in range(1, 1 + max(len(mark) for mark in marks.values())):
            candidate = {key: '%s (%s)' % (name, ' | '.join(mark[:depth]))
                         for key, mark in marks.items()}
            if len(set(candidate.values())) == len(candidate):
                labels = candidate
                break
        if labels is None:
            doors[name] = door([forbiddable_id(items[0].id)
                               for items in pieces.values()])
            continue
        for key, label in labels.items():
            doors[label] = door([forbiddable_id(pieces[key][0].id)])
    return doors


class _ForbiddableId:
    """Maps a piece id to the row of its or_name the page draws, itself when none; picklable with its structure."""

    def __init__(self, structure, all_items):
        self.structure = structure
        self.forbiddable_ids = set(all_items)
        self.or_name_to_forbiddable = {}
        for item_id in all_items:
            item = structure.get_item_by_id(item_id)
            if item is not None:
                self.or_name_to_forbiddable.setdefault(item.or_name, item_id)

    def __call__(self, item_id):
        if item_id is None or item_id in self.forbiddable_ids:
            return item_id
        item = self.structure.get_item_by_id(item_id)
        alt = (self.or_name_to_forbiddable.get(item.or_name)
               if item is not None else None)
        return alt if alt is not None else item_id


def _forbiddable_id_of(structure, all_items):
    """The function mapping a piece id to the row of its or_name the page draws, itself when none."""
    return _ForbiddableId(structure, all_items)


def _forbiddable_id_for(structure):
    """Cached on the structure itself, so it goes when invalidate_structure drops it."""
    cached = vars(structure).get('_forbiddable_id_cache')
    if cached is None:
        cached = _forbiddable_id_of(structure, structure.get_all_unique_items_ids_with_type())
        structure._forbiddable_id_cache = cached
    return cached


def _exclusions_the_page_draws(char, language, forbiddable_id, all_items):
    """The stored exclusions named, each on the row the page can draw, in stored order, once."""
    entries, seen = [], set()
    for entry in get_all_exclusions_with_names(char, language):
        item_id = forbiddable_id(int(entry['id']))
        item = get_structure().get_item_by_id(item_id)
        if item is not None and item.removed:
            continue
        if item_id not in seen:
            seen.add(item_id)
            entries.append(dict(entry, id=item_id, type=all_items.get(item_id)))
    return entries


def _total_text(total):
    if not total:
        return ''
    return ngettext('In all, these resources forbid %(count)s item at your level.',
                    'In all, these resources forbid %(count)s items at your level.',
                    total) % {'count': total}


def _page_state(char, structure, language, forbiddable_id):
    """{items, resources, total_text}: what the page draws and what a save answers."""
    resources, total = resource_ban.ban_state(char, structure, language)
    all_items = structure.get_all_unique_items_ids_with_type()
    return {'items': _exclusions_the_page_draws(char, language, forbiddable_id, all_items),
            'resources': resources,
            'total_text': _total_text(total)}


def _catalogue_stamp(game_version):
    return re.sub(r'[^0-9A-Za-z._+-]', '_', current_data_version(game_version))[:40] or '0'


def _catalogue_bodies(structure):
    return vars(structure).setdefault('_forbid_catalogue_cache', {})


def _catalogue_body(structure, language, data_version):
    """The forbid catalogue as JSON bytes, kept on the structure by language and data version."""
    bodies = _catalogue_bodies(structure)
    key = (language, data_version)
    body = bodies.get(key)
    if body is None:
        if len(bodies) >= CATALOGUE_CACHE_ENTRIES:
            bodies.clear()
        body = bodies[key] = _build_catalogue_body(structure, language)
    return body


def _build_catalogue_body(structure, language):
    """It depends on the version, the language and the data, never on a build."""
    all_items = structure.get_all_unique_items_ids_with_type()
    forbiddable_id = _forbiddable_id_for(structure)

    doors = _one_door_per_piece(structure, language, forbiddable_id)
    # A set is forbidden through the plain name of each of its pieces, which
    # is what get_complete_sets_list hands out. A plain name that is still a
    # door needs no entry here, so this map only carries the few that lost
    # their key to a qualified label: a handful per language, not a second
    # copy of the whole catalogue.
    ids_by_plain_name = {
        name: [forbiddable_id(item_id) for item_id in item_ids]
        for name, item_ids
        in structure.get_all_unique_items_ids_by_name(language).items()
        if name not in doors}

    all_names = {set_name: None for set_name in structure.get_set_names(language)}
    all_names.update(doors)

    return json.dumps({
        'items': all_items,
        'names': all_names,
        'plain_names': ids_by_plain_name,
        'sets': structure.get_complete_sets_list(language),
        'resources': resource_ban.picker_index(structure.game_version, language),
    }, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


@require_safe
def forbid_catalogue(request):
    stamp = request.GET.getlist('v')
    if set(request.GET) != {'v'} or len(stamp) != 1 or not _STAMP.fullmatch(stamp[0]):
        return JsonResponse({'error': 'invalid'}, status=400)
    structure = get_structure()
    # Unprefixed, the language would come from the cookie or the header, which a
    # public cache does not see: the URL alone names the language.
    prefixed = translation.get_language_from_path(request.path_info)
    with translation.override(translation.get_language() if prefixed else settings.LANGUAGE_CODE):
        body = _catalogue_body(structure, get_supported_language(),
                               current_data_version(structure.game_version))
    response = HttpResponse(body, content_type='application/json')
    patch_cache_control(response, public=True, max_age=CATALOGUE_CACHE_SECONDS)
    return response


def exclusions(request, char_id):
    return redirect_to_build_section(request, char_id, 'forbids')


@require_POST
@locks_the_build
def exclusions_post(request, char_id):
    char = get_char_or_raise(request, char_id)
    
    # A missing list used to raise out of the view, and a list that is not a
    # list of numbers used to raise out of json or int: three 500s for a request
    # the page never sends and a stale tab does.
    exclusions_string = request.POST.get('exclusions', None)
    if exclusions_string is None:
        return HttpResponseBadRequest('exclusions list not received')
    try:
        exclusions = json.loads(exclusions_string)
        if not isinstance(exclusions, list):
            raise ValueError
        actual_exclusions = [int(iditem) for iditem in exclusions]
    except (TypeError, ValueError, OverflowError, RecursionError):
        return HttpResponseBadRequest('exclusions list not understood')
    resources = _posted_resources(request)
    if resources is False:
        return HttpResponseBadRequest('resources list not understood')
    structure = get_structure()
    all_items = structure.get_all_unique_items_ids_with_type()
    forbiddable_id = _forbiddable_id_for(structure)
    stored = dict.fromkeys(get_all_exclusions_ids(char))
    posted = dict.fromkeys(item_id for item_id in actual_exclusions
                           if forbiddable_id(item_id) in all_items or item_id in stored)
    kept_unseen = [item_id for item_id in stored
                   if forbiddable_id(item_id) not in all_items and item_id not in posted]
    saved = list(posted) + kept_unseen
    if set(saved) != set(stored):
        set_exclusions_list_and_check_inclusions(char, saved)
    if resources is not None:
        resource_ban.set_banned_resource_keys(
            char, resources, kept=resource_ban.keys_the_version_does_not_know(char))

    language = get_supported_language()
    if resources is None:
        return HttpResponseJson(json.dumps(
            _exclusions_the_page_draws(char, language, forbiddable_id, all_items)))
    return HttpResponseJson(json.dumps(
        _page_state(char, structure, language, forbiddable_id)))


@require_POST
@locks_the_build
def exclusions_reset(request, char_id):
    """Sets the build's forbidden items back to the list a new build of its version gets; resources stay."""
    char = get_char_or_raise(request, char_id)
    locks_before = get_inclusions_dict(char)
    with transaction.atomic():
        set_exclusions_list_and_check_inclusions(char, get_default_exclusions(char))
    remove_cache_for_char(char.id)
    answer = {'forbids': forbid_section_state(char), 'more': edit_options_state(char)}
    if get_inclusions_dict(char) != locks_before:
        from chardata.inclusions_view import lock_section_state
        answer['locks'] = lock_section_state(char)
    return JsonResponse(answer)


def _posted_resources(request):
    """None when the field is absent, False when unreadable, else the keys the version knows."""
    raw = request.POST.get('resources', None)
    if raw is None:
        return None
    try:
        posted = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    if (not isinstance(posted, list) or len(posted) > resource_ban.MAX_BANNED_RESOURCES
            or not all(resource_ban.is_resource_key(key) for key in posted)):
        return False
    return resource_ban.known_keys(posted, get_structure().game_version)


def _posted_item_id(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def store_forbid_differences(char, added, removed):
    """Forbids the added pieces and allows the removed ones, every other stored forbid kept; True when an added id is no piece of the version."""
    structure = get_structure()
    all_items = structure.get_all_unique_items_ids_with_type()
    forbiddable_id = _forbiddable_id_for(structure)
    refused = False
    adds = []
    for value in added:
        item_id = _posted_item_id(value)
        if (item_id is None or structure.get_item_by_id(item_id) is None
                or forbiddable_id(item_id) not in all_items):
            refused = True
            continue
        adds.append(forbiddable_id(item_id))
    removes = [item_id for item_id in map(_posted_item_id, removed) if item_id is not None]
    both = set(adds) & {forbiddable_id(item_id) for item_id in removes}
    remove_items_from_exclusions(char, [item_id for item_id in removes
                                        if forbiddable_id(item_id) not in both])
    forbidden = _every_row_of(structure, get_all_exclusions_ids(char))
    new = []
    for item_id in adds:
        if item_id in both or item_id in new or _every_row_of(structure, [item_id]) & forbidden:
            continue
        new.append(item_id)
    add_items_to_exclusions(char, new)
    return refused


def store_resource_differences(char, added, removed):
    """Bans the added resources up to the cap and lifts the removed ones; (unknown keys posted, cap reached)."""
    removed = {key for key in removed if resource_ban.is_resource_key(key)}
    well_formed = [key for key in added if resource_ban.is_resource_key(key)]
    known = resource_ban.known_keys(well_formed, get_structure().game_version)
    unknown = len(known) < len(added)
    stored = resource_ban.banned_resource_keys(char)
    wanted = [key for key in stored if key not in removed or key in known]
    capped = False
    for key in known:
        if key in removed or key in wanted:
            continue
        if len(wanted) >= resource_ban.MAX_BANNED_RESOURCES:
            capped = True
            continue
        wanted.append(key)
    if set(wanted) != set(stored):
        resource_ban.set_banned_resource_keys(
            char, wanted, kept=resource_ban.keys_the_version_does_not_know(char))
    return unknown, capped


def apply_edit_forbid_group(char, post):
    """The build details page's Forbid items section: only the pieces and resources it marked; the notes of what it refused."""
    groups = set(post.getlist(FORBID_GROUP_FIELD))
    notes = []
    if 'items' in groups and store_forbid_differences(
            char, post.getlist(FORBID_ADD_FIELD), post.getlist(FORBID_REMOVE_FIELD)):
        notes.append(gettext('Item not found'))
    if 'resources' in groups:
        unknown, capped = store_resource_differences(
            char, post.getlist(RESOURCE_ADD_FIELD), post.getlist(RESOURCE_REMOVE_FIELD))
        if unknown:
            notes.append(gettext('Resource not found'))
        if capped:
            notes.append(gettext('You can forbid at most %(count)s resources.')
                         % {'count': resource_ban.MAX_BANNED_RESOURCES})
    return notes


def _forbid_summary(items, resources):
    parts = []
    if items:
        parts.append(ngettext('%(count)s item forbidden', '%(count)s items forbidden', items)
                     % {'count': items})
    if resources:
        parts.append(ngettext('%(count)s forbidden resource', '%(count)s forbidden resources',
                              resources) % {'count': resources})
    return ', '.join(parts) or gettext('None')


def forbid_section_state(char):
    """The forbidden pieces, resources and summary the build details page replays on Discard and after a save."""
    structure = get_structure()
    state = _page_state(char, structure, get_supported_language(), _forbiddable_id_for(structure))
    state['summary'] = _forbid_summary(sum(1 for entry in state['items'] if entry['type']),
                                       len(state['resources']))
    state['notes'] = []
    return state


def _dofus_boxes(structure, language):
    """{Options box key: the piece the Forbid items section draws for it}."""
    all_items = structure.get_all_unique_items_ids_with_type()
    forbiddable_id = _forbiddable_id_for(structure)
    boxes = {}
    for entry in get_available_options()['dofuses']:
        item = structure.get_item_by_name(DOFUS_OPTIONS[entry['key']])
        if item is None:
            continue
        item_id = forbiddable_id(item.id)
        boxes[entry['key']] = {'id': item_id,
                               'name': _item_id_to_local_or_name(item_id, language),
                               'type': all_items.get(item_id)}
    return boxes


def forbid_section(char, state):
    """The Forbid items section of the build details page; its forbids start from the page state, the catalogue is fetched on the first search."""
    structure = get_structure()
    return {'summary': state['summary'],
            'type_columns': _type_columns(char.game_version),
            'data': {'dofus': _dofus_boxes(structure, get_supported_language()),
                     'stamp': _catalogue_stamp(char.game_version),
                     'icon_base': resource_ban.icon_url_base(char.game_version),
                     'max_resources': resource_ban.MAX_BANNED_RESOURCES}}
