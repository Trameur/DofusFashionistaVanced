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

import logging

from collections import Counter
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
import json
import jsonpickle
import re
from urllib.parse import urlencode, urlparse

from chardata.build_name import display_name
from chardata.character_assets import asset_formats, asset_token
from chardata.character_look import get_character_look, preview_box_for
from chardata.defense_turn import heal_rounding
from chardata.encoded_char_id import decode_char_id, encode_char_id
from chardata.item_sources import acquisition_summary, attach_acquisition
from chardata.models import BuildVote, Char, SolutionGeneration
from chardata.model_wrappers import build_label
from chardata.solution import get_solution
from chardata.solution_history import get_generation_solution
from chardata.solution_result import SolutionResult, evolve_result_item
from chardata.solution_view import generate_link
from chardata.smart_build import VERSION_WEIGHT_TUNING
from chardata.spell_buffs import (compute_full_buff_stats,
                                 get_damage_spells_for_version)
from chardata.spell_combo import hp_share_hits_for_version
from chardata.spell_modifiers import worn_spell_modifiers
from chardata.spells_view import (_best_combo, _create_spell_web_digest,
                                  _create_weapon_web_digest,
                                  _item_effects_note, _TARGET_REFUSED_NOTE,
                                  target_version)
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.url_language import SITE_URL
from chardata.util import (set_response, get_char_possibly_encoded_or_raise, get_or_none,
                           HttpResponseText, char_belongs_to_user, get_char_id_possibly_encoded,
                           HttpResponseJson, version_reverse)
from fashionistapulp.dofus_constants import (NON_ELEMENTAL_HIT_TYPES,
                                             TYPE_NAME_TO_SLOT_NUMBER,
                                             TYPE_NAME_TO_SLOT, type_names_for)
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import (get_structure,
                                       set_current_game_version)


logger = logging.getLogger(__name__)


TYPE_ORDER = [
    'Weapon',
    'Hat',
    'Cloak',
    'Amulet',
    'Ring',
    'Belt',
    'Boots',
    'Pet',
    'Shield',
    'Dofus',
]

COMPARE_SHARE_QUERY_KEYS = ('spell_class', 'spell_name')
COMPARE_PICKER_LIMIT = 24

NON_DAMAGE_PREVIEW_ELEMENTS = set(NON_ELEMENTAL_HIT_TYPES)


class _CompareBuild:

    def __init__(self, key, char, solution, link, is_guest, shareable, name=None):
        self.id = key
        self.pk = key
        self.char = char
        self.solution = solution
        self.link = link
        self.is_guest = is_guest
        self.shareable = shareable
        self.name = name or char.name
        self.char_name = char.char_name
        self.char_class = char.char_class
        self.level = char.level
        self.link_shared = char.link_shared


MAX_COMPARED_BUILDS = 4


def _process_parameters(sets_params):
    entries = [x for x in sets_params.split('/') if x]
    if len(entries) > MAX_COMPARED_BUILDS:
        raise Http404
    return entries


def _buffs_by_char(builds, game_version):
    """Each compared build has its own class, so its own self-buffs."""
    return {build.pk: compute_full_buff_stats(build.char, game_version, build.solution.get_stats_total())
            for build in builds}


def _shows_pvp_resistances(model_results):
    """Only Retro and Touch items grant them."""
    for solution in model_results.values():
        totals = solution.get_stats_total()
        if any(value for key, value in totals.items() if key.startswith('pvp')):
            return True
    return False


def _compare_previews(builds, game_version):
    """The drawable look of each compared set, keyed to its own canvas."""
    previews = []
    for build in builds:
        look = get_character_look(build.char, build.solution, game_version)
        if look is None:
            return []
        previews.append({'key': build.pk, 'name': build.name,
                         'look': json.dumps(look)})
    return previews


