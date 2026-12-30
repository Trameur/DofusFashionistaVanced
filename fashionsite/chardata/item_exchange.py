# -*- coding: utf-8 -*-

# Copyright (C) 2020 The Dofus Fashionista
# 
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
# 
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

import json
import html
from collections import Counter
import jsonpickle
import math
import pickle
from chardata.char_blobs import read_char_blob
import re
from django.core.cache import cache
from fashionistapulp.fashion_util import strip_accents

from django.http import HttpResponseBadRequest
from django.views.decorators.http import require_POST

from chardata.inventory_solver import get_effective_stat_overrides, read_solution_rolls
from chardata.dracorune_locks import record_lock
from chardata import piece_additions, worn_additions
from chardata.lock_forbid import get_every_excluded_row, get_inclusions_dict, the_build_can_wear
from chardata.min_stats import get_min_stats_digested_by_key
from chardata.own_value import swap_values, weights_input
from chardata.solution import get_solution, set_solution
from chardata.image_store import get_image_url
from chardata.item_sources import attach_acquisition, get_source_ankama_ids, source_id
from chardata.solution_result import evolve_result_item, item_stats_with_exos, AttributeLine
from chardata.spell_combo import crit_chance
from static_s3.templatetags.static_s3 import static
from chardata.build_saves import locks_the_build
from chardata.util import get_char_or_raise, HttpResponseText, HttpResponseJson,\
    get_picker_cache_key, posted_gender, remove_cache_for_char, safe_int
from fashionistapulp.dofus_constants import STAT_ORDER, SLOT_NAME_TO_TYPE, calculate_damage,\
    DAMAGE_TYPES, NEUTRAL, ELEMENT_KEY_TO_NAME, slots_for
from fashionistapulp import dracorune_terms, dracorunes, weapon_forge
from fashionistapulp.model import ADDITION_BANS, BANNED_TRANSCENDENCE, dracorune_signature, readable_runes
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import (fits_the_class, fits_the_level,
                                       fits_the_wearer, get_structure)
from fashionistapulp.temporix import as_worn, temporix_only_item_ids, version_has_temporix
from fashionistapulp.translation import get_supported_language
from chardata.temporix_mode import solution_uses_temporix
from django.utils.translation import gettext as _


def _picker_temporix(char):
    """The stored solve, not the switch: a swapped piece wears the options of the solve."""
    cached = getattr(char, '_picker_temporix', None)
    if cached is None:
        cached = solution_uses_temporix(get_solution(char), char.game_version)
        char._picker_temporix = cached
    return cached


def _worn_in_picker(char, structure, item, overrides):
    """The candidate as this build would wear it: shiny on a TemporiX build."""
    if not version_has_temporix(char.game_version) or not _picker_temporix(char):
        return item
    overridden = bool(overrides) and item is not None and item.id in overrides
    return as_worn(item, structure, {'temporix': True}, overridden=overridden)


def _wearable_by_the_build(char, items, gender=None):
    """Only what the build's class, level, sex (or the sex the page shows) and name can wear."""
    gender = (char.gender or 0) if gender is None else gender
    char_name = char.char_name or ''
    return [item for item in items if fits_the_class(item, char.char_class)
            and fits_the_level(item, char.level)
            and fits_the_wearer(item, gender, char_name)]


def _worn_or_locked_elsewhere(char, structure, slot):
    """Ids of the pieces the build wears or locks outside this slot."""
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    locked = get_inclusions_dict(char)
    pieces = list((getattr(minimal, 'item_per_slot', None) or {}).items())
    pieces += list(locked.items()) if isinstance(locked, dict) else []
    return {structure.current_item_id(item_id) for other, item_id in pieces
            if other != slot and item_id not in (None, '')}


def _clear_of_the_other_pieces(char, structure, slot, items):
    """Without the pieces the game refuses beside one worn or locked in another slot."""
    if not any(getattr(item, 'not_worn_with', ()) for item in items):
        return items
    elsewhere = _worn_or_locked_elsewhere(char, structure, slot)
    return [item for item in items
            if not elsewhere.intersection(getattr(item, 'not_worn_with', ()))]


def _unusable_last(char, slot, items):
    """The same order, then the items the build excludes, then the pieces the game refuses beside the worn ones."""
    excluded = get_every_excluded_row(char)
    result = get_solution(char)
    refused = result.refused_in(slot) if result is not None else lambda item: False
    return sorted(items, key=lambda item: (refused(item), item.id in excluded))


def _without_temporix_only(char, structure, items):
    """Classic builds are not offered TemporiX-only pieces."""
    if _picker_temporix(char):
        return items
    banned = temporix_only_item_ids(structure)
    return [item for item in items if item.id not in banned] if banned else items


SEARCH_TERM_LIMIT = 100


def _asked_term(request):
    return (request.POST.get('search_term') or '')[:SEARCH_TERM_LIMIT]


