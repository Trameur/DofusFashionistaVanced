# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Create a build from a class, level and play style."""

import pickle

from django.http import HttpResponseRedirect
from django.utils.translation import gettext as _

from chardata.build_name import quick_start_name
from chardata.create_project_view import (guest_create_refused,
                                          is_anon_cant_create,
                                          note_guest_create,
                                          project_cap_refused,
                                          wants_to_publish)
from chardata.fashionista_build import MAX_LEVEL
from chardata.guest_replace import guest_replace_asked
from chardata.lock_forbid import (_every_row_of, get_default_exclusions,
                                  set_exclusions_list_and_check_inclusions)
from chardata.anon_projects import remember_anon_char
from chardata.models import Char, CharBaseStats
from chardata.new_build_defaults import apply_build_defaults
from chardata.options import initial_exo_options, set_options
from chardata.presets import (DEFAULT_STYLE, element_choices, offered_element, offered_style,
                              play_styles, style_aspects, version_class)
from chardata.smart_build import level_minimums, set_char_aspects
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.util import set_response, version_reverse
from chardata.version_compat import filter_classes_for_version
from chardata.wear_conditions import a_new_build_can_wear
from fashionistapulp.dofus_constants import (CHARACTER_CLASSES, STATS_NAMES,
                                             max_scroll_for_version)
from fashionistapulp.game_versions import main_game


DEFAULT_LEVELS = [20, 50, 100, 150, 180, MAX_LEVEL]


def _locale_class_options(game_version):
    """Return localized (key, name) pairs sorted by name."""
    items = [(key, str(name)) for key, name in LOCALIZED_CHARACTER_CLASSES.items()
             if key in CHARACTER_CLASSES]
    allowed = set(filter_classes_for_version([k for k, _ in items], game_version))
    items = [(k, n) for k, n in items if k in allowed]
    items.sort(key=lambda kv: kv[1])
    return items


def included_item_for(game_version, value, language=None):
    """Return item details and the first matching slot for an internal ID from an encyclopedia link."""
    from django.utils import translation
    from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
    from fashionistapulp.structure import get_structure, level_to_wear
    try:
        item_id = int(value)
    except (TypeError, ValueError):
        return None
    structure = get_structure(game_version)
    item = structure.get_item_by_id(item_id)
    if (item is None or getattr(item, 'removed', False)
            or not a_new_build_can_wear(item)):
        return None
    type_name = structure.get_type_name_by_id(item.type)
    slot = next((s for s, t in SLOT_NAME_TO_TYPE.items() if t == type_name),
                None)
    if slot is None:
        return None
    language = language or (translation.get_language() or 'en')[:2]
    return {'id': item.id,
            'name': structure.get_item_name_in_language(item, language) or item.name,
            'level': level_to_wear(item),
            'max_level': getattr(item, 'max_level', None),
            'sexes': tuple(getattr(item, 'sexes', ())),
            'classes': tuple(getattr(item, 'classes', ())),
            'type_name': type_name,
            'slot': slot}


def included_set_for(game_version, value, language=None):
    """Return set details and slotted pieces for an internal ID, with the highest piece level."""
    from django.utils import translation
    from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
    from fashionistapulp.structure import get_structure, level_to_wear
    try:
        set_id = int(value)
    except (TypeError, ValueError):
        return None
    structure = get_structure(game_version)
    item_set = structure.get_set_by_id(set_id)
    if item_set is None:
        return None
    language = language or (translation.get_language() or 'en')[:2]
    taken = set()
    pieces = []
    for item_id in getattr(item_set, 'items', None) or []:
        item = structure.get_item_by_id(item_id)
        if (item is None or getattr(item, 'removed', False)
                or not a_new_build_can_wear(item)
                or item_id in _every_row_of(structure, [piece['id'] for piece in pieces])):
            continue
        type_name = structure.get_type_name_by_id(item.type)
        slot = next((s for s, t in SLOT_NAME_TO_TYPE.items()
                     if t == type_name and s not in taken), None)
        if slot is None:
            continue
        taken.add(slot)
        pieces.append({'id': item.id,
                       'name': structure.get_item_name_in_language(item, language) or item.name,
                       'level': level_to_wear(item),
                       'max_level': getattr(item, 'max_level', None),
                       'sexes': tuple(getattr(item, 'sexes', ())),
                       'classes': tuple(getattr(item, 'classes', ())),
                       'slot': slot})
    if not pieces:
        return None
    names = getattr(item_set, 'localized_names', None) or {}
    return {'id': item_set.id,
            'name': names.get(language) or names.get('en') or item_set.name,
            'level': max(piece['level'] for piece in pieces),
            'count': len(pieces),
            'pieces': pieces}


def _worn_by(piece, char_class):
    return not piece['classes'] or char_class in piece['classes']


def _fits(piece, char):
    highest = piece.get('max_level')
    sexes = piece.get('sexes') or ()
    return (piece['level'] <= char.level
            and (highest is None or char.level <= highest)
            and (not sexes or (char.gender or 0) in sexes))


def level_options_for(included_level, highest_level=None):
    """Return (offered levels, selected level)."""
    if included_level is None:
        return DEFAULT_LEVELS, MAX_LEVEL
    levels = [lvl for lvl in DEFAULT_LEVELS if lvl >= included_level
              and (highest_level is None or lvl <= highest_level)]
    if included_level not in levels:
        levels = sorted(levels + [included_level])
    if (highest_level is not None and highest_level > included_level
            and highest_level not in levels):
        levels = sorted(levels + [highest_level])
    return levels, min(levels, key=lambda lvl: abs(lvl - MAX_LEVEL))


