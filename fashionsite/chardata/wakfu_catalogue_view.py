# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu encyclopedia pages beyond items: sets, sublimations, runes, states, pets, mounts."""

from itertools import accumulate

from django.core.paginator import Paginator
from django.http import Http404, HttpResponsePermanentRedirect
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext, gettext_noop

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_counted
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_encyclopedia_view as items_view
from chardata import wakfu_official_links
from chardata import wakfu_sidekicks_data as sidekicks_data
from chardata.image_store import RETRO_PLACEHOLDER, _static_exists
from chardata.pagination import pagination_items
from chardata.util import safe_int, set_response
from chardata.wakfu_encyclopedia_links import (detail_path, families, family_name,
                                               linked_lines, slug_of, state_targets)
from fashionistapulp.translation import SUPPORTED_LANGUAGES, get_supported_language
from fashionistapulp.wakfu_runes import BLUE, GREEN, RED
from static_s3.templatetags.static_s3 import static

SITE_ORIGIN = items_view.SITE_ORIGIN
STATE_PICTURE = 'chardata/states/wakfu/%s.webp'
COLOUR_NAMES = {RED: gettext_noop('Red'), GREEN: gettext_noop('Green'), BLUE: gettext_noop('Blue')}
KIND_NAMES = {'normal': gettext_noop('Normal'), 'epic': gettext_noop('Epic'),
              'relic': gettext_noop('Relic')}
PATTERN_KEYS = ('colour1', 'colour2', 'colour3')
FILTER_KEYS = ('kind', 'colour') + PATTERN_KEYS
# Where the name of a page is read in every language
NAME_TABLES = {
    'encyclopedia_set': ('client_set_names', 'item_set'),
    'encyclopedia_rune': ('shard_names', 'shard'),
    'encyclopedia_state': ('state_texts', 'state'),
    'encyclopedia_sidekick': ('client_monster_names', 'monster'),
}
INTRODUCTIONS = {
    'encyclopedia_sets': gettext_noop(
        'Every Wakfu set: its pieces, its levels and the total they give together.'),
    'encyclopedia_sublimations': gettext_noop(
        'Every Wakfu sublimation, with the socket colours it needs, its levels and its effect.'),
    'encyclopedia_runes': gettext_noop(
        'Every Wakfu rune: its colour, its value at each level and where it counts double.'),
    'encyclopedia_states': gettext_noop(
        'The Wakfu states that items and sublimations apply, with their effects.'),
    'encyclopedia_pets': gettext_noop('Every Wakfu pet and its bonuses at the highest level.'),
    'encyclopedia_mounts': gettext_noop(
        'Every Wakfu mount and its bonuses at the highest level.'),
    'encyclopedia_sidekicks': gettext_noop(
        'Every Wakfu sidekick: its spells at each level, its equipment slots and its item.'),
}

LIST_TITLES = {
    'encyclopedia_sublimations': gettext_noop('Wakfu Sublimations List and Sockets'),
    'encyclopedia_runes': gettext_noop('Wakfu Runes: Values by Level'),
}
LIST_DESCRIPTIONS = {
    'encyclopedia_sublimations': gettext_noop(
        'The list of Wakfu sublimations: the socket colours each one needs, its levels and '
        'its effect. Search by name and open one for the details.'),
    'encyclopedia_runes': gettext_noop(
        'Every Wakfu rune: its colour, its value at each level and the pieces where it counts '
        'double. Handy when you plan your enchantment.'),
}
DETAIL_TITLES = {
    'encyclopedia_set': gettext_noop('%(name)s, Wakfu set'),
    'encyclopedia_sublimation': gettext_noop('%(name)s, Wakfu sublimation'),
    'encyclopedia_rune': gettext_noop('%(name)s, Wakfu rune'),
    'encyclopedia_state': gettext_noop('%(name)s, Wakfu state'),
    'encyclopedia_sidekick': gettext_noop('%(name)s, Wakfu sidekick'),
}


def _names(route, ident):
    if route == 'encyclopedia_sublimation':
        return catalogue_data.sublimation_names(ident)
    return catalogue_data.names_of(*NAME_TABLES[route], ident)


