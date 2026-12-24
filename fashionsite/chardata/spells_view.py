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

from chardata.encoded_char_id import decode_char_id
from chardata.fashion_action import fashion
from chardata.fight_turns import NEXT_TURN, TURNS_NOTE, share_of_hp, turns_field, turns_of_casts
from chardata.given_casts import given_spells, sources_left_out
from chardata.image_store import get_image_url, list_static_dir
from chardata.item_spells import without_unworn_item_spells
from chardata.models import Char
from chardata.solution import get_solution
from chardata.spell_buffs import (get_damage_spells_for_version, retro_spell_module,
                                  touch_spell_module)
from chardata.spell_localization import get_localized_spell_name
from chardata.spell_modifiers import (base_damage_bonus, bonus_stats,
                                      modified_cast, modified_range,
                                      raised_row, worn_spell_modifiers)
from chardata.spell_reference import (get_spell_reference, lasting_target_states,
                                      localized, reference_by_spell_id, state_name,
                                      target_state_name)
from chardata.turn_reach import (DEALT_AT, HIT_REACH, MELEE, MIN_DISTANCE, MIXED, RANGED, at_reach,
                                 dealt_at_reach, deals_damage, range_of, received_at_reach, turn_distance,
                                 turn_reach, within_reach)
from chardata.util import get_char_encoded_or_raise, get_char_or_raise, set_response
from chardata.weapon_forge_text import conversion_lines
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from static_s3.templatetags.static_s3 import static
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from fashionistapulp.game_versions import main_game
from fashionistapulp.given_spells import given_name, given_spell_table
from fashionistapulp.reserved_filenames import safe_asset_stem
from fashionistapulp.structure import get_current_game_version
from fashionistapulp.translation import get_supported_language

from fashionistapulp.dofus_constants import (DAMAGE_TYPES, NEUTRAL,
                                             NON_ELEMENTAL_HIT_TYPES, STAT_KEY_TO_NAME,
                                             percent_resist_cap)

import contextlib
import copy
import logging
import jsonpickle
import re

def _spells(request, char, is_guest, char_id, encoded_char_id=None):
    char_class = char.char_class
    
    solution = get_solution(char)
    if solution is None:
        return fashion(request, char_id, True)    

    digests = []
    weapons = solution.items['Weapon']
    if len(weapons) > 0:
        weapon = weapons[0]
        if weapon.item_added and hasattr(weapon, 'non_crit_hits'):
            web_digest = _create_weapon_web_digest(weapon)
            digests.append(web_digest)
    game_version = getattr(request, 'game_version', 'dofus3')
    spells_by_class = get_damage_spells_for_version(game_version)
    class_spells = spells_by_class.get(char_class, [])
    every_shared_spell = spells_by_class.get('default', [])
    shared_spells = without_unworn_item_spells(every_shared_spell, [solution])
    unworn = [spell for spell in every_shared_spell if spell not in shared_spells]
    reference = reference_by_spell_id(game_version, char_class)
    # The item spells every class casts have their own block
    shared_reference = reference_by_spell_id(game_version, 'default')
    partenaires = _variant_partner_names(
        class_spells + shared_spells, game_version,
        list(reference.values()) + list(shared_reference.values()))
    modifiers = worn_spell_modifiers(solution, game_version)
    from chardata.spell_combo import (boosts_the_weapon, damage_taken_for_version,
                                      hp_share_hits_for_version, without_rows_of_unknown_states)
    worn = _weapon_castable(solution)
    idle_masteries = [spell for spell in shared_spells if getattr(spell, 'weapon_boost', None)
                      and not boosts_the_weapon(spell, worn)]
    shared_spells = [spell for spell in shared_spells if spell not in idle_masteries]
    hp_shares = hp_share_hits_for_version(game_version)
    taken_by_bucket = damage_taken_for_version(game_version)
    for index, spell in enumerate(class_spells + shared_spells):
        spell_id = getattr(spell, 'spell_id', None)
        bucket = char_class if index < len(class_spells) else 'default'
        web_digest = _create_spell_web_digest(
            without_rows_of_unknown_states(spell, char.level), game_version, char.level, modifiers.get(spell_id),
            hp_share=hp_shares.get(bucket, {}).get(spell_id),
            taken=next((entry for entry in taken_by_bucket.get(bucket) or []
                        if entry['spell_id'] == spell_id), None))
        web_digest['variant_partner'] = partenaires.get(spell_id)
        entry = reference.get(spell_id) or shared_reference.get(spell_id)
        if entry is not None:
            web_digest['reference'] = _reference_digest(
                entry, modifiers.get(spell_id))
        digests.append(web_digest)
    # Spells that neither hurt nor buff
    shown ={getattr(spell, 'spell_id', None) for spell in class_spells}
    for spell_id, entry in reference.items():
        if spell_id not in shown:
            web_digest = _create_reference_web_digest(entry, game_version,
                                                      char.level,
                                                      modifiers.get(spell_id))
            web_digest['variant_partner'] = partenaires.get(spell_id)
            digests.append(web_digest)
    shown = {getattr(spell, 'spell_id', None) for spell in shared_spells + idle_masteries + unworn}
    digests.extend(_create_reference_web_digest(entry, game_version, char.level)
                   for spell_id, entry in shared_reference.items() if spell_id not in shown)
    for spell in idle_masteries:
        web_digest = _create_spell_web_digest(spell, game_version, char.level)
        web_digest['idle'] = True
        if spell.spell_id in shared_reference:
            web_digest['reference'] = _reference_digest(shared_reference[spell.spell_id])
        digests.append(web_digest)
    reach_percents = _reach_percents(char, solution, game_version, modifiers)
    for web_digest in digests:
        percents = reach_percents.get(web_digest.get('canonical', WEAPON_REACH))
        if percents:
            web_digest['reach_percent'] = percents
    # Local import: solution_view imports _best_combo from here
    from chardata.solution_view import pieces_above_the_character_level
    hors_niveau = pieces_above_the_character_level(char, solution)
    digests_json = jsonpickle.encode(digests, unpicklable=False)
    stats_json = jsonpickle.encode(solution.get_stats_total(), unpicklable=False)
    return set_response(request, 
                        'chardata/spells.html', 
                        {'request': request,
                         'is_guest': is_guest,
                         'encoded_char_id': encoded_char_id,
                         'user': request.user,
                         'digests_json': digests_json,
                         'non_elemental_hits_json': jsonpickle.encode(
                             list(NON_ELEMENTAL_HIT_TYPES), unpicklable=False),
                         'char_id': char_id,
                         'char_level': char.level,
                         'pieces_above_level': hors_niveau,
                         'pieces_above_level_text': ', '.join(
                             '%s %s' % (piece['name'], piece['level'])
                             for piece in hors_niveau),
                         # Retro states a critical rate as the X of 1/X.
                         'crit_is_fraction': main_game(game_version) == 'retro',
                         'heal_rounding': _heal_rounding(game_version) or '',
                         'char_stats_json': stats_json,
                         **_turns_of_the_page(request, char, solution, game_version),
                         'target_version': target_version(game_version),
                         'custom_rows': custom_target_rows(),
                         'resist_cap': percent_resist_cap(game_version),
                         'boost_fields': (boost_fields(game_version)
                                          if target_version(game_version) else []),
                         'canonical_path': (
                             spells_linked_path(char, encoded_char_id)
                             if char.link_shared and encoded_char_id else ''),
                         # The url carries the version, not the language
                         'hreflang_urls': {},
                         'no_class_spells': len(class_spells) == 0,
                         'names_are_english': _names_are_english(
                             game_version)},
                        char)


def _turns_of_the_page(request, char, solution, game_version):
    """The two panels, a slow turn 'waiting' for the page to ask for it alone."""
    from chardata.middleware import looks_like_a_robot
    from chardata.turn_limits import PAGE_CPU_SECONDS, SearchStopped, at_most
    from chardata.turn_requests import quick_searches

    def damage(search):
        return _best_combo(char, solution, game_version, start=_asked_start(request.GET), search=search)

    def defense(search):
        with at_most(0) if looks_like_a_robot(request) else contextlib.nullcontext():
            return _best_defense(char, solution, game_version, search=search)

    panels = {}
    with quick_searches(request, PAGE_CPU_SECONDS):
        for name, panel in (('best_combo', damage), ('best_defense', defense)):
            try:
                panels[name] = panel(True)
            except SearchStopped:
                panels[name] = panel(False)
    return panels


def _variant_partner_names(spells, game_version, entries=()):
    """{spell id: localized name of its variant partner}"""
    from chardata.spell_variants import variant_of
    langue = get_supported_language()
    noms = {}
    for spell in spells:
        spell_id = getattr(spell, 'spell_id', None)
        if spell_id is not None and spell_id not in noms:
            noms[spell_id] = _localized_spell_name(spell.name, langue,
                                                   game_version, spell_id)
    for entry in entries:
        spell_id = entry.get('id')
        if spell_id is not None and spell_id not in noms:
            noms[spell_id] = localized(entry, 'name', langue)
    par_variante = {}
    for spell_id in noms:
        variante = variant_of(game_version, spell_id)
        if variante is not None:
            par_variante.setdefault(variante, []).append(spell_id)
    partenaires = {}
    for groupe in par_variante.values():
        if len(groupe) != 2:
            continue
        premier, second = groupe
        partenaires[premier] = noms[second]
        partenaires[second] = noms[premier]
    return partenaires


def _reference_digest(entry, modifiers=None):
    """What the game says about a spell, in the reader's language."""
    language = get_supported_language()
    digest = {'description': localized(entry, 'description', language),
              'kind': localized(entry, 'kind', language),
              'ap': entry.get('ap'),
              'range': entry.get('range'),
              'per_turn': entry.get('per_turn'),
              'per_target': entry.get('per_target'),
              'cooldown': entry.get('cooldown'),
              'crit': entry.get('crit'),
              'duration': entry.get('duration')}
    if modifiers:
        digest.update(_modified_ranks(digest, modifiers))
    return digest


_CAST_KEYS = ('ap', 'per_turn', 'per_target', 'cooldown')


def _modified_ranks(digest, modifiers):
    """The cost, limits and range of each rank once the worn items apply."""
    lists = [digest.get(key) for key in _CAST_KEYS]
    out = {key: list(values) for key, values in zip(_CAST_KEYS, lists)
           if values}
    for rank in range(max([len(values) for values in lists if values] or [0])):
        now = [values[min(rank, len(values) - 1)] if values else None
               for values in lists]
        for key, value in zip(_CAST_KEYS, modified_cast(*now, modifiers)):
            if key in out and rank < len(out[key]):
                out[key][rank] = value
    if digest.get('range'):
        out['range'] = [modified_range(span, modifiers)
                        for span in digest['range']]
    return out


def _item_notes(modifiers, game_version):
    """['Item: -1 AP, +1 per turn'], one line per worn item changing the spell."""
    phrases = {}
    for modifier in modifiers or ():
        phrase = _modifier_phrase(modifier, game_version)
        if phrase:
            phrases.setdefault(modifier.item_name, []).append(phrase)
    return [str(_ITEM_NOTE) % {'item': name, 'changes': ', '.join(changes)}
            for name, changes in phrases.items()]


def _modifier_phrase(modifier, game_version):
    value = '%+d' % modifier.amount
    if modifier.kind == 'ap_cost':
        return _('%(ap)s AP') % {'ap': value}
    if modifier.kind == 'per_turn':
        return '%s %s' % (value, _('per turn'))
    if modifier.kind == 'per_target':
        return '%s %s' % (value, _('per target'))
    if modifier.kind == 'cooldown':
        return '%s %s' % (_('Cooldown'), value)
    if modifier.kind == 'cooldown_set':
        return '%s %d' % (_('Cooldown'), modifier.amount)
    if modifier.kind == 'critical':
        # Retro counts critical hits as the X of 1/X, not in percent
        if main_game(game_version) == 'retro':
            return '%s %s' % (value, _('crit'))
        return '%s%% %s' % (value, _('crit'))
    if modifier.kind == 'damage':
        return _('%(value)s damage') % {'value': value}
    if modifier.kind == 'base_damage':
        return _('%(value)s base damage') % {'value': value}
    if modifier.kind == 'heals':
        return '%s %s' % (value, _('Heals'))
    if modifier.kind == 'max_range':
        return '%s %s' % (value, _('Range'))
    if modifier.kind == 'min_range':
        return '%s %s' % (value, _('Minimum range'))
    return ''


def _create_reference_web_digest(entry, game_version, char_level=None,
                                 modifiers=None):
    """A spell that neither hurts nor buffs, with no damage table."""
    language = get_supported_language()
    name = localized(entry, 'name', language)
    levels = entry.get('levels') or [1]
    return {'type': 'spell',
            'name': name,
            'canonical': name,
            'level': levels,
            **_reach(levels, char_level),
            'stacks': None,
            'image_url': _spell_image_url(
                _reference_icon_name(entry, name, game_version), game_version),
            'hit_number': 0,
            'non_crit_dams': None,
            'crit_dams': None,
            'aggregates': None,
            'is_linked': None,
            'special': None,
            'buff_scaling': None,
            'reference': _reference_digest(entry, modifiers),
            'item_notes': _item_notes(modifiers, game_version),
            'item_stats': bonus_stats(modifiers)}


# Retro and Touch spell icons are filed under their French names
SPELL_ICON_LANGUAGE = {'dofus3': 'en', 'beta': 'en', 'dofus2': 'en',
                       'retro': 'fr', 'touch': 'fr'}
SPELL_ICON_LANGUAGE['touchbeta'] = SPELL_ICON_LANGUAGE['touch']
SPELL_ICON_LANGUAGE['retrobeta'] = SPELL_ICON_LANGUAGE['retro']

_shared_icon_names = {}


def _icon_language(game_version):
    """The language a version's spell icons are filed under: its own entry, then its main game's."""
    return SPELL_ICON_LANGUAGE.get(game_version, SPELL_ICON_LANGUAGE.get(main_game(game_version), 'en'))


def _shared_icon_name_keepers(game_version):
    """{name: lowest id} for the names several spells share; the others are filed as "<name> (<id>)"."""
    if game_version not in _shared_icon_names:
        langue = _icon_language(game_version)
        ids_by_name = {}
        for entries in get_spell_reference(game_version).values():
            for entry in entries or []:
                name = localized(entry, 'name', langue)
                if name and entry.get('id') is not None:
                    ids_by_name.setdefault(name, set()).add(entry['id'])
        _shared_icon_names[game_version] = {
            name: min(ids) for name, ids in ids_by_name.items()
            if len(ids) > 1}
        for given in ((given_spell_table(game_version) or {}).get('spells') or {}).values():
            name = given['name'].get(langue)
            if name in ids_by_name:
                _shared_icon_names[game_version][name] = min(ids_by_name[name])
    return _shared_icon_names[game_version]