def _resolve_compare_build(request, char_str):
    game_version = getattr(request, 'game_version', 'dofus3')
    if char_str.startswith('g'):
        try:
            generation_id = int(char_str[1:])
        except (TypeError, ValueError):
            raise Http404
        generation = get_object_or_404(SolutionGeneration,
                                       pk=generation_id,
                                       game_version=game_version)
        char = generation.char
        if not char_belongs_to_user(request, char):
            raise PermissionDenied
        solution = get_generation_solution(char, generation)
        if solution is None:
            raise Http404
        link = version_reverse(request, 'solution_generation', char.id, generation.id)
        return _CompareBuild(
            char_str,
            char,
            solution,
            link,
            True,
            False,
            '%s - %s' % (char.name, _('Saved solution')))

    char = get_char_possibly_encoded_or_raise(request, char_str)
    if char.game_version != game_version:
        raise Http404
    solution = get_solution(char)
    if solution is None:
        raise Http404
    is_guest = not char_belongs_to_user(request, char)
    link = generate_link(request, char) if is_guest else version_reverse(request, 'solution_2', char.pk)
    return _CompareBuild(char.pk, char, solution, link, is_guest, char.link_shared)


def compare_sets(request, sets_params):
    game_version = getattr(request, 'game_version', 'dofus3')
    char_strs = _process_parameters(sets_params)
    
    chars = []
    for char_str in char_strs:
        try:
            chars.append(_resolve_compare_build(request, char_str))
        except (Http404, PermissionDenied):
            continue
    if len(chars) < 2:
        raise Http404
    solutions = {}
    model_results = {}
    is_guest = {}
    links = {}
    all_chars_are_shared = True
    for char in chars:
        solution = char.solution
        model_results[char.pk] = solution
        sol_result = SolutionResult(solution)
        solutions[char.pk] = sol_result.get_params()
        is_guest[char.pk] = char.is_guest
        links[char.pk] = request.build_absolute_uri(char.link)
        all_chars_are_shared = all_chars_are_shared and char.shareable
    
    char_ids = [char.pk for char in chars]
    if len(char_ids) > 2:
        char_ids_cols = char_ids
    else:
        char_ids_cols = char_ids + ['diff']
    
    compare_link_shared = None
    if all_chars_are_shared:
        compare_link_shared = _generate_share_compare_link(
            request, char_ids, _compare_share_query_string(request))

    get_compare_link_url = version_reverse(request, 'get_compare_sharing_link',
                                           sets_params)

    buffs_by_char = _buffs_by_char(chars, game_version)
    character_previews = _compare_previews(chars, game_version)
    params = {'chars': chars,
              'char_ids': char_ids,
              'char_ids_cols': char_ids_cols,
              'character_previews': character_previews,
              'character_asset_version': asset_token() if character_previews else '',
              'character_asset_formats': json.dumps(asset_formats()),
              'preview_box': preview_box_for(request.user) if character_previews else None,
              'solutions': solutions,
              'items_sorted': _sort_items(solutions, game_version),
              'acquisition_by_char': _acquisition_by_char(solutions, game_version),
              'buffs_by_char_json': json.dumps(buffs_by_char),
              'shows_spell_buffs': any(buffs_by_char.values()),
              'shows_pvp_resistances': _shows_pvp_resistances(model_results),
              'char_is_guest': is_guest,
              'links': links,
              'compare_link_shared': compare_link_shared,
              'get_compare_link_url': get_compare_link_url,
              'hidden_stat_keys': set(VERSION_WEIGHT_TUNING
                                      .get(game_version, {})
                                      .get('zero_stats', ()))}
    target, target_refused = _compare_target(request, game_version)
    best_turn_later = {}
    best_turns, best_turn_diff, best_turn_note = _best_turn_rows(chars,
                                                                 game_version, target,
                                                                 later=best_turn_later)
    params['best_turn_by_char'] = best_turns
    params['best_turn_later_by_char'] = best_turn_later
    params['best_turn_diff'] = best_turn_diff
    params['best_turn_note'] = best_turn_note
    params['target_picker_version'] = target_version(game_version)
    if target is not None:
        params['best_turn_target'] = {'name': target.label, 'token': target.token()}
    elif target_refused:
        params['best_turn_note'] = ' '.join(
            part for part in (str(_TARGET_REFUSED_NOTE), best_turn_note) if part)
    params.update(_build_spell_preview_context(request, chars, model_results))
    params['heal_rounding'] = heal_rounding(game_version) or ''
    
    response = set_response(request, 
                            'chardata/compare_sets.html',
                            params)
    return response