def _parse_stat_filters(request):
    raw_filters = request.POST.get('stat_filters_json', None)
    if raw_filters is None:
        return []
    try:
        parsed = json.loads(raw_filters)
    except Exception:
        return []

    valid_stat_keys = {stat.key for stat in get_structure().get_stats_list()}
    highest = {}
    for row in parsed if isinstance(parsed, list) else []:
        if not isinstance(row, dict):
            continue
        stat_key = row.get('key', None)
        min_raw = row.get('min', None)
        if not isinstance(stat_key, str) or stat_key not in valid_stat_keys:
            continue
        try:
            min_value = int(min_raw)
        except (TypeError, ValueError, OverflowError):
            continue
        highest[stat_key] = max(min_value, highest.get(stat_key, min_value))
    return [{'key': stat_key, 'min': highest[stat_key]} for stat_key in sorted(highest)]


def _pieces(structure, items):
    """The items with each either/or entry replaced by the pieces it stands for."""
    return [piece for item in items
            for piece in structure.get_or_item_by_name(item.name) or (item,)]


def _shown_lines(char, structure, item, overrides, dracorune=None, delta=()):
    """{stat key: value} on the item's card, None when its rolls leave no room for the Dracorune, whose changes are delta."""
    worn = _worn_in_picker(char, structure, item, overrides)
    if not (overrides and item.id in overrides):
        lines = {}
        for stat_id, value in (*worn.stats, *delta):
            stat = structure.get_stat_by_id(stat_id)
            if stat is not None:
                lines[stat.key] = lines.get(stat.key, 0) + value
        return lines
    card = ModelResultItem(worn, overrides, dracorune)
    if dracorune is not None and card.dracorune is None:
        return None
    return item_stats_with_exos(card.stats, card.exo_overrides)


def _meets_filters(lines, stat_filters):
    return all(lines.get(wanted['key'], 0) >= wanted['min'] for wanted in stat_filters)


#: Past this many items only the best ones on their own stats are ordered on the set
MOST_ORDERED_ON_THE_SET = 1000


def _order_items(item_type, char, search_term, stat_filters=None, runes=None,
                 set_context=None, set_value=None, overrides=None):
    """The items by score, counting set bonuses (set_context) and the set's worth (set_value)."""
    structure = get_structure()
    items = structure.get_unique_items_by_type_and_level(item_type, char.level)
    search_term = strip_accents((search_term or '').lower())
    if search_term:
        items = [i for i in items if _item_contains_term(i, re.sub(r'\W+', '', search_term))]
    items = [i for i in items if _hide_removed_item(i)]
    if stat_filters:
        items = [piece for piece in _pieces(structure, items)
                 if _meets_filters(_shown_lines(char, structure, piece, overrides), stat_filters)]
    weights = read_char_blob(char.stats_weight, {}, 'stats_weight', char)

    def score_of(item):
        score = _rate(structure, item, weights)
        if set_context is not None:
            score += _set_bonus_gain(structure, item, weights, set_context)
        return score

    others = []
    if set_value is not None:
        if len(items) > MOST_ORDERED_ON_THE_SET:
            items = sorted(items, key=score_of, reverse=True)
            items, others = items[:MOST_ORDERED_ON_THE_SET], items[MOST_ORDERED_ON_THE_SET:]
        items = _pieces(structure, items)
        score_of = set_value
    if runes is None:
        return sorted(items, key=score_of, reverse=True) + others
    signature = tuple(dracorune_signature(structure.game_version) or ())
    rows = []
    for item in items:
        score = score_of(item)
        rows.append((score, item))
        best = _best_variant(structure, item, weights, runes, signature)
        if best is not None and _copy_passes(char, structure, item, best, runes,
                                             stat_filters, overrides):
            copy_score = score + best[1] if set_value is None else set_value(item, (best[0], runes))
            if copy_score > score:
                rows.append((copy_score, DracoruneCopy(item, best[0])))
    rows.sort(key=lambda row: row[0], reverse=True)
    return [entry for _score, entry in rows] + others


def _set_value(char, slot, set_bonuses, stat_overrides):
    """A function giving the build's weights objective with an item worn in slot, None without a solution."""
    result = get_solution(char)
    if result is None:
        return None
    return swap_values(result, slot, weights_input(char, result), stat_overrides, set_bonuses)


class DracoruneCopy:
    """A swap list row: the item worn with the Dracorune variant key."""

    def __init__(self, item, key):
        self.item = item
        self.dracorune_key = key

    def __getattr__(self, name):
        if name in ('item', 'dracorune_key') or name.startswith('__'):
            raise AttributeError(name)
        return getattr(self.item, name)


PICKER_LIST_SECONDS = 300


def _keep_list(cache_key, items):
    """Keeps an ordered item list as ids: the items themselves weigh hundreds of KB a list."""
    grouped = get_structure().or_items
    cache.set(cache_key, [(item.id, item.name if item.name in grouped else None,
                           item.dracorune_key if isinstance(item, DracoruneCopy) else None)
                          for item in items], PICKER_LIST_SECONDS)


def _group_of(structure, item, name):
    """The entry the lists hold for the pieces that share this name, one of which is item."""
    entries = structure.get_unique_items_by_type_and_level(
        structure.get_type_name_by_id(item.type), max(structure.types))
    return next((entry for entry in entries if entry.name == name), None)