def _spell_icon_name(name, spell_id, game_version):
    keeper = _shared_icon_name_keepers(game_version).get(name)
    if keeper is not None and spell_id not in (None, keeper):
        return '%s (%s)' % (name, spell_id)
    return name


def _reference_icon_name(entry, shown_name, game_version=None):
    """The icon file's name, in the language that version files them under."""
    langue = _icon_language(game_version)
    name = localized(entry, 'name', langue) or shown_name
    return _spell_icon_name(name, entry.get('id'), game_version)


def _create_weapon_web_digest(weapon):
    web_digest = {}
    if weapon.is_mageable:
        web_digest['type'] = 'weapon'
        web_digest['element_maged'] = weapon.element_maged
    else:
        web_digest['type'] = 'weapon_non_mageable'
    web_digest['name'] = weapon.localized_name
    web_digest['level'] = weapon.level
    web_digest['item_notes'] = (conversion_lines(
        get_current_game_version(), getattr(weapon, 'conversions', None),
        kinds=('steal', 'heal')) if getattr(weapon, 'forge_explicit', False) else [])
    web_digest['image_url'] = static(get_image_url(weapon.type, weapon.name))
    # Same fields as a spell's reference
    web_digest['reference'] = {
        'description': '',
        'kind': getattr(weapon, 'weapon_type', '') or '',
        'ap': [weapon.ap] if getattr(weapon, 'ap', None) else None,
        'range': None,
        'per_turn': ([weapon.uses_per_turn]
                     if getattr(weapon, 'uses_per_turn', None) else None),
        'per_target': None,
        'cooldown': None,
        'crit': ([weapon.crit_chance]
                 if getattr(weapon, 'crit_chance', None) else None)}
    web_digest['hit_number'] = len(weapon.non_crit_hits)
    web_digest['non_crit_dams'] = _convert_weapon_damage(weapon.non_crit_hits)
    web_digest['crit_dams'] = _convert_weapon_damage(weapon.crit_hits)
    damage_indexes = []
    healing_indexes = []
    effect_indexes = []
    for i, hit_instance in enumerate(weapon.non_crit_hits[NEUTRAL]):
        if hit_instance.element in NON_ELEMENTAL_HIT_TYPES:
            effect_indexes.append(i)
        elif hit_instance.heals:
            healing_indexes.append(i)
        else:
            damage_indexes.append(i)
    aggregates = []
    if damage_indexes:
        aggregates.append(('', damage_indexes))
    if healing_indexes:
        aggregates.append(('', healing_indexes))
    for idx in effect_indexes:
        aggregates.append(('', [idx]))
    web_digest['aggregates'] = convert_aggregates(aggregates)
    
    return web_digest

_spell_reference_by_id_cache = {}


def _spell_reference_by_id(game_version):
    """{spell id: entry} across every class of the version's spell reference."""
    if game_version not in _spell_reference_by_id_cache:
        by_id = {}
        for entries in get_spell_reference(game_version).values():
            for entry in entries or []:
                spell_id = entry.get('id')
                if spell_id is not None:
                    by_id.setdefault(spell_id, entry)
        _spell_reference_by_id_cache[game_version] = by_id
    return _spell_reference_by_id_cache[game_version]


def _linked_spell_id(spell, game_version):
    """Id of the spell this one shares a slot with, looked up in its own class."""
    spell_id = getattr(spell, 'spell_id', None)
    for spells in get_damage_spells_for_version(game_version).values():
        if spell_id is None or not any(
                getattr(other, 'spell_id', None) == spell_id for other in spells):
            continue
        for other in spells:
            if other.name == spell.is_linked[1]:
                return getattr(other, 'spell_id', None)
    return None


def _localized_spell_name(name, language, game_version, spell_id=None):
    # Retro and Touch name maps are keyed by the French name
    version_names = None
    if main_game(game_version) == 'retro':
        version_names = retro_spell_module(game_version).RETRO_SPELL_NAMES
    elif main_game(game_version) == 'touch':
        version_names = touch_spell_module(game_version).TOUCH_SPELL_NAMES
    if version_names is not None:
        names = version_names.get(name)
        if not names and spell_id is not None:
            # The name map holds the damage spells only, the reference every class spell
            entry = _spell_reference_by_id(game_version).get(spell_id)
            if entry is not None and (entry.get('name') or {}).get('fr') == name:
                names = entry['name']
        if names:
            lang = (language or 'en').split('-')[0].lower()
            return names.get(lang) or names.get('fr') or name
        return name
    if spell_id is not None:
        given = given_name(game_version, spell_id, (language or 'en').split('-')[0].lower())
        if given:
            return given
        entry = _spell_reference_by_id(game_version).get(spell_id)
        # A spell named after its item (Ebony Dofus) keeps its own map entry
        if entry is not None and localized(entry, 'name', 'en') == name:
            return localized(entry, 'name', language) or name
    return get_localized_spell_name(name, language)


_own_spell_icons = {}


def _own_spell_icon_names(game_version):
    """Spells the version has its own icon for; the rest use the Dofus 3 folder."""
    if game_version not in _own_spell_icons:
        _own_spell_icons[game_version] = frozenset(
            name[:-4] for name in list_static_dir('chardata/spells/' + game_version)
            if name.endswith('.png'))
    return _own_spell_icons[game_version]


def _spell_image_url(spell_name, game_version):
    # Same escaped stem the scrapers write (Windows reserves names like Con)
    stem = safe_asset_stem(spell_name)
    if game_version in ('retro', 'touch'):
        spell_dir = 'chardata/spells/%s/' % game_version
    elif (game_version in ('beta', 'dofus2')
          and stem in _own_spell_icon_names(game_version)):
        spell_dir = 'chardata/spells/%s/' % game_version
    elif main_game(game_version) in ('retro', 'touch'):
        owner = (game_version if stem in _own_spell_icon_names(game_version)
                 else main_game(game_version))
        spell_dir = 'chardata/spells/%s/' % owner
    else:
        spell_dir = 'chardata/spells/'
    return static(spell_dir + stem + '.png')


def _weapon_castable(solution, reach=MIXED, distance=MIN_DISTANCE):
    """The equipped weapon as one more thing the turn can spend its AP on, None when out of reach."""
    from chardata.spell_combo import WeaponCastable
    weapons = (getattr(solution, 'items', None) or {}).get('Weapon') or []
    if not weapons:
        return None
    weapon = weapons[0]
    if not weapon.item_added or not hasattr(weapon, 'non_crit_hits'):
        return None
    if not getattr(weapon, 'ap', 0):
        return None
    castable = WeaponCastable(weapon)
    if not castable.alternatives or not within_reach([castable], reach, distance):
        return None
    return castable


WEAPON_REACH = object()


def _reach_percents(char, solution, game_version, modifiers):
    """{spell name, or WEAPON_REACH: [% per rank]} the spell table raises a hit by, as the best turn does: only what its reach keeps, {} in a Mixed turn."""
    from chardata.spell_combo import castable_spells
    reach, distance = turn_reach(char), turn_distance(char)
    stats = at_reach(dict(solution.get_stats_total()), reach, game_version)
    percent = dealt_at_reach(stats)
    if not percent:
        return {}
    names = {spell.name: len(spell.level_req) for spell
             in get_damage_spells_for_version(game_version).get(char.char_class, [])}
    ranks = max(names.values(), default=0)
    found = {name: [0] * ranks for name in names}
    for rank in range(ranks):
        castables = castable_spells(char.char_class, char.level, game_version,
                                    levels=dict.fromkeys(names, rank), modifiers=modifiers)
        for castable in within_reach(castables, reach, distance, range_of(stats)):
            if castable.name in found and deals_damage(castable):
                found[castable.name][rank] = percent
    if _weapon_castable(solution, reach, distance) is not None:
        found[WEAPON_REACH] = [percent] * len(DAMAGE_TYPES)
    return found


def _best_combo(char, solution, game_version, buff_state=None, levels=None,
                pushback=False, note_without_buffs=True, target=None, target_states=None,
                boosts=None, per_spell=False, same_casts_on=(), count_turns=False,
                count_reach=True, start=None, search=True):
    """Best cast order for one turn, on the target when one is given, or None when there is nothing to say; boosts are ally stat points added after the ticked buffs, per_spell adds each spell's one-cast damage on a target, same_casts_on the total of these casts on other targets, count_turns the turns that take all the target's HP; count_reach False leaves out % Melee and % Ranged, as the search prices a turn; start is one of spell_combo.starting_values, the default one when it is not; with search False the panel is 'waiting': its notes, and blank casts that keep its place."""
    from chardata.spell_combo import (ap_back_by_cast, best_turn, buffs_in_force, cast_cost,
                                      castable_spells, combat_ap,
                                      conditional_extras, counter_views_by_cast,
                                      damage_taken_by_cast, delayed_by_cast,
                                      delayed_damage, delayed_moments, gauge_by_cast,
                                      raised_by_assumed_states, relies_on_assumed_states,
                                      stacks_in_force, target_state_gate, without_idle_masteries)
    from chardata.elemental_states import elements_by_cast
    from chardata.turn_limits import UnfinishedTurn
    from chardata.removal_marks import set_off_by_cast
    reach, distance = turn_reach(char), turn_distance(char)
    weapon = _weapon_castable(solution, reach, distance)
    buff_state = without_idle_masteries(buff_state, game_version, weapon)
    stats = dict(solution.get_stats_total())
    for stat, delta in buffs_in_force(char.char_class, char.level,
                                      game_version, buff_state,
                                      levels, stats=solution.get_stats_total()).items():
        stats[stat] = stats.get(stat, 0) + delta
    for stat, delta in (boosts or {}).items():
        stats[stat] = stats.get(stat, 0) + delta
    # AP cap of the stored solve, like the stats
    from chardata.temporix_mode import solution_uses_temporix
    ap = combat_ap(stats.get('ap'), game_version,
                   temporix=solution_uses_temporix(solution, game_version))
    if count_reach:
        stats = at_reach(stats, reach, game_version)
    standing = stacks_in_force(char.char_class, char.level, game_version,
                               buff_state)
    spells = within_reach(castable_spells(char.char_class, char.level, game_version,
                                          levels=levels,
                                          modifiers=worn_spell_modifiers(solution,
                                                                         game_version),
                                          start=start, standing=standing, weapon=weapon,
                                          given=given_spells(solution, game_version)),
                          reach, distance, range_of(stats))
    if weapon is not None:
        spells = spells + [weapon]
    if not ap or not spells:
        return None
    offered = sorted({target_state_gate(spell) for spell in spells
                      if target_state_gate(spell) is not None})
    lasting = lasting_target_states(game_version, char.char_class)
    chosen = target_states or {}
    marked = frozenset(state for state in offered if chosen.get(state, state in lasting))
    again = [] if count_turns else None

    def turn_with(stats):
        return best_turn(stats, spells, ap, standing=standing,
                         game_version=game_version, pushback=pushback,
                         caster_level=char.level, target=target, target_states=marked,
                         reach=reach, distance=distance, again=again) if search else (0.0, [])

    raised = raised_by_assumed_states(stats, spells, char.level, game_version, reach)
    total, order = turn_with(raised)
    if raised is not stats and not relies_on_assumed_states(spells, order):
        if again:
            again.clear()
        total, order = turn_with(stats)
    else:
        stats = raised
    if search and not order and target is None:
        return None
    language = get_supported_language()
    by_name = {spell.name: spell for spell in spells}
    # best_turn counts delayed damage, the panel shows it apart
    later = delayed_damage(stats, spells, order, standing=standing,
                           game_version=game_version, target=target)
    moments = delayed_moments(spells, order)
    counted = {name: later.pop(name) for name in list(later)
               if _counts_its_late(by_name.get(name))}
    late_by_cast = (delayed_by_cast(stats, spells, order, standing=standing,
                                    game_version=game_version, target=target)
                    if counted else [0.0] * len(order))
    last_cast = {name: index for index, (name, _damage) in enumerate(order)}
    times_cast = {}
    for name, _damage in order:
        times_cast[name] = times_cast.get(name, 0) + 1
    limit_notes = _limit_notes(spells, order, times_cast, ap)
    under_by_cast = damage_taken_by_cast(spells, order)
    as_cast = counter_views_by_cast(spells, order, marked)
    given_back = ap_back_by_cast(spells, order)
    gauged = gauge_by_cast(spells, order)
    begun = _begun_by_cast(spells, order, standing)
    set_off = set_off_by_cast(spells, order)
    elements = elements_by_cast(spells, order)
    casts = []
    running = 0
    shown = 0
    earlier = {}
    for index, (name, damage) in enumerate(order):
        damage -= _late_share(by_name.get(name), name, later, times_cast, earlier.get(name, 0))
        held = counted.get(name, 0.0) if last_cast[name] == index else 0.0
        if name in counted:
            damage += held - late_by_cast[index]
        running += damage
        # Round the running total once, each cast is the difference
        before = shown
        shown = int(round(running))
        late_shown = int(round(held))
        castable = by_name[name]
        cast, counted_at = as_cast[index]
        if castable.is_spell:
            shown_name = _localized_spell_name(name, language, game_version,
                                               castable.spell_id)
            image_url = _spell_image_url(
                _spell_icon_name(name, castable.spell_id, game_version),
                game_version)
        else:
            shown_name = castable.weapon.localized_name
            image_url = static(get_image_url(castable.weapon.type,
                                             castable.weapon.name))
        casts.append({'name': shown_name,
                      'image_url': image_url,
                      'ap': cast_cost(cast, earlier.get(name, 0)),
                      'damage': shown - before - late_shown,
                      'late': late_shown,
                      'late_title': (str(_COUNTED_LATE_NOTE) % {'when': ', '.join(
                          str(_DELAYED_LABELS.get(when, when))
                          for when in moments.get(name, []))}
                          if late_shown else ''),
                      'running': shown,
                      'note': _with_condition_note(_with_begun_state_note(_with_first_turn_note(_with_assumed_state_note(
                          _with_ap_back_note(_with_counter_note(_with_gauge_note(
                              _with_set_off_note(_with_elements_note(_with_hand_note(
                                  _cast_note(cast, name, later, shown - before, game_version,
                                             earlier.get(name, 0)), cast),
                                  cast, elements and elements[index:index + 2], index + 1 == len(order), language),
                                  set_off[index], by_name, language, game_version),
                              castable, gauged and gauged[index:index + 2],
                              index + 1 == len(order), language, game_version),
                              castable, counted_at, game_version), cast, given_back[index]),
                          castable, index + 1 == len(order), language, game_version),
                          castable, earlier.get(name, 0)), begun.get(index), language, game_version),
                          castable, index + 1 == len(order), game_version),
                      'item_notes': _item_notes(
                          getattr(castable, 'modifiers', None), game_version),
                      'taken_notes': _taken_notes(castable, under_by_cast[index],
                                                  language, game_version, stats),
                      'hp_notes': _hp_share_lines(castable, language)[0],
                      'limit_mark': limit_notes.get(index, ('', ''))[0],
                      'limit_title': limit_notes.get(index, ('', ''))[1]})
        earlier[name] = earlier.get(name, 0) + 1
    late = []
    # Same rounding as the casts above
    cumul_differe = 0.0
    montre_differe = 0
    for name in sorted(later):
        castable = by_name[name]
        avant = montre_differe
        cumul_differe += later[name]
        montre_differe = int(round(cumul_differe))
        late.append({
            'name': (_localized_spell_name(name, language, game_version,
                                           castable.spell_id)
                     if castable.is_spell else castable.weapon.localized_name),
            'damage': montre_differe - avant,
            'label': ', '.join(str(_DELAYED_LABELS.get(when, when))
                               for when in moments.get(name, [])),
        })
    extras = []
    for name, trigger, damage in conditional_extras(
            stats, spells, order, standing=standing,
            game_version=game_version, caster_level=char.level,
            pushback=pushback, target=target, target_states=marked):
        castable = by_name[name]
        extras.append({
            'name': (_localized_spell_name(name, language, game_version,
                                           castable.spell_id)
                     if castable.is_spell else castable.weapon.localized_name),
            'damage': int(round(damage)),
            'label': str(_CONDITIONAL_LABELS.get(trigger, trigger)),
        })
    for name in dict.fromkeys(name for name, _damage in order):
        castable = by_name[name]
        for text in _hp_share_lines(castable, language)[1]:
            extras.append({'name': _localized_spell_name(
                name, language, game_version, castable.spell_id),
                'damage': None, 'label': text})
    au_plus_haut = all(getattr(castable, 'at_highest_rank', True)
                       for castable in spells
                       if getattr(castable, 'is_spell', False))
    shown_total = casts[-1]['running'] if casts else 0
    unfinished = isinstance(order, UnfinishedTurn)
    on_target = {}
    if target is not None:
        _raw, raw_order = best_turn(stats, spells, ap, standing=standing,
                                    game_version=game_version, pushback=pushback,
                                    caster_level=char.level, target_states=marked,
                                    reach=reach, distance=distance) if search else (0.0, [])
        unfinished = unfinished or isinstance(raw_order, UnfinishedTurn)
        on_target = _target_fields(
            target, shown_total,
            _burst_total(stats, spells, raw_order, standing, game_version)
            if raw_order else 0, HIT_REACH in stats)
        if per_spell:
            try:
                on_target['per_spell'] = _per_spell_damage(
                    stats, spells, standing, game_version, pushback, char.level, target,
                    marked, reach, distance)
            except Exception:
                logging.getLogger(__name__).exception('per spell damage failed')
        if same_casts_on:
            try:
                on_target['same_casts_on'] = _same_casts_on(
                    same_casts_on, stats, spells, order, ap, standing, game_version, pushback,
                    char.level, target, marked)
            except Exception:
                logging.getLogger(__name__).exception('same casts on a protected build failed')
        if count_turns:
            try:
                on_target['turns_to_take'] = None if unfinished else _turns_to_take(
                    stats, spells, ap, (total, order), shown_total, standing, game_version, pushback,
                    char.level, target, marked, reach, distance, again)
            except Exception:
                logging.getLogger(__name__).exception('turns to take the HP failed')
                on_target['turns_to_take'] = None
    return {'casts': casts if search else [{}] * WAITING_CASTS,
            **({} if search else {'waiting': True}),
            'without_buffs_note': (_without_buffs_note(
                stats, spells, order, ap, standing, game_version, pushback,
                char.level, shown_total, target, marked)
                if note_without_buffs else ''),
            'rank_note': str(_RANK_NOTES['highest' if au_plus_haut
                                         else 'picked']),
            # standing holds the buffs really in force, not every ticked box
            'buff_note': str(_BUFF_NOTES['on' if standing else 'off']),
            'melee_note': _melee_note(stats, target),
            'reach': reach,
            'reach_note': _reach_note(reach, distance),
            'item_effects_note': _item_effects_note([solution], game_version),
            'crit_failure_note': (str(_CRIT_FAILURE_NOTE)
                                  if main_game(game_version) == 'retro' else ''),
            'hand_note': _left_out_note(char, game_version, language),
            'unfinished_note': str(UNFINISHED_NOTE) if unfinished else '',
            'later': late,
            'later_total': montre_differe,
            'pushback': bool(pushback),
            'target_states': [
                {'id': state, 'checked': state in marked,
                 'label': _('Target starts the turn in the %(state)s state')
                 % {'state': target_state_name(game_version, state, language)}}
                for state in offered],
            'start': _start_choice(game_version, char.char_class, start, language),
            'can_push': any(getattr(spell, 'push_cells', 0)
                            for spell in spells),
            'total': shown_total,
            'ap_used': sum(cast['ap'] for cast in casts),
            'ap_given_back': sum(given_back),
            'ap_available': ap,
            'conditional': extras,
            **on_target}


