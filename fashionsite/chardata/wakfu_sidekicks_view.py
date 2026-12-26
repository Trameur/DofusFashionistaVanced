# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu encyclopedia pages of the sidekicks (compagnons): their list and one page each."""

import re

from django.http import Http404
from django.utils.translation import gettext, gettext_lazy as _

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_catalogue_view as catalogue_view
from chardata import wakfu_encyclopedia_view as items_view
from chardata import wakfu_official_links
from chardata import wakfu_sidekicks_data as sidekicks_data
from chardata import wakfu_spells_view as spells_view
from chardata.image_store import RETRO_PLACEHOLDER, _static_exists
from chardata.util import safe_int, set_response
from chardata.wakfu_encyclopedia_links import Target, detail_path, state_targets
from chardata.wakfu_game_text import ELEMENT_MARK, Line
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static

ICON = 'chardata/sidekicks/wakfu/icons/%s.webp'
PORTRAIT = 'chardata/sidekicks/wakfu/portraits/%s.webp'
ELEMENT_ICON = 'chardata/elements/wakfu/%d.webp'
ELEMENT_NAMES = dict(spells_view.ELEMENTS, light=_('Light'))
_MARK = re.compile('([%s-%s])' % (chr(ELEMENT_MARK), chr(ELEMENT_MARK + 0xFF)))


def _picture(path, one):
    if one.picture and _static_exists(path % one.picture):
        return static(path % one.picture), False
    return static(RETRO_PLACEHOLDER), True


def _elements(keys):
    """{mark in a line: the name and icon of its element}."""
    found = {}
    for ident, key in keys.items():
        path = ELEMENT_ICON % ident
        found[chr(ELEMENT_MARK + ident)] = {
            'name': ELEMENT_NAMES.get(key, key),
            'icon': static(path) if _static_exists(path) else ''}
    return found


def _named(text, elements):
    return _MARK.sub(lambda found: str(elements[found.group(0)]['name']), text)


def _parts(lines, targets, elements):
    """Lines as parts: words, element icons and links to the states they name."""
    out = []
    for parts in catalogue_data.named_in([Line(one, None) for one in lines], targets):
        shown = []
        for text, held in parts:
            for piece in _MARK.split(text):
                if piece in elements:
                    shown.append(elements[piece])
                elif piece:
                    shown.append({'text': piece, 'url': held.url if held else '',
                                  'title': held.title if held else ''})
        out.append(shown)
    return out


def sidekicks(request):
    found = catalogue_data.filter_named(
        sidekicks_data.index(get_supported_language()).sidekicks, request.GET.get('q') or '')

    def card(one):
        image_url, is_placeholder = _picture(ICON, one)
        return {'name': one.name, 'image_url': image_url,
                'url': detail_path('encyclopedia_sidekick', one.id, one.name),
                'picture_is_placeholder': is_placeholder, 'type_name': one.family,
                'has_levels': True, 'min_level': one.level_min, 'max_level': one.level_max,
                'kind': gettext('No Booster needed') if one.free else ''}
    return set_response(request, 'chardata/wakfu/encyclopedia_list.html',
                        catalogue_view._list_context(
                            request, 'encyclopedia_sidekicks', found, card))


def sidekick(request, sidekick_id, slug=None):
    language = get_supported_language()
    one = sidekicks_data.sidekick(int(sidekick_id), language)
    if one is None:
        raise Http404('no such sidekick')
    urls = catalogue_view._detail_urls('encyclopedia_sidekick', one.id)
    moved = items_view._moved(request, urls)
    if moved:
        return moved
    level = safe_int(request.GET.get('level'), None)
    level = one.level_max if level is None else max(one.level_min, min(level, one.level_max))
    detail = sidekicks_data.detail(one, language, level)
    elements = _elements(detail.elements)
    pages = {held.name: held for held in state_targets(
        [state.id for state in detail.states], language)}
    states = [state for state in detail.states if state.name not in pages]
    targets = list(pages.values()) + [
        Target(state.name, '#state-%d' % state.id,
               '\n'.join(_named(line.text, elements) for line in state.lines))
        for state in states]

    def card(spell):
        shown = spells_view._spell_context(spell, level, detail)
        shown['line_parts'] = _parts(spell.lines, targets, elements)
        shown['critical_parts'] = _parts(spell.critical_lines, targets, elements)
        return shown
    image_url, is_placeholder = _picture(PORTRAIT, one)
    context = catalogue_view._detail_context(
        request, 'encyclopedia_sidekick', 'encyclopedia_sidekicks', urls, one.name)
    context.update({
        'sidekick': one,
        'alternate_urls': items_view._language_links(request, urls, level),
        'description': detail.description,
        'level': level,
        'min_level': one.level_min,
        'max_level': one.level_max,
        'characteristics': [{'value': value, 'label': detail.stat_labels.get(key, key.upper())}
                            for key, value in detail.characteristics],
        'slots': detail.slots,
        'sidekick_items': [{'name': name, 'description': text} for name, text in detail.items],
        'sections': [{'key': key, 'name': name,
                      'spells': [card(spell) for spell in detail.spells
                                 if spell.passive == passive]}
                     for key, name, passive in (('actives', gettext('Active spells'), False),
                                                ('passives', gettext('Passives'), True))],
        'states': [{'id': state.id, 'name': state.name, 'level': state.level,
                    'lines': _parts([line.text for line in state.lines], [], elements)}
                   for state in states],
        'image_url': image_url,
        'picture_is_placeholder': is_placeholder,
        'official_url': wakfu_official_links.sidekick_link(one.id, language),
    })
    return set_response(request, 'chardata/wakfu/encyclopedia_sidekick.html', context)