def _kept_list(cache_key, structure):
    """The list _keep_list kept, None without one."""
    rows = cache.get(cache_key)
    if rows is None:
        return None
    items = []
    for item_id, group, dracorune_key in rows:
        item = structure.get_item_by_id(item_id)
        if group is not None and item is not None:
            item = _group_of(structure, item, group)
        if item is None:
            return None
        items.append(DracoruneCopy(item, dracorune_key) if dracorune_key else item)
    return items


_ITEM_VARIANTS = {}


def _item_variants(structure, item, runes, signature):
    """The item's Dracorune variants, kept per version, runes file and item."""
    key = (structure.game_version, signature, item.id)
    found = _ITEM_VARIANTS.get(key)
    if found is None:
        try:
            found = (dracorune_terms.item_variants(item, runes, structure)
                     if dracorune_terms.is_eligible(item, structure, runes) else [])
        except (KeyError, TypeError, ValueError):
            found = []
        _ITEM_VARIANTS[key] = found
    return found


def _best_variant(structure, item, weights, runes, signature):
    """(variant key, score gain, delta) of the variant adding the most to the item's score, None when none adds anything."""
    if item.name in structure.or_items:
        item = structure.get_or_item_by_name(item.name)[0]
    best = None
    for variant in _item_variants(structure, item, runes, signature):
        gain = 0
        for stat_id, change in variant.delta:
            stat = structure.get_stat_by_id(stat_id)
            if stat is not None and stat.key in weights:
                gain += change * weights[stat.key]
        if gain > 0 and (best is None or gain > best[1]
                         or (gain == best[1] and variant.key < best[0])):
            best = (variant.key, gain, variant.delta)
    return best


def _copy_passes(char, structure, item, best, runes, stat_filters, overrides):
    """Whether the lines of the item with its best Dracorune still meet every stat filter."""
    if not stat_filters:
        return True
    lines = _shown_lines(char, structure, item, overrides, (best[0], runes), best[2])
    return lines is not None and _meets_filters(lines, stat_filters)


def _swap_dracorunes(request):
    """Whether the player asked the list for the Dracorune copies too."""
    return request.POST.get('dracorune_variants', request.GET.get('dracorune_variants')) == 'true'


def _swap_runes(char, slot, order_by_stats):
    """The runes data when the slot's list can hold Dracorune copies, else None."""
    if slot == 'weapon' and order_by_stats == 'false':
        return None
    runes = readable_runes(char.game_version)
    if not dracorunes.eligible(SLOT_NAME_TO_TYPE.get(slot), runes):
        return None
    return runes


def _swap_set_bonuses(request):
    """Whether the list counts the set bonuses: unless the player unticked the box."""
    return request.POST.get('set_bonuses', request.GET.get('set_bonuses')) != 'false'


def _counts_set_bonuses(request, char, slot, order_by_stats):
    """Whether the list counts the set bonuses: not unticked, on a solved build, not by hits."""
    if slot == 'weapon' and order_by_stats == 'false':
        return False
    return _swap_set_bonuses(request) and bool(char.minimal_solution)


def _set_context(char, slot):
    result = get_solution(char)
    if result is None:
        return None
    counts = Counter()
    removed = None
    for result_item in result.item_list:
        if not getattr(result_item, 'item_added', False):
            continue
        item_set = getattr(result_item, 'set', None)
        if item_set:
            counts[item_set] += 1
        if result_item.slot == slot:
            removed = item_set
    return counts, removed


def _set_bonus_score(structure, set_id, count, weights):
    """The weighted bonus of count pieces of the set."""
    if not set_id or count < 1:
        return 0
    item_set = structure.get_set_by_id(set_id)
    if item_set is None:
        return 0
    bonus = item_set.bonus_per_num_items.get(count, {})
    return sum(value * weights[key] for key, value in bonus.items() if key in weights)


def _set_bonus_gain(structure, item, weights, set_context):
    """The weighted set bonuses gained (or lost, below zero) by wearing item in place of the slot's piece."""
    counts, removed = set_context
    if item.name in structure.or_items:
        item = structure.get_or_item_by_name(item.name)[0]
    added = getattr(item, 'set', None) or None
    removed = removed or None
    if added == removed:
        return 0
    gain = 0
    for set_id, change in ((removed, -1), (added, 1)):
        if set_id is not None:
            gain += (_set_bonus_score(structure, set_id, counts[set_id] + change, weights)
                     - _set_bonus_score(structure, set_id, counts[set_id], weights))
    return gain

SOURCE_FILTERS = ('craftable', 'droppable')


def _source_filter(request):
    wanted = request.POST.get('source_filter', None)
    return wanted if wanted in SOURCE_FILTERS else None


def _apply_source_filter(items, wanted):
    """Unknown sources are kept out: quest and achievement rewards are not in the source data"""
    if not wanted:
        return items
    structure = get_structure()
    allowed = get_source_ankama_ids()[wanted]
    kept = []
    for item in items:
        # Only the first branch of an OR item is sure to have an ankama_id.
        source_item = item
        name = getattr(item, 'or_name', None) or item.name
        if name in structure.or_items:
            source_item = structure.get_or_item_by_name(name)[0]
        if source_id(source_item) in allowed:
            kept.append(item)
    return kept