def _turns_to_take(stats, spells, ap, shown, shown_total, standing, game_version, pushback,
                   caster_level, target, marked, reach, distance, again):
    """The turns these spells need to take the target's HP, as fight_turns.turns_of_casts, kept in the best_turn cache, None when they take too long to search; shown is the panel's turn."""
    from chardata.spell_combo import (BEST_TURN_CACHE_SECONDS, _turn_key, _variant_partners, best_turn,
                                      delayed_damage, delayed_moments)
    from chardata.turn_limits import checkpoint, kept_answer
    try:
        key = 'turns_to_take:' + _turn_key(stats, spells, ap, False, standing, game_version, pushback,
                                           caster_level, target, marked, reach)
    except Exception:
        key = None
    by_name = {spell.name: spell for spell in spells}

    def search(castables, left):
        if again:
            return again[0]({spell.name for spell in castables}, left)
        return best_turn(stats, castables, left, standing=standing, game_version=game_version,
                         pushback=pushback, caster_level=caster_level, target=target,
                         target_states=marked, reach=reach, distance=distance)

    def landed(castables, order):
        now = shown_total if order is shown[1] else _burst_total(
            stats, castables, order, standing, game_version, target)
        moments = delayed_moments(castables, order)
        later = sum(damage for name, damage in delayed_damage(
            stats, castables, order, standing=standing, game_version=game_version, target=target).items()
            if not _counts_its_late(by_name[name]) and set(moments[name]) <= set(NEXT_TURN))
        return now, int(round(later))

    def count():
        turns = turns_of_casts(target.hp, spells, _variant_partners(spells, game_version), ap, shown,
                               search, landed)
        return (None if checkpoint() else turns,)

    return (kept_answer(key, count, BEST_TURN_CACHE_SECONDS) if key else count())[0]


def _per_spell_damage(stats, spells, standing, game_version, pushback, caster_level, target,
                      marked, reach, distance):
    """{spell name: {'raw', 'on_target', 'raw_delayed', 'on_target_delayed'}} of one cast of each damage spell, as best_turn counts a cast: the delayed parts land after this turn and are not in raw and on_target."""
    from chardata.spell_combo import one_cast_damage
    found = {}
    for castable in spells:
        if not getattr(castable, 'is_spell', False):
            continue
        raw, raw_delayed = one_cast_damage(
            stats, castable, standing=standing, game_version=game_version, pushback=pushback,
            caster_level=caster_level, target_states=marked, reach=reach, distance=distance)
        landed, landed_delayed = one_cast_damage(
            stats, castable, standing=standing, game_version=game_version, pushback=pushback,
            caster_level=caster_level, target=target, target_states=marked, reach=reach,
            distance=distance)
        if raw or raw_delayed or landed or landed_delayed:
            found[castable.name] = {'raw': round(raw, 2), 'on_target': round(landed, 2),
                                    'raw_delayed': round(raw_delayed, 2),
                                    'on_target_delayed': round(landed_delayed, 2)}
    return found


def _heal_rounding(game_version):
    """defense_turn.heal_rounding, for the page script to round a heal as the server does."""
    from chardata.defense_turn import heal_rounding
    return heal_rounding(game_version)


def _defensive_turn(stats, char_class, char_level, game_version, ap, modifiers, search=True):
    """best_defensive_turn of these arguments, kept in the best_turn cache: a search can take seconds. {} when there is none, None when search is False and the cache has no answer."""
    import hashlib
    from django.core.cache import caches
    from chardata import defense_turn
    from chardata.spell_combo import BEST_TURN_CACHE_SECONDS
    from chardata.turn_limits import kept_answer
    from fashionistapulp.combat import rules as combat_rules
    rules = combat_rules.load_rules(game_version)
    parts = (game_version, char_class, char_level, ap, sorted(stats.items()),
             sorted((spell_id, sorted((modifier.kind, modifier.amount, modifier.item_id)
                                      for modifier in found))
                    for spell_id, found in modifiers.items()),
             defense_turn.rows_key(game_version), rules.key() if rules else None)
    key = 'best_defense:' + hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()
    if not search:
        return caches['best_turn'].get(key)
    return kept_answer(key, lambda: defense_turn.best_defensive_turn(
        stats, char_class, char_level, game_version, ap, modifiers=modifiers) or {}, BEST_TURN_CACHE_SECONDS)


def _defense_section(row):
    """Where the panel lists a row the defensive total leaves out: later, lasting, ally or conditional."""
    from chardata import defense_turn
    if row['group'] == 'ally':
        return 'ally'
    points = row['hp'] + row['shield']
    if row['group'] == 'later' and points:
        return 'later'
    if row['group'] in ('protection', 'vitality') or (
            row['group'] == 'later' and row['kind'] not in defense_turn.HEALS | defense_turn.SHIELDS
            and defense_turn.LISTED_KIND.get(row['kind'], 'protection') in ('protection', 'vitality')):
        return 'lasting'
    return 'conditional'


# What a protection does to each hit, kinds only Dofus Retro words
_PROTECTION_VALUES = {
    'hit_reduction': _lazy('-%(value)s per hit'),
    'hit_reflected': _lazy('%(value)s returned per hit'),
    'resist_elements': _lazy('%(value)s%% resistance'),
    'vitality_points': _lazy('+%(value)s vitality'),
}


def _protection_value(row):
    """The amount of a protection that is no number of HP, '' for one without any."""
    label = _PROTECTION_VALUES.get(row['kind'])
    if label is None:
        return ''
    value = '%d' % row['min'] if row['min'] == row['max'] else '%d-%d' % (row['min'], row['max'])
    return str(label) % {'value': value}


WAITING_CASTS = 7


def _best_defense(char, solution, game_version, search=True):
    """The best turn of heals and shields on the caster, as the panel beside the damage turn shows it, None for a version without one. With search False and no cached turn, the panel is 'waiting': its lists, and blank casts that keep its place."""
    from chardata import defense_turn
    from chardata.spell_combo import combat_ap
    from chardata.temporix_mode import solution_uses_temporix
    if game_version not in defense_turn.VERSIONS:
        return None
    stats = dict(solution.get_stats_total())
    ap = combat_ap(stats.get('ap'), game_version,
                   temporix=solution_uses_temporix(solution, game_version))
    try:
        turn = _defensive_turn(stats, char.char_class, char.level, game_version, ap,
                               worn_spell_modifiers(solution, game_version), search)
        waiting = turn is None
        if waiting:
            turn = defense_turn.turn_before_the_search(stats, char.char_class, char.level, game_version)
    except Exception:
        logging.getLogger(__name__).exception('best defensive turn failed')
        return None
    if not turn:
        return None
    language = get_supported_language()
    casts = []
    running = 0.0
    shown = 0
    for cast in turn['casts']:
        running += cast['hp'] + cast['shield']
        before = shown
        shown = int(round(running))
        casts.append({'name': _localized_spell_name(cast['spell'], language, game_version,
                                                    cast['spell_id']),
                      'image_url': _spell_image_url(
                          _spell_icon_name(cast['spell'], cast['spell_id'], game_version),
                          game_version),
                      'ap': cast['ap'],
                      'points': shown - before,
                      'running': shown})
    sections = {'later': {}, 'lasting': {}, 'ally': {}, 'conditional': {}}
    for row in turn['apart']:
        points = int(round(row['hp'] + row['shield']))
        section = _defense_section(row)
        rows = sections[section]
        kept = rows.get(row['spell_id'])
        if kept is None:
            rows[row['spell_id']] = {'name': _localized_spell_name(
                row['spell'], language, game_version, row['spell_id']), 'points': points,
                'up_to': row['reason'] == 'next_hit'}
        elif points > kept['points']:
            kept['points'] = points
        value = _protection_value(row) if section in ('lasting', 'ally') else ''
        if value and value not in rows[row['spell_id']].setdefault('amounts', []):
            rows[row['spell_id']]['amounts'].append(value)
    healed = int(round(turn['hp']))
    ap_used = sum(cast['ap'] for cast in casts)
    return {'casts': [{}] * WAITING_CASTS if waiting else casts,
            'waiting': waiting,
            'total': shown,
            'healed': healed,
            'shielded': shown - healed,
            'has_shields': defense_turn.has_shields(game_version),
            'crit_failure_note': str(_CRIT_FAILURE_NOTE) if main_game(game_version) == 'retro' else '',
            'later': list(sections['later'].values()),
            'lasting': list(sections['lasting'].values()),
            'on_ally': list(sections['ally'].values()),
            'conditional': list(sections['conditional'].values()),
            'assumes_states': bool(turn['assumed']),
            'unfinished_note': str(UNFINISHED_NOTE) if turn.get('unfinished') else '',
            'steals_apart': not turn['steals']['counted'] and any(
                row['group'] == 'steal' for row in turn['apart']),
            'item_effects_note': _protections_note([solution], game_version),
            'item_turns': _protections_by_turn(solution, char.level, stats, game_version),
            'ap_used': ap_used,
            'ap_given_back': turn['ap_back'],
            'ap_available': ap}


