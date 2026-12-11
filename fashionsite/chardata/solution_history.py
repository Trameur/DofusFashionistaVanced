# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import pickle

from chardata.image_store import get_image_url
from chardata.models import SolutionGeneration
from chardata.solution import get_solution_from_blob
from fashionistapulp.dofus_constants import slots_for, STATS_NAMES
from fashionistapulp.modelresult import get_item_in_slot
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static


MAX_GENERATIONS_PER_CHAR = 10


def _to_blob(minimal_solution):
    if isinstance(minimal_solution, bytes):
        return minimal_solution
    return pickle.dumps(minimal_solution)


def record_solution_generation(char, minimal_solution):
    if minimal_solution is None:
        return None
    blob = _to_blob(minimal_solution)
    latest = (SolutionGeneration.objects
              .filter(char=char, game_version=char.game_version)
              .order_by('-created_time', '-id').first())
    if latest is not None and bytes(latest.minimal_solution) == blob:
        return latest
    generation = SolutionGeneration.objects.create(
        char=char,
        game_version=char.game_version,
        minimal_solution=blob,
        data_version=char.solved_version,
    )
    old_ids = list(
        SolutionGeneration.objects
        .filter(char=char, game_version=char.game_version)
        .order_by('-created_time', '-id')
        .values_list('id', flat=True)[MAX_GENERATIONS_PER_CHAR:])
    if old_ids:
        SolutionGeneration.objects.filter(id__in=old_ids).delete()
    return generation


def get_generation_solution(char, generation):
    if generation.char_id != char.id or generation.game_version != char.game_version:
        return None
    return get_solution_from_blob(char, generation.minimal_solution,
                                  refresh_base_stats=False)


def restore_generation_points(char, generation):
    """Writes back the points and scrolls a generation was solved with, when the solver placed them; True if it did."""
    if not char.allow_points_distribution:
        return False
    try:
        minimal = pickle.loads(generation.minimal_solution)
    except Exception:
        return False
    points = getattr(minimal, 'stats', None) or {}
    scrolls = (getattr(minimal, 'input', None) or {}).get('base_stats_by_attr') or {}
    # All zero: solved with manual points, its scrolls column then holds the totals
    if not any(points.get(abr) for _name, abr in STATS_NAMES):
        return False
    from chardata.base_stats_view import store_base_stats
    post = {}
    for name, abr in STATS_NAMES:
        if abr in points and name in scrolls:
            post['points_%s' % abr] = points[abr]
            post['scrolled_%s' % abr] = scrolls[name]
    rows = {key.split('_', 1)[1] for key in post}
    store_base_stats(char, post, rows)
    return True


def get_generation_preview_items(generation, limit=12):
    try:
        minimal_solution = pickle.loads(generation.minimal_solution)
    except Exception:
        return []

    structure = get_structure(generation.game_version)
    language = get_supported_language()
    preview_items = []
    for slot in slots_for(generation.game_version):
        item_id = (getattr(minimal_solution, 'item_per_slot', {}) or {}).get(slot)
        if item_id is None:
            continue
        item = get_item_in_slot(structure, item_id, slot)
        if item is None:
            continue
        preview_items.append({
            'name': structure.get_item_name_in_language(item, language),
            'image_url': static(get_image_url(
                structure.get_type_name_by_id(item.type),
                item.name,
                generation.game_version)),
        })
        if len(preview_items) >= limit:
            break
    return preview_items