def _hide_removed_item(item):
    s = get_structure()
    if item.name in s.or_items:
        item = s.get_or_item_by_name(item.name)[0]
    if item.removed:
        return False
    return True

def _owned_item_ids(request, char):
    if not request.user.is_authenticated or char.owner_id != request.user.id:
        return None
    from chardata.models import InventoryItem
    current_id = get_structure(char.game_version).current_item_id
    return {current_id(item_id) for item_id in InventoryItem.objects.filter(
        folder__user=request.user,
        folder__game_version=char.game_version).values_list('item_id', flat=True)}

def _is_owned(structure, item, owned_ids):
    if item.id in owned_ids:
        return True
    if item.name in structure.or_items:
        return any(variant.id in owned_ids
                   for variant in structure.get_or_item_by_name(item.name))
    return False

def _order_by_hits(item_type, char, search_term, stat_filters=None, overrides=None):
    structure = get_structure()
    items = structure.get_unique_items_by_type_and_level(item_type, char.level)
    search_term = strip_accents((search_term or '').lower())
    if search_term:
        items = [i for i in items if _item_contains_term(i, re.sub(r'\W+', '', search_term))]
    items = _pieces(structure, [i for i in items if _hide_removed_item(i)])
    if stat_filters:
        items = [item for item in items
                 if _meets_filters(_shown_lines(char, structure, item, overrides), stat_filters)]
    solution = get_solution(char)
    if solution is None:
        return items
    sorted_items = sorted(items, key=lambda item: _get_weapon_rate(item, char, solution, overrides),
                          reverse=True)
    return sorted_items

def _item_contains_term(item, search_term):
    s = get_structure()
    or_items = s.get_or_items()
    if item.name in or_items:
        item = s.get_or_item_by_name(item.name)[0]
    item_name = ''
    if get_supported_language() in item.localized_names:
        item_name = item.accentless_local_names[get_supported_language()].lower()
    else:
        item_name = item.name.lower()
    
    search_term = re.sub(r'\W+', '', search_term)
    item_name = re.sub(r'\W+', '', item_name)
    return search_term in item_name

def _rate(structure, item, weights):
    rating = 0
    if item.name in structure.or_items:
        item = structure.get_or_item_by_name(item.name)[0]
    for stat in item.stats:
        if structure.get_stat_by_id(stat[0]).key in weights:
            rating += stat[1] * weights[structure.get_stat_by_id(stat[0]).key]
    return rating
    
def _kept_additions(char, result, item, slot, stat_overrides, dracorune):
    """(transcendence rune, exo) the piece worn in slot keeps when the same item is chosen again."""
    same = next((worn for worn in result.item_list
                 if worn.item_added and worn.id == item.id and worn.slot == slot), None)
    exo = same.assumed_exo if same is not None and result.exos_are_placed else None
    if same is None or not (same.transcendence_rune or exo):
        return None, None
    structure = get_structure(char.game_version)
    rolled = {structure.get_stat_by_id(stat_id).key: value
              for stat_id, value in (stat_overrides or {}).get(item.id, {}).items()
              if structure.get_stat_by_id(stat_id) is not None}
    if same.transcendence_rune:
        bans = piece_additions.valid_bans(piece_additions.stored(char, ADDITION_BANS), char.game_version)
        if BANNED_TRANSCENDENCE in bans.get(item.id, ()):
            return None, None
        return worn_additions.rune_for(char.game_version, item, same.transcendence_rune['id'], rolled,
                                       dracorune[0] if dracorune else None), None
    kept, _refused = worn_additions.held_by(char.game_version, item, {'exo': exo}, rolled, ())
    return None, kept.get('exo')


def _switch(result, item, slot, stat_overrides, dracorune, char=None):
    """result.switch_item, given the Dracorune only when there is one; with char, the same item keeps its rune or exo."""
    rune, exo = (_kept_additions(char, result, item, slot, stat_overrides, dracorune)
                 if char is not None else (None, None))
    additions = {'dracorune': dracorune, 'transcendence': rune}
    worn = result.switch_item(item, slot, stat_overrides,
                              **{name: value for name, value in additions.items() if value is not None})
    if exo and not worn.holds_an_over() and not worn.exo_overrides:
        worn.assumed_exo = exo
        result.calculate_stats()
    return worn

def check_if_violates(item, slot, char, stat_overrides=None, dracorune=None):
    result = get_solution(char)
    if result is None:
        return []
    _switch(result, item, slot, stat_overrides, dracorune, char)
    minimums = get_min_stats_digested_by_key(char)
    violations = result.get_all_project_violations(item.type, minimums)
    for worn in result.item_list:
        if worn.item_added and getattr(worn, 'or_conditions', None):
            violation = result._or_conditions_violation(worn)
            if violation is not None:
                violations.append(violation)
    return violations

