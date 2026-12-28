# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""DofusBook export page: the link, and what does not travel."""

import logging

from django.utils.translation import gettext as _

from django.http import Http404

from chardata import build_sites, dofusbook_export, export_count, roxx_norm
from chardata.dofusbook_import import WEAPON_FIELDS, read_weapon_code
from chardata.fashionista_build import _gelanos
from chardata.forgemagie_transcendance import rune_name
from chardata.inventory_solver import get_effective_stat_overrides
from chardata.solution import get_solution
from chardata.temporix_mode import solution_uses_temporix
from chardata.translation_util import LOCALIZED_ELEMENTS, localized_stat_name
from chardata.util import (get_char_or_raise, get_stats_and_scrolled,
                           set_response)
from chardata.weapon_forge_text import KIND_LABELS, conversion_line
from fashionistapulp import dracorune_terms, temporix, weapon_forge
from fashionistapulp.dofus_constants import NEUTRAL, STATS_NAMES
from fashionistapulp.exo_options import EXO_OPTIONS, exo_count, exo_per_item
from fashionistapulp.game_versions import get_game_version, is_beta
from fashionistapulp.structure import PET_VARIANT_ID_BASE, get_structure
from fashionistapulp.translation import get_supported_language

logger = logging.getLogger(__name__)


def _reasons():
    return {
        'unsupported_version': _('DofusBook has no site for this version of '
                                 'the game.'),
        'refused': _('DofusBook refused the request.'),
        'unreachable': _('DofusBook could not be reached. Try again later.'),
        'unreadable': _('DofusBook answered something we could not read.'),
        'empty': _('This build has no gear to send.'),
    }


def _solution(char):
    try:
        return get_solution(char)
    except Exception:
        logger.exception('could not read the solution of char %s', char.id)
        return None


def _worn_items(solution):
    """{slot: [ModelResultItem]} of worn items"""
    if solution is None:
        return {}
    porte = {}
    for slot, items in (solution.items or {}).items():
        gardes = [item for item in items
                  if getattr(item, 'item_added', False)
                  and getattr(item, 'name', None) != 'NoItem']
        if gardes:
            porte[slot] = gardes
    return porte


def _weapon_by_hand(solution, game_version):
    for item in _worn_items(solution).get('Weapon', []):
        conversions = getattr(item, 'conversions', None)
        if not conversions or not getattr(item, 'forge_explicit', False):
            continue
        choice = getattr(solution, 'forge_choice', None) or {}
        codes = dofusbook_export.weapon_codes(game_version, conversions)
        lines = []
        for kind, field, _key, _prefix in WEAPON_FIELDS:
            entry = (read_weapon_code(game_version, kind, codes[field])
                     if field in codes else None)
            if entry is not None:
                lines.append(conversion_line(game_version, kind, *entry))
            elif kind in conversions and kind in choice and choice[kind] is None:
                lines.append('%s: %s' % (KIND_LABELS[kind], LOCALIZED_ELEMENTS[NEUTRAL]))
        return lines
    return []


def _ankama_id(item, game_version):
    """Old pickles have no ankama_id: look it up in the build's version."""
    ankama = getattr(item, 'ankama_id', None)
    if ankama is not None:
        return ankama
    item_id = getattr(item, 'id', None)
    if item_id is None:
        return None
    catalogue = get_structure(game_version).get_item_by_id(item_id)
    return getattr(catalogue, 'ankama_id', None) if catalogue else None


def _named(item):
    return (getattr(item, 'localized_name', None)
            or getattr(item, 'name', None) or '')


def _points_and_scrolls(char):
    """Their `st` lists base stats in our order"""
    spent, scrolled = get_stats_and_scrolled(char)
    points = {}
    scrolls = {}
    for index, (element_name, _key) in enumerate(STATS_NAMES):
        points[index] = spent.get(element_name, 0)
        scrolls[index] = scrolled.get(element_name, 0)
    return points, scrolls


