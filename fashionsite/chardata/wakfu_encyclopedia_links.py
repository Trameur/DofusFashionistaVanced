# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Addresses of the Wakfu encyclopedia pages and the links between them."""

import collections

from django.urls import reverse
from django.utils.translation import gettext_lazy, pgettext_lazy

from chardata import wakfu_catalogue_data as catalogue_data
from chardata.official_site import _slugify_name

TOOLTIP_LENGTH = 300

# Route name and label of every list, in the order the pages link to them
FAMILIES = (
    ('encyclopedia', gettext_lazy('Equipment')),
    ('encyclopedia_sets', pgettext_lazy('wakfu', 'Sets')),
    ('encyclopedia_sublimations', gettext_lazy('Sublimations')),
    ('encyclopedia_runes', gettext_lazy('Runes')),
    ('encyclopedia_states', gettext_lazy('States')),
    ('encyclopedia_pets', gettext_lazy('Pets')),
    ('encyclopedia_mounts', gettext_lazy('Mounts')),
    ('encyclopedia_sidekicks', gettext_lazy('Sidekicks')),
)
ID_ARGUMENTS = {
    'encyclopedia_set': 'set_id',
    'encyclopedia_rune': 'rune_id',
    'encyclopedia_state': 'state_id',
    'encyclopedia_sublimation': 'state_id',
    'encyclopedia_sidekick': 'sidekick_id',
}

Target = collections.namedtuple('Target', 'name url title')


def slug_of(name):
    return _slugify_name(name or '', '')


def detail_path(route, ident, name):
    kwargs = {ID_ARGUMENTS[route]: ident}
    if slug_of(name):
        kwargs['slug'] = slug_of(name)
    return reverse('wakfu:' + route, kwargs=kwargs)


def family_name(route):
    return str(dict(FAMILIES)[route])


def families(current):
    return [{'url': reverse('wakfu:' + route), 'name': str(name),
             'current': route == current} for route, name in FAMILIES]


def _tooltip(lines):
    title = '\n'.join(line.text for line in lines)
    if len(title) > TOOLTIP_LENGTH:
        title = title[:TOOLTIP_LENGTH].rsplit(' ', 1)[0] + '...'
    return title


def state_targets(states, language):
    """The name, page and tooltip of each state that has a page."""
    held = catalogue_data.catalogue(language)
    targets = []
    for state in states:
        for route, found in (('encyclopedia_sublimation', held.sublimations_by_id),
                             ('encyclopedia_state', held.states_by_id)):
            if state in found:
                one = found[state]
                targets.append(Target(one.name, detail_path(route, one.id, one.name),
                                      _tooltip(one.lines)))
                break
    return targets


def linked_lines(lines, states, language):
    """Effect lines as parts, the states they name linked to their pages."""
    return [[{'text': text, 'url': held.url if held else '',
              'title': held.title if held else ''} for text, held in parts]
            for parts in catalogue_data.named_in(lines, state_targets(states, language))]