@require_POST
def get_items_of_type(request, char_id):
    char = get_char_or_raise(request, char_id)

    page = safe_int(request.POST.get('page'), 1)
    search_term = _asked_term(request)
    slot = request.POST.get('slot', None)
    stat_filters = _parse_stat_filters(request)

    if slot not in slots_for(char.game_version):
        return HttpResponseBadRequest()
    itype = SLOT_NAME_TO_TYPE[slot]
    structure = get_structure()
    runes = _swap_runes(char, slot, 'true') if _swap_dracorunes(request) else None
    read_solution_rolls(char)
    effective_overrides = get_effective_stat_overrides(char) or None
    
    cache_key = get_picker_cache_key(
        char, structure.get_type_id_by_name(itype), search_term, 'add',
        jsonpickle.encode(stat_filters, unpicklable=False), runes is not None,
        False, (slot, effective_overrides) if stat_filters else None)
    items = _kept_list(cache_key, structure)
    if items is None:
        items = _order_items(itype, char, search_term, stat_filters, runes,
                             overrides=effective_overrides)
    _keep_list(cache_key, items)

    owned_ids = _owned_item_ids(request, char)
    inventory_only = (request.POST.get('inventory_only') == 'true'
                      and owned_ids is not None)
    if inventory_only:
        items = [i for i in items if _is_owned(structure, i, owned_ids)]
    items = _apply_source_filter(items, _source_filter(request))
    items = _without_temporix_only(char, structure, items)
    shown_gender = request.POST.get('gender')
    items = _wearable_by_the_build(
        char, items, posted_gender(shown_gender) if shown_gender in ('0', '1') else None)
    items = _clear_of_the_other_pieces(char, structure, slot, items)

    max_page = math.ceil(len(items) / 10.0)
    items_to_return = items[(page - 1) * 10 : page * 10]

    itemResults = []
    for item in items_to_return:
        if isinstance(item, DracoruneCopy):
            for _row_key, _piece, result_item in _dracorune_rows(
                    char, structure, item, runes, owned_ids, inventory_only,
                    effective_overrides):
                evolve_result_item(result_item)
                itemResults.append(result_item)
        elif item.name in structure.or_items:
            for or_item in structure.get_or_item_by_name(item.name):
                owned = owned_ids is not None and or_item.id in owned_ids
                if inventory_only and not owned:
                    continue
                result_item = ModelResultItem(
                    _worn_in_picker(char, structure, or_item,
                                    effective_overrides),
                    effective_overrides)
                evolve_result_item(result_item)
                result_item.owned = owned
                itemResults.append(result_item)
        else:
            result_item = ModelResultItem(
                _worn_in_picker(char, structure, item, effective_overrides),
                effective_overrides)
            evolve_result_item(result_item)
            result_item.owned = (owned_ids is not None
                                 and _is_owned(structure, item, owned_ids))
            itemResults.append(result_item)
    attach_acquisition(itemResults)

    response = {'items': itemResults,
                'violations': None,
                'page': page,
                'max_page': max_page,
                'differences': None}
    
    json_response = jsonpickle.encode(response, unpicklable=False)
    
    return HttpResponseJson(json_response)  
    