def _target_fields(target, total, raw_total, reach_counted=False):
    """The payload fields a target adds: who it is, the raw total, what is counted and what is not; reach_counted when the turn is made at one reach."""
    from chardata.targets import ELEMENTS
    from fashionistapulp.combat.rules import load_rules
    rules = load_rules(target.version)
    flat = target.flat or (None,) * len(ELEMENTS)
    resistances = [{'element': element, 'percent': target.percent[index],
                    'flat': flat[index],
                    'immune': element in target.immune_elements()}
                   for index, element in enumerate(ELEMENTS)]
    uncounted = []
    if not rules.enabled('F'):
        uncounted += ['%s %s' % (_TARGET_FIELD_LABELS[column], value)
                      for column, value in zip(_FLAT_COLUMNS, flat) if value]
        if target.crit_flat:
            uncounted.append('%s %s' % (_TARGET_FIELD_LABELS['critical_damage_reduction'],
                                        target.crit_flat))
    if target.push_flat:
        uncounted.append('%s %s' % (_TARGET_FIELD_LABELS['push_damage_reduction'],
                                    target.push_flat))
    if target.kind == 'build':
        uncounted += _build_uncounted(target, reach_counted)
    not_counted = []
    if uncounted:
        not_counted.append(str(_NOT_COUNTED_NOTE) % {'values': ', '.join(uncounted)})
    missing = [str(_TARGET_FIELD_LABELS[column]) for column in target.unknown
               if column in _TARGET_FIELD_LABELS]
    if missing:
        not_counted.append(str(_MISSING_NOTE) % {'values': ', '.join(missing)})
    if main_game(target.version) == 'retro':
        not_counted.append(str(_RETRO_ROLLS_NOTE))
    not_counted.append(str(_SUMMONS_NOTE))
    tolerance = rules.tolerance_per_hit
    if target.kind == 'build':
        from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
        who = {'token': target.token(), 'name': target.label, 'kind': 'build',
               'class': str(LOCALIZED_CHARACTER_CLASSES.get(target.char_class,
                                                            target.char_class or ''))}
    elif target.kind == 'custom':
        who = {'token': target.token(), 'name': target.label, 'kind': 'custom',
               'player': target.is_player}
    else:
        who = {'token': target.token(), 'name': target.label,
               'monster_id': target.ref[1], 'grade': target.ref[2]}
    if target.is_player:
        for line in resistances:
            line['counted'] = target.percent_of(line['element'])
    return {
        'target': dict(who, **{
                   'level': target.level, 'hp': target.hp,
                   'resistances': resistances, 'weak': target.weakest_elements(),
                   'critical_resistance': target.crit_flat,
                   'pushback_resistance': target.push_flat,
                   'hp_share': share_of_hp(total, target.hp)}),
        'raw_total': raw_total,
        'stages': {'counted': [{'stage': stage, 'label': str(_TARGET_STAGES[stage])}
                               for stage in rules.applied_order()],
                   'tolerance_per_hit': tolerance,
                   'note': (str(_TOLERANCE_NOTE) % {'points': tolerance}
                            if tolerance else '')},
        'not_counted': not_counted,
    }


def _build_uncounted(target, reach_counted=False):
    """The '<label> <value>' lines of a build target no stage counts: received melee and ranged % unless the turn is made at one reach, received weapon % and PvP lines when its version does not count them."""
    from fashionistapulp.combat.rules import load_rules
    counted = _RECEIVED_AT if reach_counted else ()
    if load_rules(target.version).weapon_received() is not None:
        counted += (_WEAPON_RECEIVED,)
    lines = ['%s %s' % (_TARGET_FIELD_LABELS[key], value)
             for key, value in zip(_RECEIVED_KEYS, target.received or ())
             if value and key not in counted]
    if not target.counts_pvp():
        for keys, values in ((_PVP_PERCENT_KEYS, target.pvp_percent),
                             (_PVP_FLAT_KEYS, target.pvp_flat)):
            lines += ['%s %s' % (_TARGET_FIELD_LABELS[key], value)
                      for key, value in zip(keys, values or ()) if value]
    return lines


def _limit_notes(spells, order, times_cast, ap):
    """{cast index: (mark, sentence)} where a spell's limit cut the turn."""
    from chardata.spell_combo import ap_back_by_cast, cast_cost
    par_nom = {}
    for castable in spells:
        nom = (castable.spell.name if getattr(castable, 'is_spell', False)
               else castable.weapon.localized_name)
        par_nom[nom] = castable
    dernier = {}
    rendus = {}
    for index, ((nom, _damage), rendu) in enumerate(zip(order, ap_back_by_cast(spells, order))):
        dernier[nom] = index
        rendus[nom] = rendus.get(nom, 0) + rendu
    notes = {}
    for nom, index in dernier.items():
        castable = par_nom.get(nom)
        if castable is None:
            continue
        limite = getattr(castable, 'limit', None)
        cout = getattr(castable, 'cost', 0)
        combien = times_cast.get(nom, 0)
        if not limite or not cout or combien < limite:
            continue
        if (sum(cast_cost(castable, cast) for cast in range(combien + 1))
                - rendus[nom] > ap):
            # Out of AP anyway
            continue
        notes[index] = ('%d/%d' % (combien, limite), str(_LIMIT_NOTE))
    return notes


def _received_label(stats):
    """The name of the resistance to the reach the stats are marked with."""
    return str(_TARGET_FIELD_LABELS[_RECEIVED_AT[0 if stats[HIT_REACH] == MELEE else 1]])


def _melee_note(stats, target=None):
    """The sentence on % melee and % ranged: which ones a turn made at one reach counts, else that the build's are not counted; '' when there is none."""
    if HIT_REACH in stats:
        counted = [str(_REACH_STATS[stats[HIT_REACH]])] if dealt_at_reach(stats) else []
        if target is not None and received_at_reach(stats, target):
            counted.append(_received_label(stats))
        return str(_REACH_COUNTED_NOTE) % {'stats': ', '.join(counted)} if counted else ''
    if not any(stats.get(cle) for cle in _UNCOUNTED_STATS):
        return ''
    return str(_MELEE_NOTE) % {'melee': _REACH_STATS[MELEE], 'ranged': _REACH_STATS[RANGED]}


def _hand_note(char, game_version, language):
    """The sentence naming the spells of the class whose hits are those of the cards held, which no turn counts, or ''."""
    names = [_localized_spell_name(spell.name, language, game_version, spell.spell_id)
             for spell in get_damage_spells_for_version(game_version).get(char.char_class) or ()
             if getattr(spell, 'held_hand', False) and char.level >= spell.level_req[0]]
    return str(_HAND_NOTE) % {'spells': ', '.join(names)} if names else ''


def _ap_left_out_note(char, game_version):
    """The sentence naming the AP the class's spells give under a condition no turn assumes, or ''."""
    on_touch = main_game(game_version) == 'touch'
    said = (_TOUCH_AP_LEFT_OUT_NOTES if on_touch else _AP_LEFT_OUT_NOTES).get(char.char_class)
    if not said or not (on_touch or main_game(game_version) in _MODERN_GAMES):
        return ''
    if on_touch:
        AP_BACK_NOT_COUNTED = touch_spell_module(game_version).TOUCH_AP_BACK_NOT_COUNTED
    elif game_version == 'beta':
        from fashionistapulp.dofus_constants_beta import AP_BACK_NOT_COUNTED
    elif main_game(game_version) == 'dofus2':
        from fashionistapulp.dofus_constants_dofus2 import AP_BACK_NOT_COUNTED
    else:
        from fashionistapulp.dofus_constants import AP_BACK_NOT_COUNTED
    left_out = {entry['spell_id'] for entry in AP_BACK_NOT_COUNTED.get(char.char_class) or ()
                if 'condition' in entry['why']}
    opened = any(spell.spell_id in left_out and char.level >= spell.level_req[0]
                 for spell in get_damage_spells_for_version(game_version).get(char.char_class) or ())
    return str(said) if opened else ''


def _left_out_note(char, game_version, language):
    """What the turn of the class leaves out whatever its target, or ''."""
    return ' '.join(note for note in (_hand_note(char, game_version, language),
                                      _ap_left_out_note(char, game_version)) if note)


def _protections_note(solutions, game_version):
    """The sentence naming the worn items and sets whose own spell protects their wearer or gives a spell no turn casts, or ''."""
    from chardata.item_protections import worn_protections
    language = get_supported_language()
    names = dict.fromkeys(name for solution in solutions
                          for name in worn_protections(solution, game_version) + sources_left_out(
                              solution, game_version, language, unread_only=False))
    return str(_ITEM_EFFECTS_NOTE) % {'items': ', '.join(names)} if names else ''


def _protection_amount(kind, amount, level, stats, game_version):
    """What an amount of item_protections gives, worded for this build."""
    from django.utils.translation import ngettext
    from chardata.defense_turn import percent_of_level
    if kind == 'shield_percent_level':
        points = percent_of_level(level, amount, game_version)
        return ngettext('%(counter)s shield point', '%(counter)s shield points', points) % {'counter': points}
    if kind == 'heal_percent_max_hp':
        points = max(int(stats.get('hp', 0) or 0), 0) * amount // 100
        return ngettext('%(counter)s HP restored', '%(counter)s HP restored', points) % {'counter': points}
    if kind == 'received_multiplier':
        amount -= 100
    elif kind.endswith('_lost'):
        kind, amount = kind[:-len('_lost')], -amount
    label = _ITEM_PROTECTION_VALUES.get(kind)
    return str(label) % {'value': amount if kind == 'heal_percent_suffered' else '%+d' % amount} if label else ''


def _protections_by_turn(solution, level, stats, game_version):
    """{'worn': the worn items with what they give on the turns that alone decide it, 'by_fight': the names of those the fight decides}, None when no turn alone decides any."""
    from chardata.item_protections import decided_by_the_fight, protection_turns, worn_protection_spells
    turns, by_fight = protection_turns(game_version), decided_by_the_fight(game_version)
    items, others = [], []
    for name, spell_ids in worn_protection_spells(solution, game_version).items():
        lines = []
        for one in [one for spell_id in spell_ids for one in turns.get(spell_id, ())]:
            amount = _protection_amount(one['kind'], one['amount'], level, stats, game_version)
            wording = _EVERY_SO_MANY_TURNS if 'every' in one else (
                _ON_ONE_TURN if one['first'] == one['last'] else _ON_THESE_TURNS)
            if amount:
                lines.append(str(wording) % {'first': one['first'], 'last': one['last'],
                                             'every': one.get('every'), 'amount': amount})
        if lines:
            items.append({'name': name, 'lines': lines})
        if by_fight.intersection(spell_ids):
            others.append(name)
    return {'worn': items, 'by_fight': ', '.join(others)} if items else None


def _item_effects_note(solutions, game_version):
    """The sentence naming the worn items whose special effects would change the total, or ''."""
    from fashionistapulp.item_effects import EQUIVALENT_KEYS, load_effect_table
    entries = ((load_effect_table(game_version) or {}).get('items') or {}).values()
    final_by_id = {}
    for entry in entries:
        keys = [key for key, amount in (entry.get('equivalents') or {}).items()
                if amount and key in EQUIVALENT_KEYS
                and key not in _EQUIVALENTS_WITHOUT_DAMAGE]
        keys += entry.get('damage_without_amount') or ()
        if keys and entry.get('rule') not in _RULES_THE_TURN_APPLIES:
            for item_id in entry.get('site_ids') or ():
                final_by_id[item_id] = 'final' in keys
    names = {}
    for solution in solutions:
        worn = set()
        for piece in getattr(solution, 'item_list', None) or ():
            if getattr(piece, 'item_added', False):
                worn.add(piece.id)
                if piece.id in final_by_id:
                    name = piece.localized_name or piece.name
                    names[name] = names.get(name) or final_by_id[piece.id]
        for name, final in _set_effects_left_out(worn, getattr(solution, 'sets', None) or (), final_by_id):
            names[name] = names.get(name) or final
        for name in sources_left_out(solution, game_version, get_supported_language()):
            names.setdefault(name, False)
    if not names:
        return ''
    note = _ITEM_FINAL_DAMAGE_NOTE if any(names.values()) else _ITEM_EFFECTS_NOTE
    return str(note) % {'items': ', '.join(names)}


def _set_effects_left_out(worn, sets, final_by_id):
    """[(set name, whether its effect is worth final damage)] of the worn sets giving an effect of final_by_id that no worn piece gives by itself."""
    if not worn or not sets or not final_by_id:
        return []
    from chardata.own_value import _given_passives
    from fashionistapulp.structure import get_structure
    sources = get_structure().passive_sources
    found = []
    for spell_id in sorted(_given_passives(worn, sets)):
        passive = sources[spell_id]
        carriers = [item_id for item_id in passive.items if item_id in final_by_id]
        if not carriers or worn & set(passive.items):
            continue
        fewest = dict(passive.sets)
        final = any(final_by_id[item_id] for item_id in carriers)
        found += [(one.localized_name or one.name, final) for one in sets
                  if one.id in fewest and one.number_of_items >= fewest[one.id]]
    return found


def _cast_note(castable, name, later, damage, game_version=None, cast=0):
    """Why a cast shows zero, or which group the cast after `cast` earlier ones counted, or ''."""
    from chardata.spell_combo import cast_label
    if int(round(damage)):
        if getattr(castable, 'counts_both_runs', False):
            return str(_CAST_NOTES['both runs'])
        group = cast_label(castable, cast)
        if group:
            label = _localized_aggregate_label(group, game_version)
            if label:
                note = _CAST_NOTES['prey' if getattr(castable, 'recast_needs_prey', False) else 'group']
                return str(note) % {'group': label}
        return ''
    if name in later:
        return str(_CAST_NOTES['delayed'])
    if (getattr(castable, 'hits', None)
            or _hp_share_rows_at_full_hp(castable)):
        return ''
    if getattr(castable, 'buffs', None) or getattr(castable, 'taken', None):
        return str(_CAST_NOTES['buff'])
    return ''


def _with_counter_note(note, castable, counted_at, game_version=None):
    """The note, plus the counter value the cast was counted at when it is not the start one and changed the cast."""
    from chardata.spell_combo import counter_face
    counter = getattr(castable, 'counter', None) or {}
    value = counted_at.get(counter.get('id'))
    if value is None or value == counter['start']:
        return note
    if counter_face(counter, value) == counter_face(counter, counter['start']):
        return note
    label = _counter_label(counter, value, castable, game_version)
    if not label or label in note:
        return note
    added = str(_CAST_NOTES['counter']) % {'counter': label}
    return '%s; %s' % (note, added) if note else added