def _exos(char, solution=None):
    """The exo bits of the options, or of the exos the solve placed on the pieces worn."""
    if getattr(solution, 'exos_are_placed', False):
        drapeaux = 0
        for item in solution.item_list:
            if item.item_added and item.assumed_exo in _EXO_BIT_BY_KEY:
                drapeaux |= _EXO_BIT_BY_KEY[item.assumed_exo]
        return drapeaux
    from chardata.options import get_options
    options = get_options(char)
    drapeaux = 0
    if options.get('ap_exo'):
        drapeaux |= dofusbook_export.EXO_AP
    # 'gelano' is not the exo, the ring carries the MP itself
    if options.get('mp_exo') is True:
        drapeaux |= dofusbook_export.EXO_MP
    if options.get('range_exo'):
        drapeaux |= dofusbook_export.EXO_RANGE
    return drapeaux


_EXO_BIT_BY_KEY = {'ap': dofusbook_export.EXO_AP, 'mp': dofusbook_export.EXO_MP,
                   'range': dofusbook_export.EXO_RANGE}


def _exos_per_piece(char, solution, pieces):
    """(exo bits, stat keys with more exos than their one bit carries), counting each piece's own exo."""
    from chardata.options import get_options
    assumed = getattr(solution, 'exo_assumed', None)
    if assumed is None and not getattr(solution, 'exo_option_tops_owned', True):
        assumed = {key: sum(1 for item in solution.item_list
                            if item.item_added and item.assumed_exo == key)
                   for key, _option in EXO_OPTIONS}
    options = get_options(char)
    drapeaux, en_trop = 0, []
    for key, option in EXO_OPTIONS:
        nombre = pieces.get(key, 0) + (assumed.get(key, 0) if assumed is not None
                                       else exo_count(options.get(option)))
        if nombre:
            drapeaux |= _EXO_BIT_BY_KEY[key]
        if nombre > 1:
            en_trop.append(key)
    return drapeaux, en_trop


def _partial_scrolls(char, scrolls):
    """Stats whose scroll cannot travel: their format holds 100 or nothing."""
    force = dofusbook_export.vitality_scroll_is_forced(char.level)
    noms = []
    for index, (element_name, _key) in enumerate(STATS_NAMES):
        valeur = scrolls.get(index, 0)
        if index == 0 and force and valeur <= dofusbook_export.SCROLL_STEP:
            continue
        if valeur > 0 and valeur != dofusbook_export.SCROLL_STEP:
            noms.append(localized_stat_name(element_name, char.game_version))
    return noms


def _forgemagie(overrides, structure, item_by_ankama, their_values):
    """({position in their `fm`: total}, [stat keys with no position], exo bits, {exo stat key: pieces})"""
    positions = dofusbook_export.index_by_stat_key()
    totaux, sans_place = {}, []
    drapeaux = 0
    pieces = {}
    for ankama, item_id in sorted(item_by_ankama.items()):
        jets = overrides.get(item_id)
        if not jets:
            continue
        leurs = their_values.get(ankama) or {}
        for stat_id, valeur in sorted(jets.items()):
            stat = structure.get_stat_by_id(stat_id)
            if stat is None:
                continue
            position = positions.get(stat.key)
            if position is None:
                if stat.key not in sans_place:
                    sans_place.append(stat.key)
                continue
            ecart = int(valeur) - int(leurs.get(dofusbook_export.VE[position], 0))
            if not ecart:
                continue
            # One exo point per stat for the whole build
            if position in dofusbook_export.EXO_INDEXES:
                if ecart > 0:
                    drapeaux |= dofusbook_export.EXO_BIT_BY_INDEX[position]
                    pieces[stat.key] = pieces.get(stat.key, 0) + 1
                continue
            totaux[position] = totaux.get(position, 0) + ecart
    return totaux, sans_place, drapeaux, pieces


def _pet_bonus_forge(structure, item_by_ankama, their_values, overrides, game_version):
    """({position in their `fm`: total}, [stat keys with no position]) of what a fed pet gives beyond the pet of their catalogue."""
    base = PET_VARIANT_ID_BASE.get(game_version)
    positions = dofusbook_export.index_by_stat_key()
    totals, unplaced = {}, []
    for ankama, item_id in sorted(item_by_ankama.items()):
        item = structure.get_item_by_id(item_id) if base and (item_id or 0) >= base else None
        if item is None:
            continue
        theirs = their_values.get(ankama) or {}
        own = {}
        for stat_id, value in item.stats:
            if stat_id not in (overrides.get(item_id) or {}):
                key = structure.get_stat_by_id(stat_id).key
                own[key] = own.get(key, 0) + value
        unplaced += [key for key in own if key not in positions]
        for key, position in positions.items():
            stat = structure.get_stat_by_key(key)
            if stat is None or stat.id in (overrides.get(item_id) or {}):
                continue
            change = own.get(key, 0) - int(theirs.get(dofusbook_export.VE[position], 0))
            if change:
                totals[position] = totals.get(position, 0) + change
    return totals, unplaced