@require_POST
def get_items_to_exchange(request, char_id):
    char = get_char_or_raise(request, char_id)

    slot = request.POST.get('slot', None)
    page = safe_int(request.POST.get('page', 1), 1)
    search_term = _asked_term(request)
    order_by_stats = 'false' if request.POST.get('order_by_stat') == 'false' else 'true'
    stat_filters = _parse_stat_filters(request)

    if slot not in slots_for(char.game_version) or page < 0:
        return HttpResponseBadRequest()

    structure = get_structure()
    item_type = structure.get_type_id_by_name(SLOT_NAME_TO_TYPE.get(slot))
    runes = (_swap_runes(char, slot, order_by_stats)
             if _swap_dracorunes(request) else None)
    set_bonuses = _counts_set_bonuses(request, char, slot, order_by_stats)
    read_solution_rolls(char)
    effective_overrides = get_effective_stat_overrides(char) or None
    by_hits = slot == 'weapon' and order_by_stats == 'false'
    on_the_set = bool(char.minimal_solution) and not by_hits
    
    cache_key = get_picker_cache_key(
        char, item_type, search_term, order_by_stats,
        jsonpickle.encode(stat_filters, unpicklable=False), runes is not None,
        set_bonuses, (slot, effective_overrides) if on_the_set or by_hits else None)
    items_to_exchange = _kept_list(cache_key, structure)

    if items_to_exchange is None:
        if by_hits:
            items_to_exchange = _order_by_hits(structure.get_type_name_by_id(item_type), char,
                                                                                             search_term, stat_filters, effective_overrides)
        else:
            items_to_exchange = _order_items(structure.get_type_name_by_id(item_type), char,
                                             search_term, stat_filters, runes,
                                             _set_context(char, slot) if set_bonuses else None,
                                             _set_value(char, slot, set_bonuses, effective_overrides)
                                             if on_the_set else None, effective_overrides)
    _keep_list(cache_key, items_to_exchange)

    owned_ids = _owned_item_ids(request, char)
    inventory_only = (request.POST.get('inventory_only') == 'true'
                      and owned_ids is not None)
    if inventory_only:
        items_to_exchange = [i for i in items_to_exchange
                             if _is_owned(structure, i, owned_ids)]
    items_to_exchange = _apply_source_filter(items_to_exchange, _source_filter(request))
    items_to_exchange = _without_temporix_only(char, structure, items_to_exchange)
    items_to_exchange = _wearable_by_the_build(char, items_to_exchange)
    items_to_exchange = _clear_of_the_other_pieces(char, structure, slot,
                                                   items_to_exchange)
    items_to_exchange = _unusable_last(char, slot, items_to_exchange)

    max_page = math.ceil(len(items_to_exchange) / 10.0)

    items_to_return = items_to_exchange[(page - 1) * 10 : page * 10]
    # Keyed by item id: two pieces of one slot type can share a name
    violations = {}
    differences = {}
    itemResults = []
    weapon_info = {}
    for item in items_to_return:
        if isinstance(item, DracoruneCopy):
            for row_key, piece, result_item in _dracorune_rows(
                    char, structure, item, runes, owned_ids, inventory_only,
                    effective_overrides):
                result_item.set_slot(slot)
                evolve_result_item(result_item)
                itemResults.append(result_item)
                dracorune = (item.dracorune_key, runes)
                violations[row_key] = list(check_if_violates(
                    piece, slot, char, effective_overrides, dracorune))
                differences[row_key] = _get_difference(piece, slot, char,
                                                       effective_overrides, dracorune)
                if slot == 'weapon':
                    weapon_info[row_key] = _get_weapon_info(piece, char,
                                                            effective_overrides, dracorune)
        elif item.name in structure.or_items:
            for or_item in structure.get_or_item_by_name(item.name):
                owned = owned_ids is not None and or_item.id in owned_ids
                if inventory_only and not owned:
                    continue
                result_item = ModelResultItem(
                    _worn_in_picker(char, structure, or_item,
                                    effective_overrides),
                    effective_overrides)
                result_item.set_slot(slot)
                evolve_result_item(result_item)
                result_item.owned = owned
                itemResults.append(result_item)
                vlist = []
                for vio in check_if_violates(or_item, slot, char, effective_overrides):
                    vlist.append(vio)
                violations[or_item.id] = vlist
                differences[or_item.id] = _get_difference(or_item, slot, char,
                                                          effective_overrides)
                if slot == 'weapon':
                    weapon_info[or_item.id] = _get_weapon_info(or_item, char,
                                                               effective_overrides)
        else:
            result_item = ModelResultItem(
                _worn_in_picker(char, structure, item, effective_overrides),
                effective_overrides)
            result_item.set_slot(slot)
            evolve_result_item(result_item)
            result_item.owned = (owned_ids is not None
                                 and _is_owned(structure, item, owned_ids))
            itemResults.append(result_item)
            vlist = []
            for vio in check_if_violates(item, slot, char, effective_overrides):
                vlist.append(vio)
            violations[item.id] = vlist
            differences[item.id] = _get_difference(item, slot, char,
                                                   effective_overrides)
            if slot == 'weapon':
                weapon_info[item.id] = _get_weapon_info(item, char,
                                                        effective_overrides)
    
            
    # evolve_result_item only puts the slot placeholder in .file.
    for ri in itemResults:
        ri.file = static(get_image_url(ri.type, ri.name))
    attach_acquisition(itemResults)

    response = {'items': itemResults,
                'violations': violations,
                'page': page,
                'max_page': max_page,
                'weapon_info': weapon_info,
                'differences': differences}
    
    json_response = jsonpickle.encode(response, unpicklable=False)
    
    return HttpResponseJson(json_response)

def _dracorune_rows(char, structure, entry, runes, owned_ids, inventory_only, overrides):
    """[(row key, piece, draconized ModelResultItem)] of a copy row, one per piece of its OR group that wears the rune."""
    key = entry.dracorune_key
    if entry.name in structure.or_items:
        pieces = structure.get_or_item_by_name(entry.name)
    else:
        pieces = [entry.item]
    rows = []
    for piece in pieces:
        owned = owned_ids is not None and piece.id in owned_ids
        if inventory_only and not owned:
            continue
        if not dracorune_terms.offers(piece, key, structure, runes):
            continue
        result_item = ModelResultItem(
            _worn_in_picker(char, structure, piece, overrides), overrides, (key, runes))
        if result_item.dracorune is None:
            continue
        result_item.owned = owned
        result_item.row_key = '%d|%s' % (piece.id, key)
        rows.append((result_item.row_key, piece, result_item))
    return rows

