# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pieces shared builds wear most at each level range, for a version with enough shared builds in every range."""
from django.core.cache import cache
from django.db.models import Count, Q

from chardata.models import ItemInSharedBuild, ItemPopularity
from chardata.shared_builds_view import LEVEL_RANGES, _class_level_counts, range_label
from fashionistapulp.structure import get_structure

MIN_BUILDS_PER_RANGE = 200
SHOWN_PIECES = 5
LEFT_OUT_TYPES = ('Pet', 'Dofus')
CACHE_TIMEOUT = 6 * 60 * 60


def _most_worn(game_version):
    """[[(ankama id, builds)] per level range], most worn first."""
    structure = get_structure(game_version)
    rows = list(ItemInSharedBuild.objects
                .filter(game_version=game_version, char__link_shared=True, char__deleted=False)
                .values('ankama_id')
                .annotate(**{'range_%d' % low: Count('id', filter=Q(char__level__range=(low, high)))
                             for low, high in LEVEL_RANGES}))
    gear = []
    for row in rows:
        item = structure.get_item_by_ankama_id(row['ankama_id'])
        if (item is not None and not item.removed
                and structure.get_type_name_by_id(item.type) not in LEFT_OUT_TYPES):
            gear.append(row)
    worn = []
    for low, _high in LEVEL_RANGES:
        key = 'range_%d' % low
        top = sorted(gear, key=lambda row: (-row[key], row['ankama_id']))[:SHOWN_PIECES]
        worn.append([(row['ankama_id'], row[key]) for row in top
                     if row[key] >= ItemPopularity.ENOUGH_WEARERS])
    return worn


def most_worn_by_range(game_version, language):
    """[{label, builds, pieces: [{name, url, share}]}] per level range, empty when one range has too few shared builds."""
    from chardata.encyclopedia_view import _item_page_link
    totals = [sum(by_range.get(level_range, 0) for _total, by_range
                  in _class_level_counts(game_version).values()) for level_range in LEVEL_RANGES]
    if min(totals) < MIN_BUILDS_PER_RANGE:
        return []
    key = 'worn-gear-by-range-v1-%s' % game_version
    worn = cache.get(key)
    if worn is None:
        worn = _most_worn(game_version)
        cache.set(key, worn, CACHE_TIMEOUT)
    structure = get_structure(game_version)
    ranges = []
    for level_range, builds, top in zip(LEVEL_RANGES, totals, worn):
        pieces = []
        for ankama_id, wearers in top:
            item = structure.get_item_by_ankama_id(ankama_id)
            name = structure.get_item_name_in_language(item, language) or item.name
            pieces.append({'name': name, 'share': int(round(100.0 * wearers / builds)),
                           'url': _item_page_link(game_version, item.ankama_type, ankama_id,
                                                  name, language)})
        if pieces:
            ranges.append({'label': range_label(level_range), 'builds': builds, 'pieces': pieces})
    return ranges
