# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Coaching / Quick Start flow: class + level + play style to a configured project."""

import pickle

from django.http import HttpResponseRedirect
from django.utils.translation import gettext as _

from chardata.build_name import quick_start_name
from chardata.create_project_view import (guest_create_refused,
                                          is_anon_cant_create,
                                          note_guest_create,
                                          project_cap_refused,
                                          wants_to_publish)
from chardata.guest_replace import guest_replace_asked
from chardata.lock_forbid import get_default_exclusions, set_exclusions_list_and_check_inclusions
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


DEFAULT_LEVELS = [20, 50, 100, 150, 180, 200]


def _locale_class_options(game_version):
    """[(key, localized_name)] sorted by name, filtered for the game version
    (no Forgelance on /dofus2/)."""
    items = [(key, str(name)) for key, name in LOCALIZED_CHARACTER_CLASSES.items()
             if key in CHARACTER_CLASSES]
    allowed = set(filter_classes_for_version([k for k, _ in items], game_version))
    items = [(k, n) for k, n in items if k in allowed]
    items.sort(key=lambda kv: kv[1])
    return items


def included_item_for(game_version, value, language=None):
    """The item a fiche asked the quick start to build around, or None.

    `value` is the `item` parameter: the item's internal id (the one the
    inclusions store), as the fiche wrote it in its link. Anything that is
    not an equipment item of THIS game version is None: an id typed by
    hand, an id from another version (they do not agree), a removed item.
    The slot is the first one of the item's type (a ring goes to ring1).
    """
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
    """The panoply a set page asked the quick start to build around, or None.

    Every piece of the set that is an equipment item of THIS game version
    takes the first free slot of its type (two rings go to ring1 and ring2).
    The level is the highest piece's: the lowest character that can wear
    the whole set. None for anything that is not a set id of this version,
    or a set with no wearable piece.
    """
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
                or not a_new_build_can_wear(item)):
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
    """Whether the new build's level and sex can wear the piece."""
    highest = piece.get('max_level')
    sexes = piece.get('sexes') or ()
    return (piece['level'] <= char.level
            and (highest is None or char.level <= highest)
            and (not sexes or (char.gender or 0) in sexes))


def level_options_for(included_level, highest_level=None):
    """(levels offered, level selected) for the quick start form.

    Without an item: the defaults, 200 selected. With one: the item's own
    level, the lowest that can wear it, then the defaults above it up to
    the highest level the item allows, and that highest level; 200 stays
    selected when it is offered, else the offered level closest to it (no
    version carries an item above 200 today, but the arithmetic does not
    depend on it).
    """
    if included_level is None:
        return DEFAULT_LEVELS, 200
    levels = [lvl for lvl in DEFAULT_LEVELS if lvl >= included_level
              and (highest_level is None or lvl <= highest_level)]
    if included_level not in levels:
        levels = sorted(levels + [included_level])
    if (highest_level is not None and highest_level > included_level
            and highest_level not in levels):
        levels = sorted(levels + [highest_level])
    return levels, (200 if 200 in levels
                    else min(levels, key=lambda lvl: abs(lvl - 200)))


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

    # A fiche of the encyclopedia sends its item along: the build will keep
    # it, so the levels below the item's are not offered.
    included = included_item_for(game_version, form.get('item'))
    # A set page sends its panoply the same way; one or the other, the
    # item first when both are given.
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
    """Create a fully configured Char + base stats. `aspects` is a set of
    smart_build aspect keys. A private build stays so whatever the account says."""
    char_class = version_class(char_class, game_version)

    char_level = max(1, min(int(char_level), 230))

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
    # Same default as the creation page: published once it is dressed, for a
    # logged in author only. This path has no form of its own (quick start,
    # and the build import), so it takes the account's setting.
    char.auto_publish = not private and wants_to_publish(request)
    char.game_version = game_version

    char.minimum_stats = pickle.dumps(level_minimums(char, aspects))
    set_char_aspects(char, aspects, True, False)
    set_exclusions_list_and_check_inclusions(char, get_default_exclusions(char))
    # Retro 1.29 has no Turquoise Dofus or prysmaradites.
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
        char_level = int(request.POST.get('char_level', 200))
    except (TypeError, ValueError):
        char_level = 200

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

    # The item the fiche asked for, locked into its slot. After create_build
    # on purpose: that call seeds the default exclusions, and an item the
    # reader explicitly asked for must win over a default that hides it,
    # which is what set_inclusions_dict_and_check_exclusions does. An item
    # outside the character's level range, or of another class, cannot be
    # worn, so it is not locked, and the form offers neither anyway.
    locked = {}
    if included is not None:
        if _fits(included, char) and _worn_by(included, char.char_class):
            locked[included['slot']] = included['id']
    elif included_set is not None:
        # A whole panoply: every piece the character can wear, each in its
        # own slot. The form starts its levels at the highest piece, so
        # normally all of them; a level posted by hand below that keeps
        # only the pieces that fit.
        for piece in included_set['pieces']:
            if _fits(piece, char) and _worn_by(piece, char.char_class):
                locked[piece['slot']] = piece['id']
    if locked:
        from chardata.lock_forbid import set_inclusions_dict_and_check_exclusions
        # The locked pieces can make the level's AP/MP out of reach
        char.minimum_stats = pickle.dumps({})
        set_inclusions_dict_and_check_exclusions(char, locked)

    return HttpResponseRedirect(version_reverse(request, 'tailoring', char.id))