def _shiny_forge(structure, item_by_ankama, their_values, overrides):
    """Shiny bonus sent as forgemagie, like _forgemagie minus the exo bits."""
    shiny_by_id = temporix.shiny_items_by_id(structure)
    positions = dofusbook_export.index_by_stat_key()
    totaux, sans_place = {}, []
    for ankama, item_id in sorted(item_by_ankama.items()):
        shiny = shiny_by_id.get(item_id)
        if shiny is None or item_id in overrides:
            continue
        leurs = their_values.get(ankama) or {}
        valeurs = {}
        for stat_id, valeur in shiny.stats:
            valeurs[stat_id] = valeurs.get(stat_id, 0) + valeur
        for stat_id, valeur in sorted(valeurs.items()):
            stat = structure.get_stat_by_id(stat_id)
            if stat is None:
                continue
            position = positions.get(stat.key)
            if position is None:
                if stat.key not in sans_place:
                    sans_place.append(stat.key)
                continue
            ecart = int(valeur) - int(leurs.get(dofusbook_export.VE[position], 0))
            if ecart:
                totaux[position] = totaux.get(position, 0) + ecart
    return totaux, sans_place


def _rune_positions(item, positions, structure, theirs, overrides):
    """{position in their `fm`: change} a rune adds to the totals already sent, None when a line has no usable position."""
    stats = getattr(item, 'stats', None) or {}
    delta = dracorune_terms.variant_delta(getattr(item, 'undraconized_stats', None) or {}, stats)
    found = {}
    for key in delta:
        position = positions.get(key)
        if position is None or position in dofusbook_export.EXO_INDEXES:
            return None
        stat = structure.get_stat_by_key(key)
        if stat is not None and stat.id in overrides:
            sent = int(overrides[stat.id])
        else:
            sent = int(theirs.get(dofusbook_export.VE[position], 0))
        found[position] = found.get(position, 0) + int(stats.get(key, 0)) - sent
    return {position: change for position, change in found.items() if change}


def _worn_runes(retenus, connus, positions, structure, their_values, overrides):
    """[(rune and piece name, {position: change} or None)] of the draconized pieces that travel."""
    runes = []
    for _slot, paires in sorted(retenus.items()):
        for ankama, item in paires:
            rune = getattr(item, 'dracorune', None)
            if ankama not in connus or not rune:
                continue
            nom = _named(item)
            if rune.get('name'):
                nom = '%s (%s)' % (rune['name'], nom)
            runes.append((('dracorune', nom), _rune_positions(
                item, positions, structure, their_values.get(ankama) or {},
                overrides.get(getattr(item, 'id', None)) or {})))
    return runes


def _transcendence_positions(item, positions):
    """({position in their `fm`: bonus} or None when the stat has no position, exo bit) of a transcended piece's rune."""
    rune = getattr(item, 'transcendence_rune', None)
    position = positions.get(rune['stat_key'])
    if position is None:
        return None, 0
    if position in dofusbook_export.EXO_INDEXES:
        if rune['bonus'] != 1:
            return None, 0
        return {}, dofusbook_export.EXO_BIT_BY_INDEX[position]
    return {position: int(rune['bonus'])}, 0


def _worn_transcendences(retenus, connus, positions, pris=0):
    """([((kind, rune and piece name), {position: bonus} or None)], exo bits) of the transcended pieces that travel, an exo bit already taken keeping its rune home."""
    runes = []
    drapeaux = 0
    for _slot, paires in sorted(retenus.items()):
        for ankama, item in paires:
            rune = getattr(item, 'transcendence_rune', None)
            if ankama not in connus or not rune:
                continue
            nom = _named(item)
            titre = rune_name(rune, get_supported_language())
            if titre:
                nom = '%s (%s)' % (titre, nom)
            deltas, bit = _transcendence_positions(item, positions)
            if bit & (pris | drapeaux):
                deltas, bit = None, 0
            drapeaux |= bit
            runes.append((('transcendence', nom), deltas))
    return runes, drapeaux


