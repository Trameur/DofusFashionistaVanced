# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Build generation from free-text requests."""

from django.http import HttpResponseRedirect
from django.utils.translation import gettext as _, get_language

from chardata.coaching_view import create_build
from chardata.create_project_view import (guest_create_refused,
                                          is_anon_cant_create,
                                          note_guest_create, project_cap_refused,
                                          wants_to_publish)
from chardata.guest_replace import guest_replace_asked
from chardata.nl_parser import parse_build_request
from chardata.presets import STYLE_BY_KEY, element_aspects, element_choices, offered_element, version_class
from chardata.smart_build import ASPECT_TO_NAME, ALL_ASPECTS_LIST
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.util import (set_response, version_free_canonical,
                           version_reverse)


# Each example must name a class the parser recognizes.
EXAMPLE_QUERIES_BY_LANG = {
    'en': ['Iop 200 earth PvM', 'Cra agi pvp level 150', 'Eniripsa fire healer',
           'Enutrof farm drop 100'],
    'fr': ['Iop 200 terre PvM', 'Cra agi pvp niveau 150', 'Eniripsa feu soigneur',
           'Enutrof farm drop 100'],
    'es': ['Yopuka 200 tierra PvM', 'Ocra agi pvp nivel 150', 'Aniripsa fuego sanador',
           'Anutrof farm drop 100'],
    'pt': ['Iop 200 terra PvM', 'Cra agi pvp nível 150', 'Eniripsa fogo cura',
           'Enutrof farm drop 100'],
    'de': ['Iop 200 Erde PvM', 'Crâ Flinkheit PvP Stufe 150', 'Eniripsa Feuer Heiler',
           'Enutrof farmen Stufe 100'],
}


def _example_queries():
    lang = (get_language() or 'en').split('-')[0]
    return EXAMPLE_QUERIES_BY_LANG.get(lang, EXAMPLE_QUERIES_BY_LANG['en'])


def _style_name(style):
    preset = STYLE_BY_KEY.get(style)
    if preset is None:
        return style.replace('_', ' ')
    return str(preset.build_name_word)


def _aspect_labels(aspects):
    ordered = sorted(aspects, key=lambda a: ALL_ASPECTS_LIST.index(a)
                     if a in ALL_ASPECTS_LIST else len(ALL_ASPECTS_LIST))
    return [str(ASPECT_TO_NAME.get(a, a)) for a in ordered]


def _interpretation(parsed, confirmed):
    if confirmed:
        cls = parsed['char_class']
        return {
            'class_name': str(LOCALIZED_CHARACTER_CLASSES.get(cls, cls)),
            'level': parsed['level'],
            'aspect_labels': _aspect_labels(parsed['aspects']),
        }
    return {
        'class_name': None,
        'level': parsed['level'] if parsed['matched_level'] else None,
        'aspect_labels': _aspect_labels(parsed['extra_aspects']) if parsed['extra_aspects'] else [],
    }


QUERY_LIMIT = 500


def smart_build(request):
    game_version = getattr(request, 'game_version', 'dofus3')

    if request.method == 'POST':
        query = (request.POST.get('q') or '').strip()[:QUERY_LIMIT]
        parsed = parse_build_request(query, game_version)

        if not parsed['matched_class']:
            return set_response(request, 'chardata/smart_build.html', {
                'canonical_path': version_free_canonical('smart_build'),
                'query': query,
                'error': _("Tell us which class, e.g. \"Iop 200 earth PvM\"."),
                'interpretation': _interpretation(parsed, confirmed=False),
                'examples': _example_queries(),
                'login_problem': is_anon_cant_create(request),
            })

        requested = parsed['char_class']
        chosen = version_class(requested, game_version)
        parsed['char_class'] = chosen
        confirmed = bool(request.POST.get('confirm'))
        element = (None if parsed['matched_element']
                   else offered_element(request.POST.get('element')))
        missing_element = not parsed['matched_element'] and element is None
        if not confirmed or missing_element:
            response = set_response(request, 'chardata/smart_build.html', {
                'canonical_path': version_free_canonical('smart_build'),
                'query': query,
                'interpretation': _interpretation(parsed, confirmed=True),
                'replaced_class': (LOCALIZED_CHARACTER_CLASSES.get(requested, requested)
                                   if requested != chosen else None),
                'confirm': True,
                'asks_element': not parsed['matched_element'],
                'element_choices': element_choices(),
                'element_error': _('Pick an element for this build.') if confirmed else None,
                'publish_default': wants_to_publish(request),
                'examples': _example_queries(),
                'login_problem': is_anon_cant_create(request),
            })
            if confirmed:
                response.status_code = 400
            return response

        refused = (guest_create_refused(request) or project_cap_refused(request, game_version)
                   or guest_replace_asked(request, game_version))
        if refused is not None:
            return refused

        name = _('%(cls)s %(style)s lvl %(lvl)s') % {
            'cls': chosen,
            'style': _style_name(parsed['style']),
            'lvl': parsed['level'],
        }
        char = create_build(request, chosen, parsed['level'],
                            parsed['aspects'] | element_aspects(element), game_version,
                            name=name)
        note_guest_create(request)
        return HttpResponseRedirect(version_reverse(request, 'tailoring', char.id))

    return set_response(request, 'chardata/smart_build.html', {
        'canonical_path': version_free_canonical('smart_build'),
        'query': '',
        'examples': _example_queries(),
        'login_problem': is_anon_cant_create(request),
    })