def _counter_label(counter, value, castable, game_version=None):
    """What the counter's value is shown as: a counter only a mark's hit feeds by the group of the cast it picks, else ''."""
    if not counter.get('fed'):
        return _localized_aggregate_label('Counter %s=%s' % (counter['id'], value), game_version)
    from chardata.spell_combo import counter_holds
    rows = [tuple(indexes) for gates, indexes in counter.get('faces') or () if counter_holds(gates, value)]
    groups = {tuple(indexes): label for label, indexes in castable.spell.get_effects_digest().aggregates or []}
    group = groups.get(rows[0]) if len(rows) == 1 else None
    return _localized_aggregate_label(group, game_version) if group else ''


def _with_hand_note(note, cast):
    """The note, plus the base damage the cards held add to the cast."""
    raised = getattr(cast, 'hand_raise', 0)
    if not raised:
        return note
    added = str(_CAST_NOTES['hand']) % {'damage': raised}
    return '%s; %s' % (note, added) if note else added


def _with_elements_note(note, cast, places, last, language):
    """The note, plus the new combination the cast makes, the characteristic it steals and what the combinations before it add to its base damage."""
    from chardata.elemental_states import combined_by
    if not places:
        return note
    added = []
    before, after = places
    raised = getattr(cast, 'element_raise', 0)
    if raised:
        added.append(str(_CAST_NOTES['combinations']) % {'damage': raised})
    if after[3] != before[3]:
        added.append(str(_CAST_NOTES['steal']) % {'value': after[3][1], 'stat': _(STAT_KEY_TO_NAME[after[3][0]])})
    for one in () if last else dict.fromkeys(combined_by(cast, before)):
        if one not in before[1]:
            power, taken = cast.elements['made'][one]
            names = cast.elements['names'][one]
            added.append(str(_CAST_NOTES['combination' if taken == 100 else 'hurting combination']) % {
                'combination': names.get((language or 'en').split('-')[0].lower()) or names['en'],
                'power': power, 'percent': taken - 100})
    return '; '.join(([note] if note else []) + added)


def _with_set_off_note(note, set_off, by_name, language, game_version):
    """The note, plus the spells cast before whose mark on the target this cast sets off."""
    for name, times in set_off:
        added = str(_CAST_NOTES['set off']) % {
            'spell': _localized_spell_name(name, language, game_version, by_name[name].spell_id), 'times': times}
        note = '%s; %s' % (note, added) if note else added
    return note


def _gauge_state(gauge, value, language, game_version):
    """The game's name of a Suffering level, a Rage value, the beast form, Sober or Drunk, '' for a caster in none."""
    if gauge['reads'] == 'life':
        level = next(place for place, (least, _final) in enumerate(gauge['final']) if value >= least)
        return _('Suffering %(level)s') % {'level': level} if level else ''
    states = gauge['states']
    if gauge['reads'] == 'drink':
        return state_name(game_version, states[value][0], language)
    if value == len(states) - 1:
        return next(filter(None, (state_name(game_version, state, language) for state in states[value])))
    return '%s %d' % (state_name(game_version, states[1][0], language), value)


def _with_gauge_note(note, castable, values, last, language, game_version):
    """The note, plus the Suffering, Rage or form the cast leaves its caster in when the next casts gain by it."""
    from chardata.spell_combo import caster_gauge, gauge_final, gauge_of
    if not values or last or values[0] == values[1]:
        return note
    final = [gauge_final(gauge_of([castable]), value) for value in values]
    gauge = caster_gauge(game_version, castable.gauge['class'])
    if final[0] == final[1] and gauge['reads'] != 'drink' and (castable.hits or gauge['reads'] == 'life'):
        return note
    added = _gauge_state(gauge, values[1], language, game_version)
    if final[0] != final[1]:
        added = str(_CAST_NOTES['gauge']) % {'state': added, 'percent': final[1]}
    return '%s; %s' % (note, added) if note else added


def _asked_start(values):
    """The starting life, Rage or drunkenness a request asks for, None without one."""
    asked = values.get('start') or ''
    return int(asked) if asked.isdecimal() and len(asked) < 4 else None


def _start_choice(game_version, char_class, start, language):
    """{'label', 'options': [{'value', 'label', 'selected'}]} of what the caster can start the turn with, None for a class whose hits read neither its life, its Rage nor its drunkenness."""
    from chardata.spell_combo import caster_gauge, starting_values
    values = starting_values(game_version, char_class)
    if not values:
        return None
    gauge = caster_gauge(game_version, char_class)
    life, drink = gauge['reads'] == 'life', gauge['reads'] == 'drink'

    def label(value):
        state = _gauge_state(gauge, value, language, game_version)
        if drink:
            return state
        if not life:
            return state if value == values[-1] else str(value)
        shown = '%d%%' % value
        return '%s (%s)' % (shown, state) if state else shown
    chosen = start if start in values else values[0]
    return {'label': _('Life at the start of the turn') if life else (
                _('State at the start of the turn') if drink else _('Rage at the start of the turn')),
            'options': [{'value': value, 'label': label(value), 'selected': value == chosen}
                        for value in values]}


def _with_ap_back_note(note, castable, gain=None):
    """The note, plus the AP the cast gave when it gave some, and what it takes on the next turn."""
    from chardata.spell_combo import ap_back
    gain = ap_back(castable) if gain is None else gain
    if not gain:
        return note
    by_card = (castable.spell.casting or {}).get('ap_gain')
    added = str(_CAST_NOTES['ap back' if by_card else 'ap given']) % {'ap': gain}
    lost = getattr(castable, 'ap_lost_next_turn', 0)
    if lost:
        added = '%s; %s' % (added, str(_CAST_NOTES['ap lost']) % {'ap': lost})
    return '%s; %s' % (note, added) if note else added


def _with_assumed_state_note(note, castable, last, language, game_version):
    """The note, plus the spell whose state the cast is counted in; a buff on the last cast raises nothing."""
    from chardata.spell_combo import assumed_states_relied_on
    for relied_on in assumed_states_relied_on(castable, last):
        names = _spell_reference_by_id(game_version)[relied_on['spell_id']]
        added = str(_CAST_NOTES['assumed state']) % {'spell': localized(names, 'name', language)}
        note = '%s; %s' % (note, added) if note else added
    return note


def _with_first_turn_note(note, castable, made):
    """The note, plus the turn of the fight the spell waits for, on its first cast alone."""
    turn = getattr(castable, 'first_turn', None)
    if not turn or made:
        return note
    added = str(_CAST_NOTES['first turn']) % {'turn': turn}
    return '%s; %s' % (note, added) if note else added


def _begun_by_cast(spells, order, standing):
    """{place: a spell giving the state the cast needs}, where neither an earlier cast nor a ticked buff gave it."""
    from chardata.spell_combo import held_states_by_cast
    by_name = {spell.name: spell for spell in spells}
    given = set().union(*(getattr(spell, 'gives_states', ()) for spell in spells
                          if (standing or {}).get(spell.name)))
    begun = {}
    for place, ((name, _damage), held) in enumerate(zip(order, held_states_by_cast(spells, order))):
        cast = by_name.get(name)
        read = set(getattr(cast, 'needs_states', ())) | held & set(getattr(cast, 'held_views', None) or ())
        for state in sorted(read - given):
            giver = next((spell for spell in spells if state in getattr(spell, 'gives_states', ())), None)
            if giver is not None:
                begun.setdefault(place, giver)
        given |= read | set(getattr(cast, 'gives_states', ()))
    return begun


def _with_begun_state_note(note, giver, language, game_version):
    """The note, plus the spell to have cast on an earlier turn, on the first cast in need of its state."""
    if giver is None:
        return note
    names = _spell_reference_by_id(game_version).get(giver.spell_id)
    added = str(_CAST_NOTES['assumed state']) % {
        'spell': localized(names, 'name', language) if names else giver.name}
    return '%s; %s' % (note, added) if note else added


def _with_condition_note(note, castable, last, game_version):
    """The note, plus what has to be true in the fight for the figure counted; a boost on the last cast raises nothing."""
    condition, raises = _COUNTED_UNDER.get(castable.spell_id, ('', False)) if castable.is_spell else ('', False)
    if (not condition or main_game(game_version) not in _MODERN_GAMES
            or raises and (last or not castable.buffs)):
        return note
    added = str(_CAST_NOTES[condition])
    return '%s; %s' % (note, added) if note else added


def _taken_line(taken, stacks, language, percent=None):
    """Ankama's damage taken line at the multiplier stacks of it make, '' without one."""
    lang = (language or 'en').split('-')[0].lower()
    template = taken.text.get(lang) or taken.text.get('en') or ''
    if not template:
        return ''
    percent = taken.percent if percent is None else percent
    value = 100 * (percent / 100.0) ** stacks
    if percent in (taken.percent, taken.critical):
        return template.replace('#1', str(int(round(value))))
    from django.utils import translation
    from django.utils.formats import number_format
    with translation.override(lang):
        return template.replace('#1', number_format('%.1f' % value, 1))


def _taken_notes(castable, under, language, game_version, stats):
    """The damage taken a cast puts on the target, then each one its hits land under."""
    from chardata.spell_combo import damage_taken_odds
    notes = []
    taken = getattr(castable, 'taken', None)
    if taken is not None:
        notes.append(_taken_line(taken, 1, language))
        critical = _taken_line(taken, 1, language, taken.critical)
        if taken.critical != taken.percent and critical:
            from django.utils import translation
            with translation.override(language):
                notes.append('%s (%s)' % (critical, _('Critical hit')))
    for source, stacks in under:
        line = _taken_line(source.taken, stacks, language, source.taken.weighted(
            damage_taken_odds(source, stats, game_version)))
        if line:
            notes.append('%s (%s)' % (line, _localized_spell_name(
                source.name, language, game_version, source.spell_id)))
    return [note for note in notes if note]


def _buff_casts(spells, order):
    """Spells the turn casts that only buff, with no hit of their own."""
    lances = {name for name, _damage in order}
    return {spell.name for spell in spells
            if spell.name in lances
            and (getattr(spell, 'buffs', None) or getattr(spell, 'gauge_steps', None)
                 or getattr(spell, 'gauge_keeps', None))
            and not getattr(spell, 'hits', None)}


def _counts_its_late(castable):
    """Whether the total counts the spell's delayed hit: a growing spell whose recast replaces it."""
    return bool(getattr(castable, 'recasts', None)) and not getattr(castable, 'late_once', False)


def _late_share(castable, name, later, times_cast, cast):
    """What the cast after `cast` earlier ones leaves for later on the panel: the spell's mean, all of it on the first cast when only that one lays it, none for a spell whose delayed hit the total counts."""
    if _counts_its_late(castable):
        return 0.0
    if getattr(castable, 'late_once', False):
        return 0.0 if cast else later.get(name, 0.0)
    return later[name] / times_cast[name] if name in later else 0


def _burst_total(stats, spells, order, standing, game_version, target=None, more=0.0):
    """Total as the panel shows it: the turn minus what lands later and is not counted, plus more."""
    from chardata.spell_combo import delayed_damage
    later = delayed_damage(stats, spells, order, standing=standing,
                           game_version=game_version, target=target)
    by_name = {spell.name: spell for spell in spells}
    times_cast = {}
    for name, _damage in order:
        times_cast[name] = times_cast.get(name, 0) + 1
    running = more
    shown = 0
    earlier = {}
    for name, damage in order:
        damage -= _late_share(by_name.get(name), name, later, times_cast, earlier.get(name, 0))
        earlier[name] = earlier.get(name, 0) + 1
        running += damage
        shown = int(round(running))
    return shown


def _same_casts_on(others, stats, spells, order, ap, standing, game_version, pushback, caster_level,
                   target, target_states):
    """[the panel's total of these casts on each other target, None for one worn by hits the total cannot place], None when the casts replayed on their own target are not the ones shown."""
    from chardata.spell_combo import same_turn
    from chardata.wearing import let_through

    def replayed(on, struck=None):
        return same_turn(stats, spells, ap, order, standing=standing, game_version=game_version,
                         pushback=pushback, caster_level=caster_level, target=on,
                         target_states=target_states, struck=struck)

    def total_on(other):
        if not other.wears:
            return _burst_total(stats, spells, replayed(other), standing, game_version, other)
        cast = {name for name, _damage in order}
        if any(_counts_its_late(spell) and getattr(spell, 'late_by_effect', None)
               for spell in spells if spell.name in cast):
            return None
        struck = []
        return _burst_total(stats, spells, replayed(other, struck), standing, game_version, other,
                            let_through(struck, other))

    again = replayed(target)
    if again is None or any(abs(damage - shown) > 1e-6
                            for (_name, damage), (_same, shown) in zip(again, order)):
        return None
    return [total_on(other) for other in others]


def _without_buffs_note(stats, spells, order, ap, standing, game_version,
                        pushback, caster_level, shown_total=None, target=None,
                        target_states=None):
    """The same turn without the buffs it casts, on the panel's scale."""
    from chardata.spell_combo import best_turn
    buffs = _buff_casts(spells, order)
    if not buffs:
        return ''
    restants = [spell for spell in spells if spell.name not in buffs]
    if not restants:
        return ''
    _total, ordre = best_turn(stats, restants, ap, standing=standing,
                              game_version=game_version, pushback=pushback,
                              caster_level=caster_level, target=target,
                              target_states=target_states)
    if not ordre:
        return ''
    montre = _burst_total(stats, restants, ordre, standing, game_version, target)
    # The turn is chosen with its late damage; this turn alone may favour no buff
    if shown_total is not None and montre >= shown_total:
        return ''
    return str(_WITHOUT_BUFFS_NOTE) % {'damage': montre}


def _reach(level_req, char_level):
    """Has the spell, and highest reachable rank; a None level allows all."""
    from chardata.spell_buffs import _decide_spell_level
    levels = list(level_req or [1])
    if char_level is None:
        return {'available': True, 'highest_level': len(levels) - 1}
    if char_level < levels[0]:
        return {'available': False, 'highest_level': 0}
    return {'available': True,
            'highest_level': _decide_spell_level(levels, char_level)}


def _always_land_by_rank(spell, digest):
    """{'non_crit': {rank: [indices]}, 'crit': {...}}, or None."""
    from chardata.spell_combo import rows_that_always_land
    attente = getattr(spell, 'conditional', None) or {}
    sortie = {}
    for cle, rangs in (('non_crit', digest.non_crit_dams),
                       ('crit', digest.crit_dams)):
        par_rang = {}
        for index, effets in enumerate(rangs or []):
            lignes = rows_that_always_land(digest, effets, attente)
            if not lignes:
                continue
            par_rang[str(index)] = list(lignes)
        if par_rang:
            sortie[cle] = par_rang
    return sortie or None