def _carry_runes(runes, totaux, scrolls, level):
    """(forge, refused positions, names of the runes DofusBook cannot carry): a rune travels whole or not at all."""
    _base, refused_without = dofusbook_export.carriable_forge(totaux, scrolls, level)
    left = [nom for nom, deltas in runes
            if deltas is None or set(deltas) & set(refused_without)]
    carried = [(nom, deltas) for nom, deltas in runes
               if deltas is not None and not set(deltas) & set(refused_without)]
    while True:
        somme = dict(totaux)
        for _nom, deltas in carried:
            for position, change in deltas.items():
                somme[position] = somme.get(position, 0) + change
        forge, refused = dofusbook_export.carriable_forge(somme, scrolls, level)
        causes = set(refused) - set(refused_without)
        if not causes:
            return forge, refused, left
        left += [nom for nom, deltas in carried if set(deltas) & causes]
        carried = [(nom, deltas) for nom, deltas in carried
                   if not set(deltas) & causes]


def _named_stats(structure, game_version, keys):
    noms = []
    for key in keys:
        stat = structure.get_stat_by_key(key)
        if stat is not None:
            noms.append(localized_stat_name(stat.name, game_version))
    return noms


def _keys_of_positions(positions, wanted):
    par_position = {}
    for key, position in positions.items():
        par_position.setdefault(position, key)
    return [par_position[p] for p in wanted if p in par_position]


def _norm_slots(porte, game_version):
    """([(ankama id, worn item) or None per norm slot], names with no slot)."""
    slots = [None] * roxx_norm.SLOT_COUNT
    gelanos = _gelanos(get_structure(game_version))
    staying = []
    for type_name, items in sorted(porte.items()):
        places = [i for i, kind in enumerate(roxx_norm.SLOT_TYPES) if kind == type_name]
        for item in items:
            ankama = _ankama_id(item, game_version)
            if ankama is None and gelanos and getattr(item, 'id', None) == gelanos[0].id:
                ankama = gelanos[1].ankama_id
            free = [i for i in places if slots[i] is None]
            if not free or not ankama or not 0 < ankama <= 0xffff:
                staying.append(_named(item))
            else:
                slots[free[0]] = (ankama, item)
    return slots, staying


def _exo_wanted(char, solution):
    """Exos actually placed, or the options on builds without placement."""
    placed = getattr(solution, 'placed_exos', None)
    if placed is not None:
        return {key: 1 for _item_id, key in placed.values()}
    from chardata.options import get_options
    options = get_options(char)
    wanted = {}
    for key, option in EXO_OPTIONS:
        value = options.get(option)
        count = 1 if value is True else (0 if option == 'mp_exo' else exo_count(value))
        if count:
            wanted[key] = count
    return wanted


def _norm_lines(char, solution, slots, structure):
    """({slot: {stat id: our final value}}, {exo stat key: count no piece carries}, whether a shiny piece travels)."""
    overrides = get_effective_stat_overrides(char) or {}
    if solution is not None:
        overrides = solution.shown_overrides(overrides)
    shiny = (temporix.shiny_items_by_id(structure)
             if solution_uses_temporix(solution, char.game_version) else {})
    exo_ids = {key: getattr(structure.get_stat_by_key(key), 'id', None)
               for key, _option in EXO_OPTIONS}
    lines, held, shiny_used = {}, {}, False
    for slot, entry in enumerate(slots):
        item = structure.get_item_by_id(getattr(entry[1], 'id', None)) if entry else None
        if item is None:
            continue
        own = overrides.get(item.id) or {}
        source = shiny.get(item.id) if item.id in shiny and not own else item
        shiny_used |= source is not item
        catalogue = roxx_norm.catalogue_rolls(source)
        ours = dict(catalogue)
        ours.update(own)
        lines[slot] = ours
        raised = {stat_id for stat_id, value in own.items()
                  if value > catalogue.get(stat_id, 0)}
        for key, stat_id in exo_ids.items():
            if stat_id in raised:
                held[key] = held.get(key, 0) + 1
    unplaced = {}
    for key, count in _exo_wanted(char, solution).items():
        if count > held.get(key, 0):
            unplaced[key] = count - held.get(key, 0)
    return lines, unplaced, shiny_used