def _compare_target(request, game_version):
    """(Target or None, refusal) of the ?target= both sets are cast on."""
    value = (request.GET.get('target') or '').strip()
    if not value:
        return None, ''
    from chardata.targets import read_target
    try:
        return read_target(game_version, value, request=request)
    except Exception:
        return None, 'unreadable'


def _target_notes(combo):
    """The sentences a target adds to the best-turn note: what is not counted, the cap, and the raw spell rows."""
    stages = combo.get('stages') or {}
    resistances = (combo.get('target') or {}).get('resistances') or []
    capped = any(line.get('counted') is not None and line.get('percent') is not None
                 and line['percent'] != line['counted'] for line in resistances)
    return (stages.get('note') or '', ' '.join(combo.get('not_counted') or ()),
            _('Percent resistances above the cap count as the cap.') if capped else '',
            _('The spell rows below show raw damage, before any resistance.'))


def _best_turn_rows(builds, game_version, target=None, later=None):
    """The best-turn row, one value per set, a dash when it cannot be computed; every set on the same target when one is given.

    A dict passed as later is filled with the damage each set lands on a later turn, which the value leaves out."""
    valeurs = {}
    combos = []
    names = []
    for build in builds:
        try:
            set_current_game_version(game_version)
            if target is not None and target.kind == 'build':
                from chardata.duels import turn_on
                combo = turn_on(build.char, build.solution, game_version,
                                note_without_buffs=False, target=target)
            else:
                combo = _best_combo(build.char, build.solution, game_version,
                                    note_without_buffs=False, target=target)
        except Exception:
            logger.exception('best turn failed for compared build %s', build.id)
            combo = None
        valeurs[build.id] = combo['total'] if combo else None
        if later is not None:
            later[build.id] = (combo.get('later_total') or 0) if combo else 0
        if combo:
            combos.append(combo)
            names.append(build.name)
    note = ''
    if combos:
        # Same notes as the spells page; no buff or level is picked here.
        # The build-dependent ones cover every set that has a total.
        first_combo = combos[0]
        melee_notes = [(name, combo['melee_note']) for name, combo in zip(names, combos)
                       if combo.get('melee_note')]
        melee_note = melee_notes[0][1] if melee_notes else ''
        if any(note != melee_note for _name, note in melee_notes):
            melee_note = ' '.join('%s: %s' % entry for entry in melee_notes)
        reach_notes = {combo.get('reach_note') or '' for combo in combos}
        reach_note = reach_notes.pop() if len(reach_notes) == 1 else ''
        effects_note = _item_effects_note(
            [build.solution for build in builds if valeurs[build.id] is not None],
            game_version)
        note = ' '.join(part for part in (reach_note,
                                          first_combo.get('buff_note'),
                                          first_combo.get('rank_note'),
                                          melee_note,
                                          effects_note,
                                          first_combo.get('crit_failure_note'),
                                          *dict.fromkeys(combo.get('hand_note') for combo in combos))
                        if part)
        if target is not None:
            note = ' '.join(part for part in (note,) + _target_notes(
                max(combos, key=lambda combo: len(' '.join(combo.get('not_counted') or ())))) if part)
    # Diff is set 2 minus set 1, like the other tables
    diff = None
    if len(builds) == 2:
        premier = valeurs.get(builds[0].id)
        second = valeurs.get(builds[1].id)
        if premier is not None and second is not None:
            diff = second - premier
    return valeurs, diff, note