def _scored_faces_by_rank(spell, digest):
    """{'non_crit': {rank: [[indices], ...]}, 'crit': {...}, 'draw': bool}, or None."""
    if getattr(spell, 'held_hand', False):
        return {'non_crit': {}, 'crit': {}, 'draw': False}
    if not digest.aggregates and not getattr(spell, 'conditional', None):
        return None
    from chardata.spell_combo import Castable
    waiting = set(getattr(spell, 'conditional', None) or {})
    # Copy where only the waiting rows land
    later_spell = None
    if waiting:
        width = max([len(rows) for rows in
                     list(digest.non_crit_dams) + list(digest.crit_dams)] or [0])
        later_spell = copy.copy(spell)
        later_spell.conditional = {index: 'now' for index in range(width)
                                   if index not in waiting}
    scored = {'non_crit': {}, 'crit': {}, 'draw': False}
    for rank in range(len(spell.level_req)):
        now = Castable(spell, rank, False)
        later = Castable(later_spell, rank, False) if later_spell else None
        scored['draw'] = now.random_draw
        if now.worst_faces > 1:
            scored['worst'] = now.worst_faces
        for key, ranks, now_faces, later_faces in (
                ('non_crit', digest.non_crit_dams, now.plain_alternatives,
                 later.plain_alternatives if later else []),
                ('crit', digest.crit_dams, now.crit_alternatives,
                 later.crit_alternatives if later else [])):
            rows = ranks[rank] if rank < len(ranks) else []
            position = {id(row): index for index, row in enumerate(rows)}
            first = [[position[id(row)] for row in face]
                     for face in now_faces] or [[]]
            then = [[position[id(row)] for row in face]
                    for face in later_faces] or [[]]
            faces = [head + tail for head in first for tail in then]
            faces = [face for face in faces if face]
            if faces:
                scored[key][str(rank)] = faces
    return scored


_NAMES_LEFT_ENGLISH = {}


def _languages_left_english(game_version):
    """Languages whose spell names all equal the English ones."""
    if game_version in _NAMES_LEFT_ENGLISH:
        return _NAMES_LEFT_ENGLISH[game_version]
    if main_game(game_version) == 'touch':
        table = touch_spell_module(game_version).TOUCH_SPELL_NAMES
    elif main_game(game_version) == 'retro':
        table = retro_spell_module(game_version).RETRO_SPELL_NAMES
    else:
        table = None
    laissees = set()
    if table:
        langues = set()
        for par_langue in table.values():
            langues.update(par_langue)
        for langue in langues - {'en'}:
            noms = [(par_langue.get(langue), par_langue.get('en'))
                    for par_langue in table.values()]
            noms = [(mien, anglais) for mien, anglais in noms if mien]
            if noms and all(mien == anglais for mien, anglais in noms):
                laissees.add(langue)
    _NAMES_LEFT_ENGLISH[game_version] = laissees
    return laissees


def _names_are_english(game_version):
    return get_supported_language() in _languages_left_english(game_version)


def _hp_share_text(row, rank, language):
    lines = row.get('text') or []
    by_language = (lines[rank] if rank < len(lines) else None) or {}
    lang = (language or 'en').split('-')[0].lower()
    return by_language.get(lang) or by_language.get('en') or ''


def _hp_share_digest(entry, ranks, language):
    """{'normal': [[row, ...] per rank], 'critical': same or None} as the page draws them."""
    if not entry:
        return None
    from chardata.spell_combo import HP_SHARE_ELEMENTS, HpShare, counted_at_full_hp

    def drawn(rows):
        if rows is None:
            return None
        out = []
        for rank in range(ranks):
            lines = []
            for row in rows:
                percents = row.get('percent') or []
                if rank >= len(percents):
                    continue
                share = HpShare(HP_SHARE_ELEMENTS[row['element']], percents[rank])
                if not share.min_dam and not share.max_dam:
                    continue
                lines.append({'text': _hp_share_text(row, rank, language),
                              'element': share.element,
                              'percent': [share.min_dam, share.max_dam],
                              'counted': counted_at_full_hp(row),
                              'gated': bool(row.get('gate'))})
            out.append(lines)
        return out

    return {'normal': drawn(entry.get('normal')),
            'critical': drawn(entry.get('critical'))}


def _damage_taken_digest(entry, level_req, language):
    """{'normal', 'critical', 'waits'}: per rank, Ankama's damage taken line and its wait."""
    if not entry:
        return None
    from chardata.spell_combo import DamageTaken, damage_taken_rank
    digest = {'normal': [], 'critical': [], 'waits': []}
    for rank in range(len(level_req)):
        index = damage_taken_rank(entry, level_req, rank)
        if index is None or not entry['percent'][index]:
            for lines in digest.values():
                lines.append('')
            continue
        taken = DamageTaken(entry, index)
        digest['normal'].append(_taken_line(taken, 1, language))
        digest['critical'].append(_taken_line(taken, 1, language, taken.critical))
        placed = (entry.get('placed') or [None] * (index + 1))[index]
        wait = _CONDITIONAL_LABELS.get(placed) or _DELAYED_LABELS.get(placed)
        digest['waits'].append(str(wait) if placed and wait else '')
    return digest


def _hp_share_rows_at_full_hp(castable):
    """The rows of shares of HP a cast deals at full HP, at its rank."""
    from chardata.spell_combo import lands_at_full_hp
    entry = getattr(castable, 'hp_share', None)
    if not entry:
        return []
    rank = getattr(castable, 'hp_share_level', 0)
    rows = []
    for row in entry.get('normal') or []:
        percents = row.get('percent') or []
        if (rank < len(percents) and percents[rank] not in ('0', '0-0')
                and lands_at_full_hp(row)):
            rows.append(row)
    return rows


def _hp_share_lines(castable, language):
    """(counted, not counted) Ankama lines of the shares of HP a cast deals at full HP."""
    from chardata.spell_combo import counted_at_full_hp
    rank = getattr(castable, 'hp_share_level', 0)
    counted, uncounted = [], []
    for row in _hp_share_rows_at_full_hp(castable):
        text = _hp_share_text(row, rank, language)
        if text:
            (counted if counted_at_full_hp(row) else uncounted).append(text)
    return counted, uncounted


def _create_spell_web_digest(spell, game_version='dofus3', char_level=None,
                             modifiers=None, hp_share=None, taken=None):
    web_digest = {}
    digest = spell.get_effects_digest()
    current_language = get_supported_language()
    web_digest['type'] = 'spell'
    web_digest['name'] = _localized_spell_name(
        spell.name, current_language, game_version,
        getattr(spell, 'spell_id', None))
    # 'name' is translated; the combo endpoint matches on the untranslated name.
    web_digest['canonical'] = spell.name
    web_digest['level'] = spell.level_req
    web_digest.update(_reach(spell.level_req, char_level))
    web_digest['stacks'] = spell.stacks
    web_digest['image_url'] = _spell_image_url(
        _spell_icon_name(spell.name, getattr(spell, 'spell_id', None),
                         game_version), game_version)
    web_digest['hit_number'] = digest.hit_number
    web_digest['non_crit_dams'] = _raised_ranks(
        _convert_spell_damage(digest.non_crit_dams), modifiers)
    web_digest['crit_dams'] = _raised_ranks(
        _convert_spell_damage(digest.crit_dams), modifiers)
    web_digest['item_notes'] = _item_notes(modifiers, game_version)
    web_digest['item_stats'] = bonus_stats(modifiers)
    web_digest['aggregates'] = convert_aggregates(
        digest.aggregates, game_version,
        digest.non_crit_dams[0] if digest.non_crit_dams else None)
    # Rows that always land, outside the aggregate groups
    web_digest['always_land'] = _always_land_by_rank(spell, digest)
    web_digest['scored'] = _scored_faces_by_rank(spell, digest)
    web_digest['is_linked'] = (
        spell.is_linked[0],
        _localized_spell_name(spell.is_linked[1], current_language,
                              game_version,
                              _linked_spell_id(spell, game_version))
    ) if spell.is_linked else None
    web_digest['special'] = spell.special
    # AP each cast of the turn adds to the next one's cost, per rank
    web_digest['ap_growth'] = (getattr(spell, 'casting', None) or {}).get('ap_growth')
    web_digest['ap_growth_cap'] = (getattr(spell, 'casting', None) or {}).get('ap_growth_cap')
    web_digest['conditional'] = {
        str(index): str(_CONDITIONAL_LABELS.get(trigger, trigger))
        for index, trigger in (getattr(spell, 'conditional', None) or {}).items()}
    web_digest['delayed'] = {
        str(index): str(_DELAYED_LABELS.get(when, when))
        for index, when in (getattr(spell, 'delayed', None) or {}).items()}
    # A critical hit can have its own row list
    crit_delayed = getattr(spell, 'delayed_crit', None)
    web_digest['delayed_crit'] = (
        {str(index): str(_DELAYED_LABELS.get(when, when))
         for index, when in crit_delayed.items()}
        if crit_delayed is not None else None)
    web_digest['waiting_buffs'] = {
        str(index): str(_CONDITIONAL_LABELS.get(token) or _DELAYED_LABELS.get(token, token))
        for index, token in (getattr(spell, 'waiting_buffs', None) or {}).items()}
    web_digest['buff_scaling'] = spell.buff_scaling
    web_digest['hp_share'] = _hp_share_digest(hp_share, len(spell.level_req),
                                              current_language)
    web_digest['taken'] = _damage_taken_digest(taken, spell.level_req, current_language)
    return web_digest

def best_combo_json(request, char_id=0):
    return _best_combo_answer(request, get_char_or_raise(request, char_id))


def best_combo_linked_json(request, encoded_char_id):
    char_id = decode_char_id(encoded_char_id)
    if char_id is None:
        raise Http404('Could not decode char id: %s' % encoded_char_id)
    char = get_object_or_404(Char, pk=char_id)
    if char.deleted:
        raise Http404
    if not char.link_shared:
        raise PermissionDenied
    return _best_combo_answer(request, char)


@require_GET
@never_cache
def best_defense_json(request, char_id):
    """The defensive panel of the reader's own build, for a spells page that came without it."""
    return _best_defense_answer(request, get_char_or_raise(request, char_id))


@require_GET
@never_cache
def best_defense_linked_json(request, encoded_char_id):
    char = get_char_encoded_or_raise(encoded_char_id)
    if char.game_version != getattr(request, 'game_version', 'dofus3'):
        raise Http404
    return _best_defense_answer(request, char)


def _best_defense_answer(request, char):
    from chardata.turn_requests import answered
    return answered(request, lambda: _best_defense_response(request, char), {'html': ''})


def _best_defense_response(request, char):
    """{'html': the panel}, empty without one."""
    from django.http import JsonResponse
    from django.template.loader import render_to_string
    solution = get_solution(char)
    panel = None
    if solution is not None:
        panel = _best_defense(char, solution, getattr(request, 'game_version', 'dofus3'))
    return JsonResponse({'html': render_to_string('chardata/best_defense.html',
                                                  {'best_defense': panel}).strip()})


_CUSTOM_ELEMENT_NAMES = {'earth': _lazy('Earth'), 'fire': _lazy('Fire'), 'water': _lazy('Water'),
                         'air': _lazy('Air'), 'neut': _lazy('Neutral')}
_CUSTOM_ELEMENT_ICONS = {'earth': 'chardata/Strength.png', 'fire': 'chardata/Intelligence.png',
                         'water': 'chardata/Chance.png', 'air': 'chardata/Agility.png'}
_BOOST_ORDER = ('str', 'int', 'cha', 'agi', 'pow', 'powweap', 'dam', 'cridam', 'ch', 'final',
                'pshdam')
_BOOST_NAMES = {'str': 'Strength', 'int': 'Intelligence', 'cha': 'Chance', 'agi': 'Agility',
                'pow': 'Power', 'dam': 'Damage', 'cridam': 'Critical Damage',
                'ch': 'Critical Hits', 'final': 'Final Damage', 'negfinal': 'Final Damage',
                'pshdam': 'Pushback Damage', 'perspedam': '% Spell Damage',
                'perweadam': '% Weapon Damage', 'earthdam': 'Earth Damage',
                'firedam': 'Fire Damage', 'waterdam': 'Water Damage', 'airdam': 'Air Damage',
                'neutdam': 'Neutral Damage'}


def custom_target_rows():
    """[{'key', 'name', 'icon'}] of the elements of a typed target, in the order its token reads them."""
    from chardata.targets import ELEMENTS
    return [{'key': element, 'name': _CUSTOM_ELEMENT_NAMES[element],
             'icon': _CUSTOM_ELEMENT_ICONS.get(element, '')} for element in ELEMENTS]


def boost_fields(game_version):
    """[{'stat', 'label', 'min', 'max'}] of the ally boosts this version's buff spells make possible, in the order the box lists them."""
    from chardata.spell_combo import BOOST_FLOOR, BOOST_LIMIT, boostable_stats
    from chardata.translation_util import localized_stat_name
    stats = sorted(boostable_stats(game_version),
                   key=lambda stat: (_BOOST_ORDER.index(stat) if stat in _BOOST_ORDER
                                     else len(_BOOST_ORDER), stat))
    fields = []
    for stat in stats:
        label = localized_stat_name(_BOOST_NAMES[stat], game_version) if stat in _BOOST_NAMES \
            else stat
        if stat == 'powweap':
            label = '%s %s' % (localized_stat_name('Power', game_version), _('(weapons)'))
        fields.append({'stat': stat, 'label': label,
                       'min': BOOST_FLOOR.get(stat, -BOOST_LIMIT), 'max': BOOST_LIMIT})
    return fields


def target_version(game_version):
    """The version when a turn can be cast on a monster of it, else an empty string."""
    from chardata.targets import TARGET_VERSIONS
    from fashionistapulp.combat.rules import RecordError, load_rules
    try:
        if game_version in TARGET_VERSIONS and load_rules(game_version) is not None:
            return game_version
    except RecordError:
        pass
    return ''


@require_GET
@never_cache
def build_targets_json(request):
    """The viewer's own builds of this version, for the target picker."""
    from django.http import JsonResponse
    from chardata.targets import own_build_targets
    game_version = getattr(request, 'game_version', 'dofus3')
    if request.user.is_anonymous:
        return JsonResponse({'builds': []})
    return JsonResponse({'builds': own_build_targets(request, game_version)})


@require_GET
@cache_control(max_age=3600)
@vary_on_headers('Cookie', 'Accept-Language')
def monster_targets_json(request):
    """Monsters of this version whose name holds the query, with their grades, for the target picker."""
    from django.http import JsonResponse
    from chardata.targets import search_monsters
    query = (request.GET.get('q') or '')[:60]
    game_version = getattr(request, 'game_version', 'dofus3')
    try:
        monsters = search_monsters(game_version, query)
    except Exception:
        monsters = []
    return JsonResponse({'monsters': monsters})