def coaching(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    form = request.GET
    error = None
    if request.method == 'POST':
        element = offered_element(request.POST.get('element'))
        if element is not None:
            return _create_from_coaching(request, game_version, element)
        form = request.POST
        error = _('Pick an element for this build.')

    included = included_item_for(game_version, form.get('item'))
    included_set = (None if included is not None
                    else included_set_for(game_version, form.get('set')))
    floor = ceiling = None
    if included is not None:
        floor = included['level']
        ceiling = included['max_level']
    elif included_set is not None:
        floor = included_set['level']
        ceilings = [piece['max_level'] for piece in included_set['pieces']
                    if piece['max_level'] is not None]
        ceiling = min(ceilings) if ceilings else None
    level_options, selected_level = level_options_for(floor, ceiling)
    class_options = _locale_class_options(game_version)
    if included is not None and included['classes']:
        class_options = ([option for option in class_options
                          if option[0] in included['classes']]
                         or class_options)

    if error is not None:
        selected_level = _posted_level(form, level_options, selected_level)

    response = set_response(request,
                            'chardata/coaching.html',
                            {'class_options': class_options,
                             'level_options': level_options,
                             'selected_level': selected_level,
                             'selected_class': form.get('char_class') if error else None,
                             'selected_style': form.get('play_style') if error else None,
                             'included_item': included,
                             'included_set': included_set,
                             'play_styles': play_styles(game_version),
                             'element_choices': element_choices(),
                             'error': error,
                             'publish_default': wants_to_publish(request),
                             'login_problem': is_anon_cant_create(request)})
    if error is not None:
        response.status_code = 400
    return response


def _posted_level(form, level_options, selected_level):
    try:
        level = int(form.get('char_level'))
    except (TypeError, ValueError):
        return selected_level
    return level if level in level_options else selected_level


def create_build(request, char_class, char_level, aspects, game_version, name=None,
                 gender=0, private=False):
    """Use smart_build keys for aspects."""
    char_class = version_class(char_class, game_version)

    char_level = max(1, min(int(char_level), MAX_LEVEL))

    char = Char()
    if not request.user.is_anonymous:
        char.owner = request.user
    char.name = name or quick_start_name(char_class, char_level)
    char.char_name = ''
    char.gender = gender
    char.char_class = char_class
    char.char_build = ''
    char.level = char_level
    char.minimum_stats = pickle.dumps({})
    char.stats_weight = pickle.dumps({})
    char.options = pickle.dumps({})
    char.link_shared = False
    # Quick start and build import use the account's publication setting.
    char.auto_publish = not private and wants_to_publish(request)
    char.game_version = game_version

    char.minimum_stats = pickle.dumps(level_minimums(char, aspects))
    set_char_aspects(char, aspects, True, False)
    set_exclusions_list_and_check_inclusions(char, get_default_exclusions(char))
    # Quick start disables the Turquoise Dofus and prysmaradite options on Retro.
    modern = main_game(game_version) != 'retro'
    # Retro shields only work in PvP.
    shields = main_game(game_version) != 'retro' or 'pvp' in aspects
    options = initial_exo_options(game_version, char_level)
    options.update({'turq_dofus': modern and char_level >= 199,
                    'dragoturkey': True,
                    'rhineetle': True,
                    'seemyool': True,
                    'prysmaradite': modern and char_level >= 200,
                    'shields': shields})
    set_options(char, options)
    char.save()

    full_scroll = max_scroll_for_version(char.game_version, char.level)
    for stat_name, _localized in STATS_NAMES:
        CharBaseStats.objects.create(char=char, stat=stat_name,
                                     scrolled_value=full_scroll,
                                     total_value=full_scroll)

    if request.user.is_anonymous:
        remember_anon_char(request, char)

    return char


def _create_from_coaching(request, game_version, element):
    refused = (guest_create_refused(request) or project_cap_refused(request, game_version)
               or guest_replace_asked(request, game_version))
    if refused is not None:
        return refused

    char_class = version_class(request.POST.get('char_class', ''), game_version)

    try:
        char_level = int(request.POST.get('char_level', MAX_LEVEL))
    except (TypeError, ValueError):
        char_level = MAX_LEVEL

    style = offered_style(request.POST.get('play_style', DEFAULT_STYLE), game_version)

    aspects = style_aspects(style, element)
    included = included_item_for(game_version, request.POST.get('item'))
    included_set = (None if included is not None
                    else included_set_for(game_version, request.POST.get('set')))
    pieces = ([included] if included is not None
              else included_set['pieces'] if included_set is not None else [])
    gender = next((piece['sexes'][0] for piece in pieces if piece['sexes']), 0)
    char = create_build(request, char_class, char_level, aspects, game_version,
                        gender=gender)
    apply_build_defaults(request, char)
    note_guest_create(request)

    locked = {}
    if included is not None:
        if _fits(included, char) and _worn_by(included, char.char_class):
            locked[included['slot']] = included['id']
    elif included_set is not None:
        for piece in included_set['pieces']:
            if _fits(piece, char) and _worn_by(piece, char.char_class):
                locked[piece['slot']] = piece['id']
    if locked:
        from chardata.lock_forbid import set_inclusions_dict_and_check_exclusions
        char.minimum_stats = pickle.dumps({})
        set_inclusions_dict_and_check_exclusions(char, locked)

    return HttpResponseRedirect(version_reverse(request, 'tailoring', char.id))