@require_POST
@locks_the_build
def switch_item(request, char_id):
    char = get_char_or_raise(request, char_id)
    item_name = request.POST.get('itemName', None)
    slot = request.POST.get('slot', None)
    if slot not in slots_for(char.game_version):
        return HttpResponseBadRequest()

    structure = get_structure()
    try:
        item = structure.get_item_by_id(int(item_name))
    except (TypeError, ValueError):
        item = None
    if item is None:
        # switch_item(None, slot) silently empties the slot.
        return HttpResponseBadRequest()
    if item.id in temporix_only_item_ids(structure) and not _picker_temporix(char):
        return HttpResponseBadRequest()
    if structure.get_type_name_by_id(item.type) != SLOT_NAME_TO_TYPE[slot]:
        # The picker only offers items of the slot's own type, and the solver
        # only ever fills a slot with that type. Anything else builds gear the
        # game cannot wear, and shared builds are public pages.
        return HttpResponseBadRequest()
    if not the_build_can_wear(char, item,
                              _worn_or_locked_elsewhere(char, structure, slot)):
        return HttpResponseBadRequest()
    dracorune = None
    if request.POST.get('dracorune'):
        runes = readable_runes(char.game_version)
        key = request.POST.get('dracorune')
        if not dracorune_terms.offers(item, key, structure, runes):
            return HttpResponseBadRequest()
        dracorune = (key, runes)
    read_solution_rolls(char)
    result = get_solution(char)
    if result is None:
        return HttpResponseBadRequest()
    worn = _switch(result, item, slot,
                   get_effective_stat_overrides(char) or None, dracorune, char)
    if dracorune is not None and worn.dracorune is None:
        return HttpResponseBadRequest()
    set_solution(char, result)
    if get_inclusions_dict(char).get(slot) == item.id:
        record_lock(char, slot, item.id)
        piece_additions.record_lock(char, slot, item.id)
    remove_cache_for_char(char_id)

    return HttpResponseText('ok')

@require_POST
@locks_the_build
def remove_item(request, char_id):
    char = get_char_or_raise(request, char_id)
    slot = request.POST.get('slot', None)
    if slot not in slots_for(char.game_version):
        return HttpResponseBadRequest()

    result = get_solution(char)
    if result is None:
        return HttpResponseBadRequest()
    result.switch_item(None, slot)
    set_solution(char, result)
    remove_cache_for_char(char_id)

    
    return HttpResponseText('ok')

def _get_difference(item, slot, char, stat_overrides=None, dracorune=None):
    result = get_solution(char)
    if result is None:
        return []
    current_stats = result.stats_total.copy()
    _switch(result, item, slot, stat_overrides, dracorune, char)
    new_stats = result.stats_total.copy()

    difference = {}
    for (stat, _) in current_stats.items():
        if stat in new_stats:
            if (new_stats[stat] - current_stats[stat] != 0):
                difference[stat] = new_stats[stat] - current_stats[stat]
        else:
            difference[stat] = 0 - current_stats[stat]
    for (stat, _) in new_stats.items():  
        if stat not in current_stats:
            difference[stat] = new_stats[stat]
            
    ordered_diff = sorted(iter(difference.items()),
                          key=lambda x: STAT_ORDER[x[0]])
    
    stats_lines = []
    for stat_key, stat_value in ordered_diff:
        stat_name = get_structure().get_stat_by_key(stat_key).name
        stats_lines.append(AttributeLine(stat_key, stat_value, stat_name))
    return stats_lines

def _weapon_of(structure, item):
    return structure.get_weapon_for_item(item) or structure.get_weapon_by_name(item.name)

def _swung(result_item, weapon_obj, result, stats):
    if getattr(result_item, 'non_crit_hits', None) is None:
        return NEUTRAL, weapon_obj.non_crit_hits, weapon_obj.crit_hits
    result_item.mage_weapon_smartly(stats, getattr(result, 'forge_choice', None))
    element = result_item.element_maged if result_item.is_mageable else NEUTRAL
    return element, result_item.non_crit_hits, result_item.crit_hits

def _get_weapon_rate(weapon, char, result, stat_overrides=None, dracorune=None):
    structure = get_structure()
    result_item = _switch(result, weapon, 'weapon', stat_overrides, dracorune)
    new_stats = result.stats_total.copy()
    weapon_obj = _weapon_of(structure, weapon)
    if weapon_obj is None:
        return 0

    element, hits, crit_hits = _swung(result_item, weapon_obj, result, new_stats)

    calculated_damage = {}
    for elementnew in DAMAGE_TYPES:
        calculated_damage[elementnew] = calculate_damage(hits[element],
                                                         new_stats, critical_hit=False, is_spell=False,
                                                         game_version=structure.game_version)
    
    total_damage = 0
    for damage in calculated_damage[element]:
        total_damage += (damage.min_dam + damage.max_dam)/2
    # Some Retro weapons have no weapon data, so no AP cost
    if not weapon_obj.ap:
        rating_non_crit = 0
    else:
        rating_non_crit = total_damage / float(weapon_obj.ap)
    
    
    if weapon_obj.has_crits:
        calculated_crit_damage = {}
        for elementnew in DAMAGE_TYPES:
            calculated_crit_damage[elementnew] = calculate_damage(crit_hits[element],
                                                             new_stats, critical_hit=True, is_spell=False,
                                                             game_version=structure.game_version)
         
        total_damage = 0
        for damage in calculated_crit_damage[element]:
            total_damage += (damage.min_dam + damage.max_dam)/2
        if not weapon_obj.ap:
            rating_crit = 0
        else:
            rating_crit = total_damage / float(weapon_obj.ap)
    
    crits_total = new_stats['ch']
    if weapon_obj.crit_chance_percent:
        crits_total += weapon_obj.crit_chance_percent

    if _CRIT_ODDS_RATING_BY_VERSION.get(structure.game_version, False):
        odds = _weapon_crit_odds(structure, weapon_obj, new_stats)
        rating = (rating_non_crit * (1 - odds) + rating_crit * odds
                  if odds else rating_non_crit)
    elif _weapon_can_crit(structure, weapon_obj):
        rating = (rating_non_crit * (100 - crits_total) + rating_crit * crits_total)/100
    else:
        rating = rating_non_crit

    return rating if rating > 0 else -rating