def _best_combo_answer(request, char):
    from chardata.turn_limits import QUICK_CPU_SECONDS
    from chardata.turn_requests import answered
    return answered(request, lambda: _best_combo_response(request, char), {'best_combo': None},
                    robot_seconds=QUICK_CPU_SECONDS)


def _best_combo_response(request, char):
    import json
    from django.http import JsonResponse
    solution = get_solution(char)
    if solution is None:
        return JsonResponse({'best_combo': None})
    def posted(key):
        try:
            value = json.loads(request.POST.get(key) or '{}')
        except (ValueError, RecursionError):
            return {}
        return value if isinstance(value, dict) else {}

    game_version = getattr(request, 'game_version', 'dofus3')
    target, refused = None, ''
    if request.POST.get('target'):
        from chardata.targets import read_target
        try:
            target, refused = read_target(game_version, request.POST.get('target'),
                                          request=request)
        except Exception:
            target, refused = None, 'unreadable'
    arguments = (char, solution, game_version, posted('buff_state'),
                 posted('spell_levels'), request.POST.get('pushback') == 'true')
    from chardata.spell_combo import read_boosts
    boosts = read_boosts(game_version, posted('boosts'))
    extras = {'boosts': boosts} if boosts else {}
    start = _asked_start(request.POST)
    if start is not None:
        extras['start'] = start
    with_target = dict(extras, count_turns=True) if target is not None else extras
    if target is not None and request.POST.get('per_spell') == '1':
        with_target['per_spell'] = True
    choices = None
    if 'target_states' in request.POST:
        choices = {int(key): value for key, value in posted('target_states').items()
                   if str(key).isdecimal() and isinstance(value, bool)}
    try:
        if target is not None and target.kind == 'build':
            from chardata.duels import turn_on
            combo = turn_on(*arguments, target=target, target_states=choices, **with_target)
        else:
            combo = _best_combo(*arguments, target=target, target_states=choices,
                                **with_target)
    except Exception:
        if target is None:
            raise
        target, refused = None, 'unreadable'
        combo = _best_combo(*arguments, target_states=choices, **extras)
    response = {'best_combo': combo}
    if target is not None and target.kind in ('build', 'monster'):
        from chardata.duels import their_turn
        try:
            response['their_turn'] = their_turn(char, solution, target, game_version,
                                                arguments[-1])
        except Exception:
            response['their_turn'] = None
    if combo and 'turns_to_take' in combo:
        combo['turns'] = turns_field(combo.pop('turns_to_take'))
        if combo['turns'] or (response.get('their_turn') or {}).get('turns'):
            combo['not_counted'].append(str(TURNS_NOTE))
    if refused:
        response['target_refused'] = refused
        response['target_refused_note'] = str(_TARGET_REFUSED_NOTE)
    return JsonResponse(response)


def spells(request, char_id=0):
    char = get_char_or_raise(request, char_id)
    return _spells(request, char, False, char_id)

def spells_linked_path(char, encoded_char_id):
    """Canonical url of a shared build's spell page, same slug as base.html."""
    from urllib.parse import quote
    prefix = ('' if char.game_version in (None, '', 'dofus3')
              else '/' + char.game_version)
    slug = char.char_name or 'shared'
    return '%s/spells_linked/%s/%s/' % (
        prefix, quote(str(slug).encode('utf-8'), safe=''), encoded_char_id)


def spells_linked(request, char_name, encoded_char_id):
    char_id = decode_char_id(encoded_char_id)
    if char_id is None:
        raise Http404('Could not decode char id: %s' % encoded_char_id)

    char = get_object_or_404(Char, pk=char_id)
    if char.deleted:
        raise Http404
    if not char.link_shared:
        raise PermissionDenied
    if char.game_version != getattr(request, 'game_version', 'dofus3'):
        raise Http404
    
    return _spells(request, char, True, char_id, encoded_char_id)
    
def _raised_ranks(ranks, modifiers):
    """Damage rows per rank with the worn items' base damage, as copies."""
    amount = base_damage_bonus(modifiers)
    if not ranks or not amount:
        return ranks
    return [[raised_row(row, amount) for row in rows] for rows in ranks]


def _convert_spell_damage(base):
    if len(base[0]) == 0:
        return None
    return base
    
def _convert_weapon_damage(base):
    if base is None:
        return None
    actual_damages = []
    for element in DAMAGE_TYPES:
        actual_damages.append(base[element])
    return actual_damages
    

_BEST_ELEMENT = 'Hit in best element'
_WORST_ELEMENT = 'Hit in worst element'
# Retro's Bluff hits in Air or Water at random: one roll, not two hits
_RANDOM_ELEMENT = 'Hit in one random element'
# Topkaj draws one of its effect groups: faces of one value each
_DRAWN = 'Drawn at random'
# Bluff hits in every suit of the hand it draws; must match DRAWN_HAND_LABEL in itemscraper/generate_damage_spells.py
_DRAWN_HAND = 'Each element hits if one of its cards is drawn'
_PORTAL = 'Through a portal'
# Ebony Dofus poisons in the attack's element only: its five rows are one hit
_ATTACK_ELEMENT = 'Poison in the element of the attack'
_STACK_LABEL = re.compile(r'^Stack (\d+)(?: - (.+))?$')
_MP_LABEL = re.compile(r'^(\d+) MP used this turn$')
_STATE_LABEL = re.compile(r'^State (!?\d+(?:,!?\d+)*)(?: - (.+))?$')
_COUNTER_LABEL = re.compile(r'^Counter (\d+)([=<>])(\d+)(?: - (.+))?$')
# Faces of a hit split on the target, written by the generator's TARGET_CONDITIONS
_WITH_SHIELD = 'Target with shield points'
_WITHOUT_SHIELD = 'Target without shield points'
_NOT_A_SUMMON = 'Target that is not a summon'
_A_SUMMON = 'Target that is a summon'
_HP_UNDER_LABEL = re.compile(r'^Target with less than (\d+)% of its HP$')
_HP_AT_LEAST_LABEL = re.compile(r'^Target with (\d+)% of its HP or more$')
# Heads the generator writes over the rows of a thing the spell places
_PLACED_HEADS = {
    'Trap damage': _lazy('Trap damage'),
    'Trap heals': _lazy('Trap heals'),
    'Glyph damage': _lazy('Glyph damage'),
    'Glyph heals': _lazy('Glyph heals'),
    'Bomb damage': _lazy('Bomb damage'),
    'Bomb heals': _lazy('Bomb heals'),
}


def _localized_state_label(token, game_version):
    """State ids under their game names; '' when one is unknown."""
    language = get_supported_language()
    needed, absent = [], []
    for part in token.split(','):
        without = part.startswith('!')
        name = state_name(game_version, part.lstrip('!'), language)
        if not name:
            return ''
        (absent if without else needed).append(name)
    parts = []
    if needed:
        parts.append(_('With %(states)s') % {'states': ', '.join(needed)})
    if absent:
        text = _('Without %(states)s') % {'states': ', '.join(absent)}
        parts.append(text if not parts else text[0].lower() + text[1:])
    return ', '.join(parts)


def _localized_aggregate_label(label, game_version=None):
    """Generator labels are English and built by hand: translate by shape."""
    if label == _BEST_ELEMENT:
        return _('Hit in best element')
    if label == _WORST_ELEMENT:
        return _('Hit in worst element')
    if label == _RANDOM_ELEMENT:
        return _('Hit in one random element')
    if label == _DRAWN:
        return _('Drawn at random')
    if label == _DRAWN_HAND:
        return _('Each element hits if one of its cards is drawn')
    if label == _PORTAL:
        return _('Through a portal')
    if label == _ATTACK_ELEMENT:
        return _('Poison in the element of the attack')
    if label == _WITH_SHIELD:
        return _('Target with shield points')
    if label == _WITHOUT_SHIELD:
        return _('Target without shield points')
    if label == _NOT_A_SUMMON:
        return _('Target that is not a summon')
    if label == _A_SUMMON:
        return _('Target that is a summon')
    match = _HP_UNDER_LABEL.match(label)
    if match:
        return _('Target with less than %(percent)s%% of its HP') % {
            'percent': match.group(1)}
    match = _HP_AT_LEAST_LABEL.match(label)
    if match:
        return _('Target with %(percent)s%% of its HP or more') % {
            'percent': match.group(1)}
    match = _MP_LABEL.match(label)
    if match:
        return _('%(count)s MP used this turn') % {'count': match.group(1)}
    match = _STATE_LABEL.match(label)
    if match:
        head = _localized_state_label(match.group(1), game_version)
        rest = _localized_aggregate_label(match.group(2), game_version) if match.group(2) else ''
        return ' - '.join(str(part) for part in (head, rest) if part)
    match = _COUNTER_LABEL.match(label)
    if match:
        counter, sign, value, rest = match.groups()
        name = state_name(game_version, 'Ct' + counter,
                          get_supported_language()) or counter
        head = '%s %s %s' % (name, sign, value)
        if rest:
            return '%s - %s' % (head,
                                _localized_aggregate_label(rest, game_version))
        return head
    match = _STACK_LABEL.match(label)
    if match:
        stack = _('Stack %(count)s') % {'count': match.group(1)}
        rest = match.group(2)
        if rest:
            return '%s - %s' % (stack,
                                _localized_aggregate_label(rest, game_version))
        return stack
    from chardata.spell_combo import PLACED_LABEL
    match = PLACED_LABEL.match(label)
    if match:
        head = str(_PLACED_HEADS[match.group(1)])
        rest = match.group(2)
        # A state this version cannot name leaves the head alone
        if rest:
            rest = _localized_aggregate_label(rest, game_version)
        return '%s - %s' % (head, rest) if rest else head
    return _(label)


# Lazy: gettext at import would freeze the first language served
_COUNTED_LATE_NOTE = _lazy('Delayed hit, lands %(when)s: counted in the total.')

_DELAYED_LABELS = {
    'turn_begin': _lazy('at the start of a turn'),
    'turn_end': _lazy('at the end of a turn'),
    'later_turn': _lazy('on a later turn'),
    'double_dies': _lazy('when the double dies at the end of its third turn, '
                         'on the entities next to it'),
}

_REACH_STATS = {MELEE: _lazy('% Melee Damage'), RANGED: _lazy('% Ranged Damage')}

_MELEE_NOTE = _lazy('%(melee)s and %(ranged)s are not counted here: on most '
                    'casts the caster chooses the range.')

_REACH_COUNTED_NOTE = _lazy('Counted only on hits that land with their cast: %(stats)s.')

_UNCOUNTED_STATS = tuple(DEALT_AT.values())

_REACH_NOTES = {
    RANGED: _lazy('Ranged turn: spells with a range of 1 or less and melee weapons are left '
                  'out, only their buffs on you count.'),
    MELEE: _lazy('Melee turn: spells with a range above 1 and ranged weapons are left out, '
                 'only their buffs on you count.'),
}

_DISTANCE_NOTE = _lazy('Ranged turn from %(distance)s cells: spells and weapons that do not reach '
                       'that far, your range included, are left out, only their buffs on you '
                       'count.')


def _reach_note(reach, distance):
    if reach == RANGED and distance > MIN_DISTANCE:
        return str(_DISTANCE_NOTE) % {'distance': distance}
    return str(_REACH_NOTES[reach]) if reach in _REACH_NOTES else ''

_ITEM_EFFECTS_NOTE = _lazy('Special effects of worn items are not counted '
                           'here: %(items)s.')

_ITEM_PROTECTION_VALUES = {
    'resist_percent': _lazy('%(value)s%% resistance'),
    'parry': _lazy('%(value)s parry'),
    'received_multiplier': _lazy('%(value)s%% damage taken'),
    'heal_percent_suffered': _lazy('heals %(value)s%% of the damage taken'),
    'final_heals': _lazy('%(value)s%% final healing'),
}
_ON_ONE_TURN = _lazy('Turn %(first)s: %(amount)s')
_ON_THESE_TURNS = _lazy('Turns %(first)s to %(last)s: %(amount)s')
_EVERY_SO_MANY_TURNS = _lazy('Every %(every)s turns from turn %(first)s: %(amount)s')

_ITEM_FINAL_DAMAGE_NOTE = _lazy('Special effects of worn items, such as final '
                                'damage, are not counted here: %(items)s.')

# worn_spell_modifiers applies these to the spells
_RULES_THE_TURN_APPLIES = ('class_item_spell_modifiers',)

# The table's hp is effective HP from shields, heals and reductions, not max HP
_EQUIVALENTS_WITHOUT_DAMAGE = ('hp', 'mp', 'lock', 'dodge', 'apres', 'mpres',
                               'apred', 'mpred')

_BUFF_NOTES = {
    'off': _lazy('One turn on a single target: average damage and critical '
                 'hit rate included. Buffs cast in the turn count; none is '
                 'assumed standing before it.'),
    'on': _lazy('One turn on a single target: average damage and critical '
                'hit rate included. Buffs cast in the turn count, on top of '
                'the ones ticked on this page.'),
}

_WITHOUT_BUFFS_NOTE = _lazy('Without the buffs it casts first, this turn '
                            'would deal %(damage)s.')

_TARGET_STAGES = {'F': _lazy('Fixed resistances, critical ones on critical hits'),
                  'P': _lazy('Resistances in percent'),
                  'R': _lazy('Damage dealt and final damage, after resistances'),
                  'Z': _lazy('Rounded down after resistances')}

_TOLERANCE_NOTE = _lazy('Each hit on the target may be off by %(points)s until '
                        'in-game readings confirm how the game rounds it.')

_NOT_COUNTED_NOTE = _lazy('Not counted yet: %(values)s.')

_MISSING_NOTE = _lazy('Missing from the game files for this grade: %(values)s.')

_SUMMONS_NOTE = _lazy('Summons are not counted: they act on their own turn.')

_HAND_NOTE = _lazy('Not counted, the cards in hand are random: %(spells)s.')

_MODERN_GAMES = ('dofus3', 'dofus2')

_AP_LEFT_OUT_NOTES = {
    'Eniripsa': _lazy('Not counted, the AP a spell gives back when it also hits the Coney or the Alchemical Vial.'),
    'Xelor': _lazy('Not counted, the AP a spell gives when it makes a Telefrag.')}

_TOUCH_AP_LEFT_OUT_NOTES = {
    'Eniripsa': _lazy('Not counted, the AP a spell gives back when it also hits the Coney.'),
    'Xelor': _AP_LEFT_OUT_NOTES['Xelor']}