def _norm_pieces(slots, lines, structure):
    """([[(stat index, change)] per slot], stat keys their link has no index for)."""
    indexes = roxx_norm.stat_index_by_key()
    pieces = [[] for _ in range(roxx_norm.SLOT_COUNT)]
    staying = []
    for slot, ours in sorted(lines.items()):
        ankama = slots[slot][0]
        theirs = roxx_norm.default_rolls(
            roxx_norm.item_in_slot(structure, ankama, roxx_norm.SLOT_TYPES[slot])
            or structure.get_item_by_id(slots[slot][1].id))
        for stat_id in sorted(set(ours) | set(theirs)):
            change = ours.get(stat_id, 0) - theirs.get(stat_id, 0)
            stat = structure.get_stat_by_id(stat_id)
            if not change or stat is None:
                continue
            index = indexes.get(stat.key)
            if index is None or not -0x8000 <= change < 0x8000:
                if stat.key not in staying:
                    staying.append(stat.key)
                continue
            pieces[slot].append((index, change))
    return pieces, staying


def _norm_characteristics(char):
    """(capital per norm characteristic, scrolls, names that do not fit)."""
    from fashionistapulp.dofus_constants import get_soft_caps_for
    spent, scrolled = get_stats_and_scrolled(char)
    names = {key: name for name, key in STATS_NAMES}
    caps = get_soft_caps_for(char.game_version, char.char_class)
    capital, scrolls, staying = [], [], []
    for key in roxx_norm.characteristic_keys():
        name = names[key]
        cost = roxx_norm.capital_for(spent.get(name, 0), caps[key])
        scroll = scrolled.get(name, 0)
        if cost is None or cost > roxx_norm.MAX_CAPITAL or not 0 <= scroll <= 0xff:
            staying.append(localized_stat_name(name, char.game_version))
            cost, scroll = 0, 0
        capital.append(cost)
        scrolls.append(scroll)
    return capital, scrolls, staying


def _norm_weapon(solution, game_version):
    """(norm element, potion bit) of the weapon's element, (0, 1) when it does not fit."""
    for item in _worn_items(solution).get('Weapon', []):
        conversions = getattr(item, 'conversions', None)
        if not conversions or not getattr(item, 'forge_explicit', False):
            return 0, 1
        choices = set(conversions.values())
        if len(choices) != 1:
            return 0, 1
        element, tier = choices.pop()
        if element not in weapon_forge.ELEMENTS:
            return 0, 1
        percents = {weapon_forge.percent(game_version, kind, tier) for kind in conversions}
        for bit, percent in roxx_norm.POTION_PERCENT.items():
            if percents == {percent}:
                return weapon_forge.ELEMENTS.index(element) + 1, bit
        return 0, 1
    return 0, 1


def _rune_names(slots):
    """(Dracorune names, transcendence rune names) of the pieces that travel."""
    dracorunes, transcendences = [], []
    for entry in slots:
        if entry is None:
            continue
        item = entry[1]
        rune = getattr(item, 'dracorune', None)
        if rune:
            dracorunes.append('%s (%s)' % (rune['name'], _named(item))
                              if rune.get('name') else _named(item))
        rune = getattr(item, 'transcendence_rune', None)
        if rune:
            titre = rune_name(rune, get_supported_language())
            transcendences.append('%s (%s)' % (titre, _named(item))
                                  if titre else _named(item))
    return sorted(dracorunes), sorted(transcendences)


