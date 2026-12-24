# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Which elements a Wakfu class can hit with at each range, and from which level: the creation
page warns with it before a search that would find no turn."""

import functools

from django.http import Http404, JsonResponse
from django.views.decorators.http import require_safe

from chardata import wakfu_build_options, wakfu_encyclopedia_data, wakfu_spells_data
from chardata.util import safe_int
from fashionistapulp import wakfu_criteria, wakfu_presets, wakfu_turn, wakfu_value
from fashionistapulp.structure import get_structure

RANGES = ('melee', 'distance')


def first_levels(class_id):
    """{range: {element: level of the first spell that deals damage}}, without the elements
    that never have one."""
    return _first_levels(wakfu_encyclopedia_data._stamp(), class_id)


@functools.lru_cache(maxsize=64)
def _first_levels(_stamp, class_id):
    unlocks = {ident: spell.unlock or 1
               for ident, spell in wakfu_spells_data.index('en').spells.items()}
    ceiling = wakfu_value.resource_ceiling(
        wakfu_criteria.base_values(get_structure('wakfu'), class_id))
    found = {reach: {} for reach in RANGES}
    for spell in wakfu_spells_data.figures(class_id, wakfu_spells_data.TOP_LEVEL).damage:
        elements = (spell.branch,) if spell.branch else wakfu_value.ELEMENTS
        for reach in RANGES:
            if not wakfu_turn.reaches(spell, reach):
                continue
            for element in elements:
                role = wakfu_value.Role((element,), reach)
                if wakfu_turn.best_turn((spell,), role, ceiling).damage > 0:
                    found[reach][element] = min(unlocks[spell.id],
                                                found[reach].get(element, unlocks[spell.id]))
    return found


@require_safe
def setup_spells(request):
    """The levels of first_levels for the class the form holds, and the range it plays at; with
    a level, the roles refused to the class there."""
    class_id = safe_int(request.GET.get('class'), None)
    if class_id not in dict(wakfu_spells_data.index('en').classes):
        raise Http404('no such class')
    level = safe_int(request.GET.get('level'), None)
    if level is not None:
        return JsonResponse({'refused_roles': wakfu_build_options.refused_roles(class_id, level)})
    return JsonResponse({'levels': first_levels(class_id),
                         'range': wakfu_presets.class_reach(class_id)})