def _build_spell_preview_context(request, chars, model_results):
    game_version = getattr(request, 'game_version', 'dofus3')
    spells_by_class = get_damage_spells_for_version(game_version)
    reference_char = chars[0]
    available_spell_classes = sorted(
        class_name for class_name in spells_by_class
        if class_name != 'default')
    selected_spell_class = reference_char.char_class
    requested_spell_class = (request.GET.get('spell_class') or '').strip()
    if selected_spell_class not in available_spell_classes and available_spell_classes:
        selected_spell_class = available_spell_classes[0]
    if requested_spell_class in available_spell_classes:
        selected_spell_class = requested_spell_class

    requested_spell_name = (request.GET.get('spell_name') or '').strip()
    spell_entries = []
    class_spells = spells_by_class.get(selected_spell_class, [])
    hp_shares = hp_share_hits_for_version(game_version)
    for index, spell in enumerate(class_spells + spells_by_class.get('default', [])):
        bucket = selected_spell_class if index < len(class_spells) else 'default'
        hp_share = hp_shares.get(bucket, {}).get(getattr(spell, 'spell_id', None))
        if not hp_share and not _spell_has_direct_damage(spell):
            continue
        digest = _create_spell_web_digest(spell, game_version, hp_share=hp_share)
        compare_key = 'spell_%d' % len(spell_entries)
        digest['compare_key'] = compare_key
        row = {
            'key': compare_key,
            'kind': 'spell',
            'name': digest['name'],
            'image_url': digest['image_url'],
        }
        spell_entries.append({
            'value': spell.name,
            'row': row,
            'digest': digest,
            'spell': spell,
            'hp_share': hp_share,
        })
    selected_spell_name = ''
    if requested_spell_name in {entry['value'] for entry in spell_entries}:
        selected_spell_name = requested_spell_name
    displayed_spell_entries = [
        entry for entry in spell_entries
        if not selected_spell_name or entry['value'] == selected_spell_name
    ]
    spell_rows = [entry['row'] for entry in displayed_spell_entries]
    spell_digests = [entry['digest'] for entry in displayed_spell_entries]

    weapon_digests = {}
    for char in chars:
        solution = model_results.get(char.pk)
        if solution is None:
            continue
        weapons = solution.items.get('Weapon', [])
        if not weapons:
            continue
        weapon = weapons[0]
        if weapon.item_added and hasattr(weapon, 'non_crit_hits'):
            weapon_digests[str(char.pk)] = _create_weapon_web_digest(weapon)

    rows = []
    if weapon_digests:
        rows.append({
            'key': 'weapon',
            'kind': 'weapon',
            'name': _('Weapon'),
            'image_url': '',
        })
    rows.extend(spell_rows)

    return {
        'spell_preview_rows': rows,
        'spell_preview_selected_class': selected_spell_class,
        'spell_preview_class_options': [
            {
                'value': class_name,
                'label': str(LOCALIZED_CHARACTER_CLASSES.get(class_name, class_name)),
                'selected': class_name == selected_spell_class,
            }
            for class_name in available_spell_classes
        ],
        'spell_preview_selected_spell': selected_spell_name,
        'spell_preview_spell_options': (
            [{
                'value': '',
                'label': str(_('All damage spells')),
                'selected': selected_spell_name == '',
            }] + [
                {
                    'value': entry['value'],
                    'label': entry['row']['name'],
                    'selected': entry['value'] == selected_spell_name,
                }
                for entry in spell_entries
            ] if spell_entries else []
        ),
        'spell_preview_digests_json': jsonpickle.encode(
            spell_digests, unpicklable=False),
        'spell_digests_by_char_json': jsonpickle.encode(
            _worn_spell_digests(chars, model_results, displayed_spell_entries,
                                game_version),
            unpicklable=False),
        'weapon_digests_json': jsonpickle.encode(
            weapon_digests, unpicklable=False),
        'non_elemental_hits_json': jsonpickle.encode(
            list(NON_ELEMENTAL_HIT_TYPES), unpicklable=False),
        'char_levels_json': json.dumps(
            {str(char.pk): char.level for char in chars}),
    }


def _worn_spell_digests(chars, model_results, entries, game_version):
    """{build: {compare key: digest}} for the spells its worn items change."""
    out = {}
    for char in chars:
        worn = worn_spell_modifiers(model_results.get(char.pk), game_version)
        own = {}
        for entry in entries:
            modifiers = worn.get(getattr(entry['spell'], 'spell_id', None))
            if not modifiers:
                continue
            digest = _create_spell_web_digest(entry['spell'], game_version,
                                              modifiers=modifiers,
                                              hp_share=entry['hp_share'])
            digest['compare_key'] = entry['row']['key']
            own[entry['row']['key']] = digest
        if own:
            out[str(char.pk)] = own
    return out