def norm_token(char, solution):
    """(token, details for the page) of a build in the RoxxSolver norm."""
    structure = get_structure(char.game_version)
    slots, staying = _norm_slots(_worn_items(solution), char.game_version)
    lines, unplaced, shiny_used = _norm_lines(char, solution, slots, structure)
    pieces, forge_staying = _norm_pieces(slots, lines, structure)
    indexes = roxx_norm.stat_index_by_key()
    global_lines = [(indexes[key], count) for key, count in sorted(unplaced.items())
                    if key in indexes]
    exos_left = [key for key in sorted(unplaced) if key not in indexes]
    capital, scrolls, characteristics_staying = _norm_characteristics(char)
    element, potion = _norm_weapon(solution, char.game_version)
    token = roxx_norm.encode({
        'level': max(1, min(int(char.level), roxx_norm.MAX_LEVEL)),
        'class': roxx_norm.class_index(char.char_class) or 0,
        'gender': 1 if char.gender == 1 else 0,
        'ids': [entry[0] if entry else 0 for entry in slots],
        'capital': capital,
        'scrolls': scrolls,
        'pieces': pieces,
        'global': global_lines,
        'name': roxx_norm.link_name(char.name),
        'element': element,
        'potion': potion,
    })
    return token, {
        'slots': slots,
        'staying': staying,
        'forge_travels': any(pieces) or bool(global_lines),
        'forge_staying': forge_staying + exos_left,
        'characteristics_staying': characteristics_staying,
        'weapon_travels': bool(element),
        'shiny_travels': shiny_used,
    }


def _norm_page(request, char, params, solution):
    token, detail = norm_token(char, solution)
    if not any(detail['slots']):
        params['error'] = _reasons()['empty']
        return set_response(request, 'chardata/dofusbook_export.html', params)
    structure = get_structure(char.game_version)
    dracorunes, transcendences = _rune_names(detail['slots'])
    params.update({
        'norm': True,
        'link': dofusbook_export.norm_url(char.game_version,
                                          get_supported_language(), token),
        'going': sorted(_named(entry[1]) for entry in detail['slots'] if entry),
        'no_slot': sorted(detail['staying']),
        'forge_travels': detail['forge_travels'],
        'shiny_travels': detail['shiny_travels'],
        'weapon_by_hand': ([] if detail['weapon_travels']
                           else _weapon_by_hand(solution, char.game_version)),
        'forge_staying': _named_stats(structure, char.game_version,
                                      detail['forge_staying']),
        'characteristics_staying': detail['characteristics_staying'],
        'dracorunes_staying': dracorunes,
        'transcendences_staying': transcendences,
        'beta': is_beta(char.game_version),
    })
    response = set_response(request, 'chardata/dofusbook_export.html', params)
    export_count.count(request, export_count.DOFUSBOOK, char.id, char.game_version)
    return response