def _detail_urls(route, ident):
    names = _names(route, ident)
    urls = {}
    for language in SUPPORTED_LANGUAGES:
        with translation.override(language):
            urls[language] = SITE_ORIGIN + detail_path(
                route, ident, items_view._name_in(names, language))
    return urls


def _list_urls(route):
    urls = {}
    for language in SUPPORTED_LANGUAGES:
        with translation.override(language):
            urls[language] = SITE_ORIGIN + reverse('wakfu:' + route)
    return urls


def _game_text_lang(language):
    return (items_view.GAME_TEXT_LANGUAGE
            if language in items_view.ENGLISH_ONLY_LANGUAGES else '')


def _state_picture(picture):
    path = STATE_PICTURE % picture
    if picture and _static_exists(path):
        return static(path), False
    return static(RETRO_PLACEHOLDER), True


def _pattern(colours):
    return [{'id': one, 'name': gettext(COLOUR_NAMES[one])} for one in colours]


def _steps(steps, states, language):
    return [{'first': one.first, 'last': one.last,
             'lines': linked_lines(one.lines, states, language)} for one in steps]


def _plain_lines(lines):
    return [{'text': line.text, 'negative': line.text.startswith('-')} for line in lines]


def _breadcrumbs(language, route, urls, name=None):
    crumbs = [('Dofus Fashionista', SITE_ORIGIN + '/'),
              (gettext('Wakfu Encyclopedia'), items_view._list_urls()[language])]
    if name is None:
        crumbs.append((family_name(route), urls[language]))
    else:
        crumbs.append((family_name(route), _list_urls(route)[language]))
        crumbs.append((name, urls[language]))
    return items_view._breadcrumb_jsonld(crumbs)


def _level_span(entry):
    if entry.min_level == entry.max_level:
        return gettext('Level %(level)s') % {'level': entry.min_level}
    return gettext('Levels %(low)s to %(high)s') % {
        'low': entry.min_level, 'high': entry.max_level}


def _state_span(entry):
    return gettext('Up to level %(level)s') % {'level': entry.max_level}


def _sublimation_colours(entry):
    return ', '.join(one['name'] for one in _pattern(entry.colours))


def _told_apart(entry, entries, *marks):
    """The name, with the first mark no namesake of the family shares."""
    namesakes = [one for one in entries if one.name == entry.name and one.id != entry.id]
    if namesakes:
        for mark in marks:
            own = mark(entry)
            if own and own not in [mark(one) for one in namesakes]:
                return '%s (%s)' % (entry.name, own)
    return entry.name


def _list_context(request, route, found, card):
    """What every list page shows: one page of cards, its links and its addresses."""
    language = get_supported_language()
    query = request.GET
    page = Paginator(found, items_view.PAGE_SIZE).get_page(query.get('page', 1))
    page.object_list = [card(one) for one in page.object_list]
    without_page = query.copy()
    without_page.pop('page', None)
    prefix = without_page.urlencode()
    urls = _list_urls(route)
    return {
        'route': route,
        'families': families(route),
        'family_name': family_name(route),
        'introduction': gettext(INTRODUCTIONS[route]),
        'list_title': gettext(LIST_TITLES[route]) if route in LIST_TITLES else '',
        'list_description': gettext(LIST_DESCRIPTIONS.get(route, INTRODUCTIONS[route])),
        'items_page': page,
        'page_links': pagination_items(page),
        'items_count': len(found),
        'search_text': (query.get('q') or '').strip(),
        'page_query_prefix': prefix + '&' if prefix else '',
        'clear_url': reverse('wakfu:' + route),
        'game_text_lang': _game_text_lang(language),
        'canonical_url': items_view._list_canonical(request, urls[language], page,
                                                    FILTER_KEYS),
        'alternate_urls': urls,
        'hreflang_urls': urls,
        'breadcrumb_jsonld': _breadcrumbs(language, route, urls),
    }


def _detail_context(route, list_route, ident, name, title_name=None):
    language = get_supported_language()
    urls = _detail_urls(route, ident)
    return {
        'name': name,
        'detail_title': gettext(DETAIL_TITLES[route]) % {'name': title_name or name},
        'families': families(list_route),
        'list_name': family_name(list_route),
        'list_url': reverse('wakfu:' + list_route),
        'game_text_lang': _game_text_lang(language),
        'canonical_url': urls[language],
        'alternate_urls': urls,
        'hreflang_urls': urls,
        'breadcrumb_jsonld': _breadcrumbs(language, list_route, urls, name),
    }