# A weapon that cannot crit is stored with base -1 on Retro, 0 on the other versions
_NO_BASE_NO_CRIT_VERSIONS = ('touch', 'touchbeta', 'retro', 'retrobeta', 'dofus2', 'dofus3', 'beta')
_CRIT_ODDS_RATING_BY_VERSION = {'dofus3': False, 'beta': False, 'dofus2': True,
                                'touch': True, 'retro': True}
_CRIT_ODDS_RATING_BY_VERSION['touchbeta'] = _CRIT_ODDS_RATING_BY_VERSION['touch']
_CRIT_ODDS_RATING_BY_VERSION['retrobeta'] = _CRIT_ODDS_RATING_BY_VERSION['retro']

def _weapon_can_crit(structure, weapon_obj):
    if not weapon_obj.has_crits:
        return False
    if structure.game_version in _NO_BASE_NO_CRIT_VERSIONS:
        return (weapon_obj.crit_chance or 0) > 0
    return True

def _weapon_crit_odds(structure, weapon_obj, stats):
    if not _weapon_can_crit(structure, weapon_obj):
        return 0.0
    return crit_chance(weapon_obj.crit_chance, stats, structure.game_version)

def _get_weapon_info(weapon, char, stat_overrides=None, dracorune=None):
    weapon_info = {}
    structure = get_structure()
    result = get_solution(char)
    if result is None:
        return weapon_info
    result_item = _switch(result, weapon, 'weapon', stat_overrides, dracorune, char)
    new_stats = result.stats_total.copy()
    weapon_obj = _weapon_of(structure, weapon)
    if weapon_obj is None:
        return weapon_info

    element, hits, crit_hits = _swung(result_item, weapon_obj, result, new_stats)

    weapon_info['is_mageable'] = result_item.is_mageable
    weapon_info['element_key'] = element
    weapon_info['element'] = _(ELEMENT_KEY_TO_NAME[element])
    damage = (getattr(result_item, 'conversions', None) or {}).get('damage')
    forge_item = (weapon_forge.item_name(structure.game_version, 'damage', damage[0],
                                         damage[1], get_supported_language())
                  if damage and damage[0] == element else None)
    weapon_info['forge_item'] = html.escape(forge_item) if forge_item else None
        
    calculated_damage = {}
    for elementnew in DAMAGE_TYPES:
        calculated_damage[elementnew] = calculate_damage(hits[element],
                                                         new_stats, critical_hit=False, is_spell=False,
                                                         game_version=structure.game_version)
    
    min_noncrit_dam = 0
    for damage in calculated_damage[element]:
        if damage.heals:
            min_noncrit_dam -= damage.min_dam
        else:
            min_noncrit_dam += damage.min_dam
            
    weapon_info['min_noncrit_dam'] = min_noncrit_dam
    
    max_noncrit_dam = 0
    for damage in calculated_damage[element]:
        if damage.heals:
            max_noncrit_dam -= damage.max_dam
        else:
            max_noncrit_dam += damage.max_dam
            
    weapon_info['max_noncrit_dam'] = max_noncrit_dam  
    
    if _weapon_can_crit(structure, weapon_obj):
    
        calculated_crit_damage = {}
        for elementnew in DAMAGE_TYPES:
            calculated_crit_damage[elementnew] = calculate_damage(crit_hits[element],
                                                         new_stats, critical_hit=True, is_spell=False,
                                                         game_version=structure.game_version)
    
        min_crit_dam = 0
        for damage in calculated_crit_damage[element]:
            if damage.heals:
                min_crit_dam -= damage.min_dam
            else:
                min_crit_dam += damage.min_dam
                
        weapon_info['min_crit_dam'] = min_crit_dam
        
        max_crit_dam = 0
        for damage in calculated_crit_damage[element]:
            if damage.heals:
                max_crit_dam -= damage.max_dam
            else:
                max_crit_dam += damage.max_dam
                
        weapon_info['max_crit_dam'] = max_crit_dam  
    
    
    solution = get_solution(char)
    rating = _get_weapon_rate(weapon, char, solution, stat_overrides, dracorune)
    weapon_info['rating'] = rating

    return weapon_info