_RETRO_ROLLS_NOTE = _lazy('On Dofus Retro, a roll is a sum of dice; against the target, '
                          'every value between its two ends counts as equally likely.')

_TARGET_REFUSED_NOTE = _lazy('This target could not be read; the turn is shown '
                             'without one.')

_FLAT_COLUMNS = ('earth_flat_resistance', 'fire_flat_resistance',
                 'water_flat_resistance', 'air_flat_resistance',
                 'neutral_flat_resistance')

_TARGET_FIELD_LABELS = {
    'level': _lazy('Level'), 'life_points': _lazy('HP'),
    'earth_resistance': _lazy('% Earth Resist'), 'fire_resistance': _lazy('% Fire Resist'),
    'water_resistance': _lazy('% Water Resist'), 'air_resistance': _lazy('% Air Resist'),
    'neutral_resistance': _lazy('% Neutral Resist'),
    'earth_flat_resistance': _lazy('Earth Resist'), 'fire_flat_resistance': _lazy('Fire Resist'),
    'water_flat_resistance': _lazy('Water Resist'), 'air_flat_resistance': _lazy('Air Resist'),
    'neutral_flat_resistance': _lazy('Neutral Resist'),
    'critical_damage_reduction': _lazy('Critical Resist'),
    'push_damage_reduction': _lazy('Pushback Resist'),
    'respermee': _lazy('% Melee Resist'), 'resperran': _lazy('% Ranged Resist'),
    'resperwea': _lazy('% Weapon Resist'),
    'pvpearthresper': _lazy('% Earth Resist in PVP'),
    'pvpfireresper': _lazy('% Fire Resist in PVP'),
    'pvpwaterresper': _lazy('% Water Resist in PVP'),
    'pvpairresper': _lazy('% Air Resist in PVP'),
    'pvpneutresper': _lazy('% Neutral Resist in PVP'),
    'pvpearthres': _lazy('Earth Resist in PVP'), 'pvpfireres': _lazy('Fire Resist in PVP'),
    'pvpwaterres': _lazy('Water Resist in PVP'), 'pvpairres': _lazy('Air Resist in PVP'),
    'pvpneutres': _lazy('Neutral Resist in PVP'),
}

_RECEIVED_AT = ('respermee', 'resperran')
_WEAPON_RECEIVED = 'resperwea'
_RECEIVED_KEYS = _RECEIVED_AT + (_WEAPON_RECEIVED,)
_PVP_PERCENT_KEYS = ('pvpearthresper', 'pvpfireresper', 'pvpwaterresper', 'pvpairresper',
                     'pvpneutresper')
_PVP_FLAT_KEYS = ('pvpearthres', 'pvpfireres', 'pvpwaterres', 'pvpairres', 'pvpneutres')

_RANK_NOTES = {
    'highest': _lazy('Spells at the highest level the character reaches.'),
    'picked': _lazy('Spells at the levels picked above.'),
}

# Not modelled: on some spells a critical failure also ends the turn
UNFINISHED_NOTE = _lazy('The search stopped at its time limit: a better turn may exist.')
_CRIT_FAILURE_NOTE = _lazy('Critical failure is not counted; it only exists in Dofus Retro.')

# Castable.limit is the lowest of per turn, per target and cooldown
_LIMIT_NOTE = _lazy('at the most one turn on one target allows')

_ITEM_NOTE = _lazy('%(item)s: %(changes)s')

_CAST_NOTES = {
    'buff': _lazy('no damage of its own, it raises the casts that follow'),
    'delayed': _lazy('no damage now, its own lands later and is counted apart'),
    'group': _lazy('counted on %(group)s'),
    'counter': _lazy('cast at %(counter)s, as the casts before it left it'),
    'ap back': _lazy('gives the caster %(ap)s AP back, the target standing in the Bellaura'),
    'ap given': _lazy('gives the caster %(ap)s AP'),
    'ap lost': _lazy('takes %(ap)s AP from the caster on the next turn'),
    'assumed state': _lazy('counted with %(spell)s already cast'),
    'first turn': _lazy('can only be cast from turn %(turn)s of the fight on'),
    'prey': _lazy('counted on %(group)s, if the target is the Prey'),
    'gauge': _lazy('%(state)s: +%(percent)s%% final damage'),
    'hand': _lazy('Cards in the Hand: +%(damage)s base damage'),
    'combination': _lazy('%(combination)s: +%(power)s Power'),
    'hurting combination': _lazy('%(combination)s: +%(power)s Power and +%(percent)s%% damage taken by the target'),
    'steal': _lazy('steals %(value)s %(stat)s from the target'),
    'combinations': _lazy('Elemental Combinations: +%(damage)s base damage'),
    'set off': _lazy('counts the damage of %(spell)s it triggers (×%(times)s)'),
    'in the bellaura': _lazy('counted with the target standing in the Bellaura'),
    'through a portal': _lazy('counted as cast through a portal'),
    'next through a portal': _lazy('counted with the casts that follow going through a portal'),
    'telefrag consumed': _lazy('can only be cast once a Telefrag has been consumed'),
    'both runs': _lazy("its poison and its steal are both counted, but the "
                       "steal only lands on a target standing in the Bellaura"),
}

# {spell id: (key of _CAST_NOTES, whether only its boost needs it)}
_COUNTED_UNDER = {
    13300: ('telefrag consumed', False),   # Xelor, Knell
    33211: ('in the bellaura', False),   # Bellaphone, Azure Lance
    33215: ('in the bellaura', True),   # Bellaphone, Sacred Fire
    33218: ('in the bellaura', True),   # Bellaphone, Inferno
    14574: ('next through a portal', True),   # Eliotrope, Portal
    14604: ('next through a portal', True),   # Eliotrope, Wandering
    14617: ('through a portal', True),   # Eliotrope, Cabal
    14591: ('through a portal', True),   # Eliotrope, Focus
}

_CONDITIONAL_LABELS = {
    'pushback': _lazy('only when the target suffers pushback damage'),
    'pushback into an obstacle':
        _lazy('if the whole push lands against an obstacle'),
    'pushback into an obstacle at a state':
        _lazy('if the whole push lands against an obstacle, and only at the '
              'state the spell needs'),
    'out_of_sight':
        _lazy("on the following turn, and only if the target is out of the "
              "caster's line of sight"),
    'critical_hit': _lazy("only if the target lands a critical hit"),
    'no_critical_hit':
        _lazy("at the end of the target's turn, and only if it landed no "
              "critical hit"),
    'healed': _lazy("only if the target is healed"),
    'later_turn': _lazy('on a later turn'),
    'dispelled': _lazy("only if the target is unbewitched"),
    'attacked_in_close_combat_or_dispelled':
        _lazy("only if the target is attacked in close combat or unbewitched"),
    'target_uses_mp': _lazy("only when the target uses MP, for each MP used"),
    'earth_attack_suffered':
        _lazy("only on the attacker, when the target suffers an Earth attack"),
    'fire_attack_suffered':
        _lazy("only on the attacker, when the target suffers a Fire attack"),
    'water_attack_suffered':
        _lazy("only on the attacker, when the target suffers a Water attack"),
    'air_attack_suffered': _lazy("only on the attacker, when the target suffers an Air attack"),
    'displaced':
        _lazy("only if the target attracts, repels, switches places or "
              "deals pushback damage"),
    'attracted_or_pushed': _lazy("only if the target is attracted or pushed"),
    'ap_removal': _lazy("only if the target is hit by an attempted AP reduction"),
    'melee_and_ranged':
        _lazy("only after attacking both in close combat and at range in the "
              "same turn"),
    'mp_removal': _lazy("only if the target is hit by an attempted MP reduction"),
    'range_removal': _lazy("only if the target suffers a Range reduction"),
    'telefragged':
        _lazy("at the end of the caster's next turn, and only if the "
              "target has Telefrag"),
    'telefrag_ends': _lazy("only when the target leaves the Telefrag state"),
    'on_ally': _lazy("only on an ally, never on an enemy"),
    'doll_dies': _lazy("only when one of the caster's Dolls dies"),
    'around_the_target_at_turn_end':
        _lazy("at the end of the target's turn, and only on the enemies "
              "around it, never on the target itself"),
    'around_a_wisp':
        _lazy("only when cast on one of the caster's Will-o'-the-Wisps, and "
              "only on the enemies around it"),
    'allies_around_a_wisp':
        _lazy("only when cast on one of the caster's Will-o'-the-Wisps, and only on the allies around it"),
    'target_uses_ap':
        _lazy("only when the target uses AP"),
    'enemy_enters_the_bellaura':
        _lazy("only when an enemy enters the Bellaura, once per enemy "
              "and per turn"),
    'enemy_leaves_the_bellaura':
        _lazy("only when an enemy leaves the Bellaura, once per enemy "
              "and per turn"),
    'flask_destroyed':
        _lazy("only when the flask is destroyed, and only on the enemies "
              "around it"),
    'on_the_caster':
        _lazy("only when cast on the caster, and only on the enemies around "
              "the caster and the Lance"),
    'initial_enemy':
        _lazy("only on the enemy it hit first, when the spell is then cast on "
              "another target"),
    'initial_ally':
        _lazy("only on the initial allied fighter and another allied fighter, "
              "when the spell is then cast on this other fighter"),
    'cast_two_turns_later':
        _lazy("on its cast 2 turns later, and only if the spell is not cast "
              "again on the following turn"),
    'later_cast_1_turn': _lazy("on its cast the following turn"),
    'later_cast_within_3_turns': _lazy("on its casts over the next 3 turns"),
    'later_cast_2_turns': _lazy("on its cast 2 turns later"),
    'later_cast_3_turns': _lazy("on its cast 3 turns later"),
    'later_cast_4_turns': _lazy("on its cast 4 turns later"),
    'later_cast_6_turns': _lazy("on its cast 6 turns later"),
    'cast_after_two_casts':
        _lazy("on its cast once 2 earlier casts stack their boost"),
    'on_a_telefrag_target':
        _lazy("only on a target that has Telefrag, then on the spell's next "
              "casts for 3 turns"),
    'trap': _lazy("only when an enemy sets off the trap"),
    'trap_then_later_turn': _lazy("only when an enemy sets off the trap, then on a later turn"),
    'trigger': _lazy('only when something in the fight sets it off'),
    'trap_damage': _lazy("only if the target suffers trap damage"),
    'telefrag_generated':
        _lazy("only each time a Telefrag is generated while the spell's effect lasts"),
    'own_summon_turn_begin':
        _lazy("only through one of the caster's own summons the spell names, then at the "
              "start of the target's turn"),
    'bomb': _lazy("only when the bomb explodes"),
    'glyph': _lazy("only when an enemy goes through the glyph"),
    'aura': _lazy("when the glyph-aura triggers, on a later turn"),
    'in_the_aura': _lazy("only while the caster stands in the glyph-aura"),
    'portal_turn_begin':
        _lazy("at the start of the target's turn, and only if the spell is "
              "cast through a portal"),
    'portal_turn_end':
        _lazy("at the end of the target's turn, and only if the spell is "
              "cast through a portal"),
    'aligned_at_turn_end':
        _lazy("at the end of the caster's turn, and only if the target is in "
              "line with the caster"),
    'state': _lazy("only at the state the spell needs"),
    'target_in_a_state':
        _lazy("only on a target in the state the spell names, in place of its "
              "plain hit"),
    'caster_in_a_state':
        _lazy("only while the caster is in the state the spell names, in place of its plain hit"),
    'others_in_the_state':
        _lazy("only when cast on an enemy in the state the spell names, and only on the other enemies in that state"),
    'poison_damage':
        _lazy("only each time the target suffers poison damage while the spell's effect lasts"),
}


# Labels meaning one row of the group lands; a "Stack N - " prefix may precede
_ONE_LANDS = {
    _BEST_ELEMENT: 'best',
    _WORST_ELEMENT: 'worst',
    _RANDOM_ELEMENT: 'one',
    _DRAWN: 'one',
    _ATTACK_ELEMENT: 'one',
}


def _one_lands_kind(label):
    from chardata.spell_combo import PLACED_LABEL
    match = _COUNTER_LABEL.match(label or '')
    if match:
        label = match.group(4) or ''
    match = _STACK_LABEL.match(label or '')
    if match and match.group(2):
        label = match.group(2)
    match = PLACED_LABEL.match(label or '')
    if match:
        label = match.group(2) or ''
    match = _STATE_LABEL.match(label or '')
    if match and match.group(2):
        label = match.group(2)
    return _ONE_LANDS.get(label)


def _held_hand_runs(aggregates):
    """The element faces of the hits a held hand lands: each its label's group and the unnamed ones after it."""
    runs = []
    for label, indices in aggregates:
        match = _STATE_LABEL.match(label or '')
        if match and match.group(2) in _ONE_LANDS:
            runs.append([(label, indices)])
        elif label:
            runs.append([])
        elif runs and runs[-1]:
            runs[-1].append((label, indices))
    return [run for run in runs if run]


def _merge_faces_of_one_hit(aggregates, rows):
    """Merge the per-element faces of one hit into a single group."""
    from chardata.spell_combo import element_runs
    runs = element_runs(aggregates, rows) + _held_hand_runs(aggregates)
    head_of, merged_head = {}, {}
    for run in runs:
        kind = next((_one_lands_kind(label) for label, _indices in run
                     if _one_lands_kind(label)), None)
        if not kind:
            continue
        head = tuple(run[0][1])
        for _label, indices in run:
            head_of[tuple(indices)] = head
        merged_head[head] = (
            next((label for label, _indices in run if label), ''),
            [index for _label, indices in run for index in indices],
            kind,
            [list(indices) for _label, indices in run]
            if any(len(indices) > 1 for _label, indices in run) else None)
    merged, done = [], set()
    for label, indices in aggregates:
        head = head_of.get(tuple(indices))
        if head is None:
            merged.append((label, list(indices), 'each' if label == _DRAWN_HAND else None, None))
            continue
        if head in done:
            continue
        done.add(head)
        merged.append(merged_head[head])
    return merged


def convert_aggregates(aggregates, game_version=None, rows=None):
    """Aggregates as the page reads them; no merge without rows."""
    if aggregates is None:
        return None
    if rows:
        merged = _merge_faces_of_one_hit(aggregates, rows)
    else:
        merged = [(label, list(indices), None, None) for label, indices in aggregates]
    new_aggr = []
    for label, indices, kind, faces in merged:
        entry = [_localized_aggregate_label(label, game_version)
                 if isinstance(label, str) and label != '' else label,
                 indices]
        if kind:
            entry.append(kind)
        if faces:
            entry.append(faces)
        new_aggr.append(entry)
    if new_aggr == []:
        return None
    return new_aggr