def _spell_has_direct_damage(spell):
    digest = spell.get_effects_digest()
    for level_dams in list(digest.non_crit_dams) + list(digest.crit_dams):
        for effect in level_dams:
            if _is_direct_damage_effect(effect):
                return True
    return False


def _is_direct_damage_effect(effect):
    return (not getattr(effect, 'heals', False)
            and 'buff' not in effect.element
            and effect.element not in NON_DAMAGE_PREVIEW_ELEMENTS)


def _acquisition_by_char(solutions, game_version):
    """What each compared build costs to assemble."""
    summaries = {}
    for char_id, solution in solutions.items():
        items = [item for item in solution['item_per_slot'].values()
                 if item is not None]
        attach_acquisition(items, game_version)
        summaries[char_id] = acquisition_summary(items)
    return summaries


def _sort_items(solutions, game_version='dofus3'):
    type_order = TYPE_ORDER + [type_name for type_name
                               in type_names_for(game_version)
                               if type_name not in TYPE_ORDER]
    item_counters = {}
    for type_name in type_order:
        slot_number = TYPE_NAME_TO_SLOT_NUMBER[type_name]
        if slot_number > 1:
            item_counter = Counter()
            slot_name = TYPE_NAME_TO_SLOT[type_name]
            for _, solution in solutions.items():
                for i in range(1, slot_number + 1):
                    slot_key = "%s%d" % (slot_name, i)
                    item = solution['item_per_slot'].get(slot_key)
                    if item is not None and item.item_added:
                        item_counter[item.or_name] += 1
            item_counters[type_name] = item_counter

    result = {}
    for char_id, solution in solutions.items():
        result[char_id] = []

        for type_name in type_order:
            slot_number = TYPE_NAME_TO_SLOT_NUMBER[type_name]
            slot_name = TYPE_NAME_TO_SLOT[type_name]
            if slot_number > 1:
                item_counter = item_counters[type_name]
                items_sorted_by_popularity = []
                for i in range(1, slot_number + 1):
                    slot_key = "%s%d" % (slot_name, i)
                    item = solution['item_per_slot'].get(slot_key)
                    items_sorted_by_popularity.append(item)
                def get_key(item):
                    if item and item.item_added:
                        return (-item_counter.get(item.or_name, 0), item.or_name)
                    else:
                        return (0, '') 
                items_sorted_by_popularity.sort(key=get_key)
                result[char_id].extend(items_sorted_by_popularity)
            else:
                item = solution['item_per_slot'].get(slot_name)
                result[char_id].append(item)
    return result

def choose_compare_sets(request):
    params = {
        'compare_picker_sections': _build_compare_picker_sections(request),
        'site_url': SITE_URL,
    }
             
    for i in range(4):
        char_id = request.POST.get('char%d' % i, None)
        if char_id:
            params['char%d' % i] = char_id
            
    return set_response(request, 
                        'chardata/choose_compare_sets.html',
                        params)


def _build_compare_picker_sections(request):
    if not request.user.is_authenticated:
        return []

    game_version = getattr(request, 'game_version', 'dofus3')
    own_builds = (Char.objects
                  .filter(owner=request.user, deleted=False, game_version=game_version)
                  .exclude(minimal_solution=b'')
                  .order_by('-modified_time')[:COMPARE_PICKER_LIMIT])

    favorite_votes = (BuildVote.objects
                      .filter(user=request.user, vote_type='favorite',
                              build__deleted=False, build__game_version=game_version)
                      .exclude(build__minimal_solution=b'')
                      .select_related('build')
                      .order_by('-created_time')[:COMPARE_PICKER_LIMIT])
    liked_votes = (BuildVote.objects
                   .filter(user=request.user, vote_type='like',
                           build__deleted=False, build__game_version=game_version)
                   .exclude(build__minimal_solution=b'')
                   .select_related('build')
                   .order_by('-created_time')[:COMPARE_PICKER_LIMIT])

    return [
        {
            'key': 'owned',
            'title': _('My builds'),
            'empty': _('No saved builds with a solution yet.'),
            'builds': _compare_picker_entries(request, own_builds),
        },
        {
            'key': 'favorites',
            'title': _('Favorites'),
            'empty': _('No favorite builds for this version yet.'),
            'builds': _compare_picker_entries(
                request, (vote.build for vote in favorite_votes)),
        },
        {
            'key': 'likes',
            'title': _('Likes'),
            'empty': _('No liked builds for this version yet.'),
            'builds': _compare_picker_entries(
                request, (vote.build for vote in liked_votes)),
        },
    ]