def dofusbook_export_page(request, char_id):
    if not build_sites.enabled(build_sites.DOFUSBOOK):
        raise Http404
    char = get_char_or_raise(request, char_id)
    params = {
        'char': char,
        'char_id': char.id,
        'version_label': get_game_version(char.game_version).label,
    }

    if not dofusbook_export.supports(char.game_version):
        params['error'] = _reasons()['unsupported_version']
        return set_response(request, 'chardata/dofusbook_export.html', params)

    solution = _solution(char)
    if dofusbook_export.uses_norm(char.game_version):
        return _norm_page(request, char, params, solution)
    porte = _worn_items(solution)
    retenus = {}
    restants = []
    codes_par_slot = dict(dofusbook_export.GROUPS)
    for slot, items in porte.items():
        codes = codes_par_slot.get(slot)
        gardes = []
        for item in items:
            ankama = _ankama_id(item, char.game_version)
            if codes is None or ankama is None or len(gardes) >= len(codes):
                restants.append(_named(item))
            else:
                gardes.append((ankama, item))
        if gardes:
            retenus[slot] = gardes
    groupes = dofusbook_export.group_ankama_ids(
        {slot: [a for a, _item in paires]
         for slot, paires in retenus.items()})
    if not any(groupes):
        params['error'] = _reasons()['empty']
        return set_response(request, 'chardata/dofusbook_export.html', params)

    try:
        # Their item values are the baseline for forgemagie
        leurs_entrees = dofusbook_export.stuffer_items(char.game_version,
                                                       groupes)
    except dofusbook_export.ExportError as erreur:
        params['error'] = _reasons().get(erreur.reason,
                                         _reasons()['unreadable'])
        return set_response(request, 'chardata/dofusbook_export.html', params)
    connus = dofusbook_export.ids_of(leurs_entrees)
    leurs_valeurs = dofusbook_export.their_line_values(leurs_entrees)

    partants = []
    item_par_ankama = {}
    for _slot, paires in retenus.items():
        for ankama, item in paires:
            if ankama in connus:
                partants.append(_named(item))
                item_par_ankama[ankama] = getattr(item, 'id', None)
            else:
                restants.append(_named(item))

    connus_par_groupe = dofusbook_export.keep_known(groupes, connus)
    points, scrolls = _points_and_scrolls(char)
    structure = get_structure(char.game_version)
    overrides = solution.shown_overrides(get_effective_stat_overrides(char) or {})
    totaux, sans_place, exos_des_jets, pieces_avec_exo = _forgemagie(
        overrides, structure, item_par_ankama, leurs_valeurs)
    bonus_du_familier, sans_place_du_familier = _pet_bonus_forge(
        structure, item_par_ankama, leurs_valeurs, overrides, char.game_version)
    sans_place += [key for key in sans_place_du_familier if key not in sans_place]
    for position, total in bonus_du_familier.items():
        if position in dofusbook_export.EXO_INDEXES:
            sans_place.append(_keys_of_positions(dofusbook_export.index_by_stat_key(), [position])[0])
        else:
            totaux[position] = totaux.get(position, 0) + total
    rayonnant = {}
    if solution_uses_temporix(solution, char.game_version):
        rayonnant, sans_place_rayonnant = _shiny_forge(
            structure, item_par_ankama, leurs_valeurs, overrides)
        sans_place += [key for key in sans_place_rayonnant
                       if key not in sans_place]
        for position, total in rayonnant.items():
            if position not in dofusbook_export.EXO_INDEXES:
                totaux[position] = totaux.get(position, 0) + total
    runes = _worn_runes(retenus, connus, dofusbook_export.index_by_stat_key(),
                        structure, leurs_valeurs, overrides)
    if exo_per_item(char.game_version):
        exos, exos_en_trop = _exos_per_piece(char, solution, pieces_avec_exo)
    else:
        exos, exos_en_trop = _exos(char, solution) | exos_des_jets, []
    transcendences, exos_des_runes = _worn_transcendences(
        retenus, connus, dofusbook_export.index_by_stat_key(), exos)
    exos |= exos_des_runes
    if runes or transcendences:
        forge, refusees, runes_restantes = _carry_runes(
            transcendences + runes, totaux, scrolls, char.level)
    else:
        forge, refusees = dofusbook_export.carriable_forge(totaux, scrolls,
                                                           char.level)
        runes_restantes = []
    # Shiny AP, MP and Range are real points, not the exo bit
    for position in dofusbook_export.EXO_INDEXES:
        if rayonnant.get(position):
            forge[position] = rayonnant[position]
    charge = dofusbook_export.payload(connus_par_groupe, char.level,
                                      points=points, scrolls=scrolls,
                                      exos=exos, forge=forge)
    params.update({
        'link': dofusbook_export.build_url(char.game_version,
                                           get_supported_language(), charge),
        'going': sorted(partants),
        'staying': sorted(restants),
        'partial_scrolls': _partial_scrolls(char, scrolls),
        'forge_travels': bool(forge) or bool(exos),
        'transcendences_travel': any(nom not in runes_restantes
                                     for nom, _deltas in transcendences),
        'shiny_travels': bool(rayonnant),
        'pet_bonus_travels': bool(bonus_du_familier),
        'weapon_by_hand': _weapon_by_hand(solution, char.game_version),
        'forge_staying': _named_stats(
            structure, char.game_version,
            sans_place + exos_en_trop + _keys_of_positions(
                dofusbook_export.index_by_stat_key(), refusees)),
        'vitality_scroll_forced': (
            dofusbook_export.vitality_scroll_is_forced(char.level)
            and scrolls.get(0, 0) < dofusbook_export.SCROLL_STEP),
    })
    dracorunes_restantes = [nom for sorte, nom in runes_restantes
                            if sorte == 'dracorune']
    transcendences_restantes = [nom for sorte, nom in runes_restantes
                                if sorte == 'transcendence']
    if dracorunes_restantes:
        params['dracorunes_staying'] = sorted(dracorunes_restantes)
    if transcendences_restantes:
        params['transcendences_staying'] = sorted(transcendences_restantes)
    response = set_response(request, 'chardata/dofusbook_export.html', params)
    export_count.count(request, export_count.DOFUSBOOK, char.id, char.game_version)
    return response