def _moved(request, route, ident, name, slug):
    """The permanent redirect to the address that holds the right name, None when it does."""
    if (slug or '') == slug_of(name):
        return None
    target = detail_path(route, ident, name)
    if request.META.get('QUERY_STRING'):
        target = '%s?%s' % (target, request.META['QUERY_STRING'])
    return HttpResponsePermanentRedirect(target)


def _choice(value, allowed):
    value = safe_int(value, None)
    return value if value in allowed else None


def _colour_options():
    return [{'value': one, 'label': gettext(name)} for one, name in COLOUR_NAMES.items()]


def sets(request):
    language = get_supported_language()
    idx = data.index(language)
    query = request.GET
    min_level = safe_int(query.get('min_level'), None)
    max_level = safe_int(query.get('max_level'), None)
    found = catalogue_data.filter_sets(idx.sets, query.get('q') or '', min_level, max_level)
    first_piece = {}
    for one in idx.items:
        if one.set_id is not None:
            first_piece[one.set_id] = one

    def card(entry):
        piece = first_piece[entry.id]
        image_url, is_placeholder = items_view._picture(piece.name, piece.gfx)
        return {'name': entry.name, 'url': detail_path('encyclopedia_set', entry.id, entry.name),
                'image_url': image_url, 'picture_is_placeholder': is_placeholder,
                'min_level': entry.min_level, 'max_level': entry.max_level,
                'has_levels': True, 'pieces': entry.size}
    context = _list_context(request, 'encyclopedia_sets', found, card)
    context.update({
        'min_level': '' if min_level is None else min_level,
        'max_level': '' if max_level is None else max_level,
        'top_level': idx.items[0].level if idx.items else 0,
        'level_filter': True,
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html', context)


def set_page(request, set_id, slug=None):
    language = get_supported_language()
    detail = data.set_detail(int(set_id), language)
    if detail is None:
        raise Http404('no such set')
    moved = _moved(request, 'encyclopedia_set', detail.id, detail.name, slug)
    if moved:
        return moved
    idx = data.index(language)
    lines = data.card_lines([one.id for one in detail.pieces], language)
    type_names, rarity_names = dict(idx.types), dict(idx.rarities)
    pieces = [items_view._card(one, lines[one.id], type_names, rarity_names)
              for one in detail.pieces]
    entry = idx.sets_by_id[detail.id]
    context = _detail_context('encyclopedia_set', 'encyclopedia_sets', detail.id, detail.name,
                              _told_apart(entry, idx.sets, _level_span))
    context.update({
        'entry': entry,
        'pieces': pieces,
        'other_count': detail.other_count,
        'total': catalogue_data.set_total(detail.pieces, language),
        'bonuses': detail.bonuses,
        'image_url': pieces[0]['image_url'],
        'picture_is_placeholder': pieces[0]['picture_is_placeholder'],
        'official_url': wakfu_official_links.set_link(
            detail.id, language, catalogue_data.official_sets()),
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_set.html', context)


def _kind_name(kind):
    return gettext(KIND_NAMES[kind])


def _counted_marks(one):
    return wakfu_counted.marks(wakfu_counted.state_verdicts(one.id, one.lines))


def sublimations(request):
    language = get_supported_language()
    query = request.GET
    kind = query.get('kind') if query.get('kind') in catalogue_data.KINDS else None
    colours = [_choice(query.get(key), COLOUR_NAMES) for key in PATTERN_KEYS]
    found = catalogue_data.filter_sublimations(
        catalogue_data.catalogue(language).sublimations, query.get('q') or '', kind, colours)

    def card(one):
        image_url, is_placeholder = items_view._picture(one.name, one.gfx)
        return {'name': one.name, 'image_url': image_url,
                'url': detail_path('encyclopedia_sublimation', one.id, one.name),
                'picture_is_placeholder': is_placeholder, 'kind': _kind_name(one.kind),
                'colours': _pattern(one.colours), 'lines_level': one.lines_level,
                'stacks_to': one.max_level if one.max_level > 1 else None,
                'counted_marks': _counted_marks(one), 'stat_lines': _plain_lines(one.lines)}
    context = _list_context(request, 'encyclopedia_sublimations', found, card)
    context.update({
        'kind_options': [{'value': one, 'label': _kind_name(one)}
                         for one in catalogue_data.KINDS],
        'selected_kind': kind,
        'colour_options': _colour_options(),
        'pattern_filters': [{'key': key, 'place': place + 1, 'selected': colours[place]}
                            for place, key in enumerate(PATTERN_KEYS)],
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html', context)


def _counted_notes(state, steps):
    return wakfu_counted.state_notes(state, steps[-1].lines) if steps else []


def sublimation(request, state_id, slug=None):
    language = get_supported_language()
    detail = catalogue_data.sublimation_detail(int(state_id), language)
    if detail is None:
        raise Http404('no such sublimation')
    one = detail.sublimation
    moved = _moved(request, 'encyclopedia_sublimation', one.id, one.name, slug)
    if moved:
        return moved
    states = catalogue_data.links().by_state.get(one.id, ())
    by_id = data.index(language).by_id
    image_url, is_placeholder = items_view._picture(one.name, one.gfx)
    context = _detail_context(
        'encyclopedia_sublimation', 'encyclopedia_sublimations', one.id, one.name,
        _told_apart(one, catalogue_data.catalogue(language).sublimations,
                    lambda entry: _kind_name(entry.kind), _sublimation_colours))
    rarity = catalogue_data.KIND_RARITIES.get(one.kind)
    context.update({
        'sublimation': one,
        'kind_name': _kind_name(one.kind),
        'colours': _pattern(one.colours),
        'description': detail.description,
        'steps': _steps(detail.steps, states, language),
        'counted_notes': _counted_notes(one.id, detail.steps),
        'has_levels': one.max_level > 1,
        'scrolls': [{
            'name': scroll.name, 'level': scroll.level, 'rarity_name': scroll.rarity_name,
            'image_url': items_view._picture(scroll.name, scroll.gfx)[0],
            'recipe': items_view._recipe_context(scroll.recipe, by_id),
        } for scroll in detail.scrolls],
        'carriers_url': '%s?rarity=%d' % (reverse('wakfu:encyclopedia'), rarity)
                        if rarity else None,
        'image_url': image_url,
        'picture_is_placeholder': is_placeholder,
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_sublimation.html', context)


def runes(request):
    language = get_supported_language()
    colour = _choice(request.GET.get('colour'), COLOUR_NAMES)
    found = [one for one in catalogue_data.filter_named(
        catalogue_data.catalogue(language).runes, request.GET.get('q') or '')
        if colour is None or one.colour == colour]

    def card(one):
        image_url, is_placeholder = items_view._picture(one.name, one.gfx)
        return {'name': one.name, 'image_url': image_url,
                'url': detail_path('encyclopedia_rune', one.id, one.name),
                'picture_is_placeholder': is_placeholder, 'colours': _pattern([one.colour]),
                'lines_level': one.steps[-1].level,
                'stat_lines': _plain_lines(one.steps[-1].lines),
                'doubled_on': one.doubled_types, 'doubled_on_weapon': one.on_weapon}
    context = _list_context(request, 'encyclopedia_runes', found, card)
    context.update({'colour_options': _colour_options(), 'selected_colour': colour,
                    'colour_filter': True})
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html', context)


def rune(request, rune_id, slug=None):
    language = get_supported_language()
    one = catalogue_data.catalogue(language).runes_by_id.get(int(rune_id))
    if one is None:
        raise Http404('no such rune')
    moved = _moved(request, 'encyclopedia_rune', one.id, one.name, slug)
    if moved:
        return moved
    image_url, is_placeholder = items_view._picture(one.name, one.gfx)
    context = _detail_context('encyclopedia_rune', 'encyclopedia_runes', one.id, one.name)
    totals = accumulate(step.cost for step in one.steps)
    context.update({
        'rune': one,
        'colours': _pattern([one.colour]),
        'steps': [{'level': step.level, 'item_level': step.item_level, 'cost': step.cost,
                   'total': total, 'lines': step.lines,
                   'doubled_lines': step.doubled_lines}
                  for step, total in zip(one.steps, totals)],
        'image_url': image_url,
        'picture_is_placeholder': is_placeholder,
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_rune.html', context)


def states(request):
    language = get_supported_language()
    found = catalogue_data.filter_named(
        catalogue_data.catalogue(language).states, request.GET.get('q') or '')

    def card(one):
        image_url, is_placeholder = _state_picture(one.picture)
        return {'name': one.name, 'image_url': image_url,
                'url': detail_path('encyclopedia_state', one.id, one.name),
                'picture_is_placeholder': is_placeholder,
                'lines_level': one.lines_level if one.max_level > 1 else None,
                'counted_marks': _counted_marks(one), 'stat_lines': _plain_lines(one.lines)}
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html', _list_context(
        request, 'encyclopedia_states', found, card))


def state(request, state_id, slug=None):
    language = get_supported_language()
    detail = catalogue_data.state_detail(int(state_id), language)
    if detail is None:
        raise Http404('no such state')
    one = detail.state
    moved = _moved(request, 'encyclopedia_state', one.id, one.name, slug)
    if moved:
        return moved
    image_url, is_placeholder = _state_picture(one.picture)
    context = _detail_context(
        'encyclopedia_state', 'encyclopedia_states', one.id, one.name,
        _told_apart(one, catalogue_data.catalogue(language).states, _state_span))
    named = catalogue_data.links().by_state.get(one.id, ())
    context.update({
        'state': one,
        'description': detail.description,
        'steps': _steps(detail.steps, named, language),
        'counted_notes': _counted_notes(one.id, detail.steps),
        'has_levels': one.max_level > 1,
        'items': [{'name': item.name, 'level': item.level,
                   'url': items_view._item_path(item.id, item.name),
                   'image_url': items_view._picture(item.name, item.gfx)[0]}
                  for item in detail.items],
        'holders': state_targets(detail.holders, language),
        'image_url': image_url,
        'picture_is_placeholder': is_placeholder,
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_state.html', context)


def _companions(request, route, item_type):
    language = get_supported_language()
    idx = data.index(language)
    query = request.GET
    of_type = [one for one in idx.items if one.type == item_type]
    used = {key for one in of_type for key in one.stats}
    stat = query.get('stat_key') if query.get('stat_key') in used else None
    rarity = _choice(query.get('rarity'), {one.rarity for one in of_type})
    needle = data._normalized(query.get('q'))
    found = [one for one in of_type
             if data.has_words(one.search, needle)
             and (rarity is None or one.rarity == rarity)
             and (stat is None or one.stats.get(stat, 0) > 0)]
    if stat:
        found.sort(key=lambda one: (-one.stats[stat], one.search, one.id))
    else:
        found.sort(key=lambda one: (one.search, one.id))
    page_ids = [one.id for one in Paginator(found, items_view.PAGE_SIZE).get_page(
        query.get('page', 1)).object_list]
    lines = data.card_lines(page_ids, language)
    levels = catalogue_data.level_caps()
    rarity_names = dict(idx.rarities)

    def card(one):
        held = items_view._card(one, lines[one.id], {}, rarity_names)
        held.pop('level')
        held['lines_level'] = levels.get(one.id)
        return held
    context = _list_context(request, route, found, card)
    context.update({
        'stat_options': [{'key': key, 'name': name} for key, name in idx.stats if key in used],
        'chosen': stat or '',
        'stat_filter': True,
        'rarity_options': [{'value': one, 'label': name} for one, name in idx.rarities
                           if one in {held.rarity for held in of_type}],
        'selected_rarity': rarity,
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html', context)


def pets(request):
    return _companions(request, 'encyclopedia_pets', catalogue_data.PET_TYPE)


def mounts(request):
    return _companions(request, 'encyclopedia_mounts', catalogue_data.MOUNT_TYPE)


def sitemap_paths(language):
    """The address, in one language, of every set, sublimation, rune, state and
    sidekick page."""
    held = catalogue_data.catalogue(language)
    with translation.override(language):
        return [detail_path(route, one.id, one.name) for route, found in (
            ('encyclopedia_set', data.index(language).sets),
            ('encyclopedia_sublimation', held.sublimations),
            ('encyclopedia_rune', held.runes),
            ('encyclopedia_state', held.states),
            ('encyclopedia_sidekick', sidekicks_data.index(language).sidekicks)) for one in found]