def _compare_picker_entries(request, chars):
    entries = []
    seen = set()
    for char in chars:
        if char.pk in seen:
            continue
        seen.add(char.pk)
        link = _compare_picker_link(request, char)
        if not link:
            continue
        entries.append({
            'id': char.pk,
            'name': display_name(char),
            'char_class': LOCALIZED_CHARACTER_CLASSES.get(char.char_class, char.char_class),
            'level': char.level,
            # The translated label, as everywhere else
            'build': build_label(char.char_build),
            'link': link,
        })
    return entries


def _compare_picker_link(request, char):
    if char_belongs_to_user(request, char):
        return version_reverse(request, 'solution_2', char.pk)
    if char.link_shared:
        return generate_link(request, char)
    return ''

@require_POST
def choose_compare_sets_post(request):
    links_json = request.POST.get('links', None)
    if links_json is None:
        return _get_text_error_response(_('Paste links of at least 2 builds to compare'))
    try:
        parsed_links = json.loads(links_json)
        if not isinstance(parsed_links, list):
            raise ValueError
        links = [
            link.strip() for link in parsed_links
            if isinstance(link, str) and link.strip()
        ]
    except (ValueError, TypeError, RecursionError):
        return _get_text_error_response(_('Paste links of at least 2 builds to compare'))
    links_digested = [_process_link(l) for l in links]

    if len(links_digested) <= 1:
        return _get_text_error_response(_('Paste links of at least 2 builds to compare'))
    if len(links_digested) > 4:
        return _get_text_error_response(_('Choose at most 4 builds to compare'))

    # Validation
    char_ids = []
    for i, mystery_char_id in enumerate(links_digested):
        if not mystery_char_id:
            return _rejected_link_error(_('%s is not a valid share link'), links[i])
        if mystery_char_id.startswith('g') and mystery_char_id[1:].isdigit():
            generation = get_or_none(SolutionGeneration, pk=int(mystery_char_id[1:]))
            if not generation or generation.game_version != getattr(request, 'game_version', 'dofus3'):
                return _rejected_link_error(_('%s does not refer to a valid build'),
                                            links[i])
            if not char_belongs_to_user(request, generation.char):
                return _rejected_link_error(_('%s refers to someone else\'s build'),
                                            links[i])
            char_ids.append(mystery_char_id)
        elif mystery_char_id.isdigit():
            char_id = int(mystery_char_id)
            char = get_or_none(Char, pk=char_id)
            if not char or char.game_version != getattr(request, 'game_version', 'dofus3'):
                return _rejected_link_error(_('%s does not refer to a valid build'),
                                            links[i])
            if not char_belongs_to_user(request, char):
                return _rejected_link_error(_('%s refers to someone else\'s build'),
                                            links[i])
            char_ids.append(mystery_char_id)
        else:
            try:
                char_id = decode_char_id(mystery_char_id)
            except:
                char_id = None
            if char_id is None:
                return _rejected_link_error(_('%s is not a valid share link'), links[i])
            char = get_or_none(Char, pk=char_id)
            if (not char or char.deleted
                    or char.game_version != getattr(request, 'game_version', 'dofus3')):
                return _rejected_link_error(_('%s does not refer to a valid build'),
                                            links[i])
            if not char.link_shared:
                return _rejected_link_error(_('%s is not shared'), links[i])
            char_ids.append('s' + mystery_char_id)

    compare_path = '/'.join(char_ids)

    return HttpResponseText(version_reverse(request, 'compare_sets', compare_path))

