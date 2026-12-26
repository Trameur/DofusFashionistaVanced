# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import pickle

from django.db import transaction

from chardata.char_blobs import read_char_blob
from chardata.image_store import get_image_url
from chardata.models import Char, SolutionGeneration
from chardata.solution import get_solution_from_minimal, working_copy
from fashionistapulp.dofus_constants import slots_for, STATS_NAMES
from fashionistapulp.modelresult import get_item_in_slot
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static


MAX_GENERATIONS_PER_CHAR = 10
MAX_KEPT_GENERATIONS = 3


def _to_blob(minimal_solution):
    if isinstance(minimal_solution, bytes):
        return minimal_solution
    return pickle.dumps(minimal_solution)


def _generations(char):
    return SolutionGeneration.objects.filter(char=char, game_version=char.game_version)


def recent_generations(char):
    return list(_generations(char).order_by('-created_time', '-id')
                [:MAX_GENERATIONS_PER_CHAR + MAX_KEPT_GENERATIONS])


def _prune_generations(char, spare=None):
    old_ids = list(_generations(char).filter(kept=False).exclude(pk=spare)
                   .order_by('-created_time', '-id')
                   .values_list('id', flat=True)[MAX_GENERATIONS_PER_CHAR:])
    if old_ids:
        # A star may land between the two queries
        SolutionGeneration.objects.filter(id__in=old_ids, kept=False).delete()


def set_generation_kept(char, generation, kept):
    """False when the build already keeps as many as it may."""
    with transaction.atomic():
        # The build's row is the lock: two stars sent together are counted one after the other
        Char.objects.select_for_update().filter(pk=char.pk).first()
        others = _generations(char).filter(kept=True).exclude(pk=generation.pk)
        if kept and others.count() >= MAX_KEPT_GENERATIONS:
            return False
        _generations(char).filter(pk=generation.pk).update(kept=kept)
    return True


def rename_generation(char, generation, name):
    max_length = SolutionGeneration._meta.get_field('name').max_length
    name = ''.join(c for c in ' '.join(name.split()) if c.isprintable())[:max_length].strip()
    _generations(char).filter(pk=generation.pk).update(name=name)
    return name


def record_solution_generation(char, minimal_solution, spare=None):
    if minimal_solution is None:
        return None
    blob = _to_blob(minimal_solution)
    latest = _generations(char).order_by('-created_time', '-id').first()
    if latest is not None and bytes(latest.minimal_solution) == blob:
        _prune_generations(char, spare)
        return latest
    generation = SolutionGeneration.objects.create(
        char=char,
        game_version=char.game_version,
        minimal_solution=blob,
        data_version=char.solved_version,
    )
    _prune_generations(char, spare)
    return generation


def _worn(blob):
    minimal = read_char_blob(blob, None, 'minimal_solution')
    items = getattr(minimal, 'item_per_slot', None) or {}
    return ({slot: item for slot, item in items.items() if item is not None},
            *(getattr(minimal, field, None) or {}
              for field in ('stats', 'dracorunes', 'transcendences', 'placed_exos')))


def keep_worn_set(char, spare=None):
    """Adds the set the build wears to its history when no saved solution is that set, as after a change by hand or an import."""
    worn = _worn(char.minimal_solution)
    if worn[0] and all(_worn(blob) != worn for blob
                       in _generations(char).values_list('minimal_solution', flat=True)):
        record_solution_generation(char, bytes(char.minimal_solution), spare)


def get_generation_solution(char, generation, minimal=None):
    if generation.char_id != char.id or generation.game_version != char.game_version:
        return None
    if minimal is None:
        minimal = read_char_blob(generation.minimal_solution, None, 'minimal_solution', char)
    if (not isinstance(getattr(minimal, 'input', None), dict)
            or not isinstance(getattr(minimal, 'item_per_slot', None), dict)):
        return None
    working = working_copy(minimal)
    if working.input.get('char_level') is None:
        working.input['char_level'] = char.level
    if working.input.get('options') is None:
        working.input['options'] = {}
    return get_solution_from_minimal(char, working, refresh_base_stats=False)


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


def get_generation_preview_items(generation, limit=12, minimal_solution=None):
    if minimal_solution is None:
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