def _process_link(l):
    parsed = urlparse(l)
    path_pieces = [piece for piece in parsed.path.split('/') if piece]
    if len(path_pieces) >= 3 and path_pieces[-3] == 'solutiongeneration':
        return 'g%s' % path_pieces[-1]
    for path_piece in reversed(path_pieces):
        if path_piece:
            return path_piece
    return None

@require_POST
def get_sharing_link(request, sets_params):
    char_strs = _process_parameters(sets_params)
    char_ids = []
    for char_str in char_strs:
        if char_str.startswith('g'):
            return _get_text_error_response(_('Saved solutions cannot be shared directly.'))
        try:
            char_id, was_encoded = get_char_id_possibly_encoded(char_str)
        except ValueError:
            raise Http404
        if char_id is None:
            raise Http404
        char = get_object_or_404(Char, pk=char_id)
        if char.game_version != getattr(request, 'game_version', 'dofus3'):
            return _get_text_error_response(
                _('Build %s is not in this game version.') % char_str[:120])
        if char_belongs_to_user(request, char):
            # Share it, if still not shared.
            if not char.link_shared:
                char.link_shared = True
                char.save()
        else:
            # Verify it had a signature and was shared.
            if not was_encoded:
                raise PermissionDenied
            if char.deleted:
                raise Http404
            if not char.link_shared:
                return _get_text_error_response(
                    _('Build %s is not shared.') % char_str[:120])
        char_ids.append(char_id)

    return HttpResponseText(_generate_share_compare_link(
        request, char_ids, _compare_share_query_string(request)))


def _compare_share_query_string(request):
    query = []
    for key in COMPARE_SHARE_QUERY_KEYS:
        value = (request.GET.get(key) or '').strip()
        if value:
            query.append((key, value))
    return urlencode(query)


def _generate_share_compare_link(request, char_ids, query_string=''):
    params = '/'.join(['s%s' % encode_char_id(char_id) for char_id in char_ids])
    url = request.build_absolute_uri(version_reverse(request, 'compare_sets', params))
    if query_string:
        url = '%s?%s' % (url, query_string)
    return url

@require_POST
def get_item_stats(request):
    item_id = request.POST.get('itemId', None)
    if item_id == '':
        return HttpResponseJson(None)
    try:
        item_id = int(item_id)
    except (TypeError, ValueError):
        return HttpResponseJson(None)
    structure = get_structure()
    item = structure.get_item_by_id(item_id)
    if item is None:
        return HttpResponseJson(None)
    result_item = ModelResultItem(item)
    evolve_result_item(result_item)
    attach_acquisition([result_item], getattr(request, 'game_version', None))

    json_response = jsonpickle.encode(result_item, unpicklable=False)
    
    return HttpResponseJson(json_response)


def compare_set_search_proj_name(request):
    name_piece = request.POST.get('name[term]', None)
    
    if (request.user is not None and not request.user.is_anonymous):
        chars = Char.objects.filter(
            owner=request.user,
            game_version=getattr(request, 'game_version', 'dofus3'))
        chars = chars.exclude(deleted=True)
        
        char_list = []
        if name_piece:
            name_piece = name_piece.lower()
            for char in chars:
                if name_piece in char.name.lower():
                    if get_solution(char) is not None:
                        char_list.append({'label': char.name, 'idx': char.id})
    else:
        char_list = []
    return JsonResponse(char_list, safe=False)

def _get_text_error_response(cause):
    # text/plain, printed with .text(), so nothing here is escaped for html
    return HttpResponse('Error: %s' % cause,
                        content_type='text/plain; charset=utf-8')


# A URL cannot hold these unencoded, so the echo never opens a tag
_CANNOT_BE_ECHOED = re.compile(r'[<>"\'\x00-\x1f\x7f]')


def _rejected_link_error(message, raw_link):
    safe = _CANNOT_BE_ECHOED.sub('', raw_link or '')[:120]
    return _get_text_error_response(message % safe)
