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
import pickle
from django.http import HttpResponseRedirect
from django.http import JsonResponse
from django.utils.html import strip_tags
from django.utils.translation import get_language, gettext
from django.views.decorators.http import require_POST
import json

from django.db import transaction

from chardata.aim_choice import NO_DAMAGE_NOTE, aim_offered, aim_state, store_posted_aim
from chardata.aspect_parser import parse_aspects
from chardata.base_stats_view import (apply_edit_base_stats_group, base_stats_section,
                                      section_state, section_whole, store_base_stats,
                                      typed_at_creation)
from chardata.exclusions_view import apply_edit_forbid_group, forbid_section, forbid_section_state
from chardata.inclusions_view import (apply_edit_lock_group, lock_section, lock_section_state,
    unlocked_notes)
from chardata.lock_forbid import (remove_invalid_inclusions, get_default_exclusions,
    set_exclusions_list_and_check_inclusions)
from chardata.context_processors import listed_game_versions
from chardata.anon_projects import (forget_anon_char, get_anon_char_id,
                                    get_anon_char_ids, remember_anon_char)
from chardata.build_name import cleaned_at_creation, named_by_the_site
from chardata.guest_replace import guest_replace_asked
from chardata.just_deleted import claim_deleted
from chardata import visitor_throttle
from chardata.models import Char, CharBaseStats
from chardata.search_effort import effort_context
from chardata import user_preferences
from chardata.new_build_defaults import with_account_defaults
from chardata.char_blobs import read_char_blob
from chardata.fashion_action import settings_changed_since_the_set
from chardata.min_stats import maximums_below_their_minimum, minimums_above_their_cap
from chardata.options import initial_build_options, set_options
from chardata.options_view import posted_turn_choice, turn_reach_choice
from chardata.presets import (DEFAULT_PRIORITY, FOCUS_LIMIT, GUARD_DEFAULT_PERCENT,
                              GUARD_PERCENTS, apply_edit_choices, apply_setup_choices,
                              default_build_weights, mode_boxes, move_priority_push, option_column_modes,
                              posted_choices, posted_guard, posted_weights_only,
                              preset_minimums, priorities, setup_boxes, setup_columns, setup_recipes,
                              shown_play_mode, stored_choices, stored_guard, weights_only,
                              weights_only_offered, weights_follow_a_preset, within_focus_limit)
from chardata.setup_edits import apply_edit_weight_groups, apply_touched_fields
from chardata.setup_options import (apply_edit_dofus_group, apply_edit_option_groups,
                                    apply_option_groups, creation_scroll, edit_options_context,
                                    edit_options_state, more_options_context)
from chardata.setup_preview import (detail_edits, edit_panel_context, edit_state, merged_details,
                                    panel_context, weight_snapshot)
from chardata.smart_build import (get_char_aspects, ALL_ASPECTS,
                                  inert_aspects,
                                  ASPECT_TO_NAME)
from chardata.supporters import is_supporter
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES, localized_stat_name
from chardata.build_saves import locks_the_build
from chardata.util import (base_stat_rows, build_section_url, json_for_script, on_off_to_bool, posted_gender,
                           set_response, safe_int, get_char_or_raise, TESTER_USERS, HttpResponseText,
                           remove_cache_for_char, version_reverse)
from chardata.wizard_sliders import _shown_value
from chardata.version_compat import (filter_classes_for_version,
                                     class_exists_in_version,
                                     first_class_with_data)
from fashionistapulp.temporix import version_has_temporix

logger = logging.getLogger(__name__)
from fashionistapulp.dofus_constants import (STATS_NAMES, CHARACTER_CLASSES,
                                             max_scroll_for_version)
from chardata.temporix_mode import temporix_window
from chardata.turn_reach import DISTANCE_OPTION, MIN_DISTANCE, MIXED, OPTION as REACH_OPTION
from chardata.themes import get_questionmark_URL


MAXIMUM_NUMBER_OF_PROJECTS = 100
SUPPORTER_NUMBER_OF_PROJECTS = 500

GUEST_CREATE_WINDOW = 60 * 60
GUEST_CREATES_PER_SESSION = 30
GUEST_CREATES_PER_ADDRESS = 90


def _guest_create_limits():
    return ('guest-create', GUEST_CREATE_WINDOW, GUEST_CREATES_PER_SESSION,
            GUEST_CREATES_PER_ADDRESS)


def guest_create_refused(request):
    """The redirect for a guest past the creation ceilings, else None."""
    if (request.user.is_anonymous
            and visitor_throttle.reached(request, *_guest_create_limits())):
        return HttpResponseRedirect(version_reverse(request, 'load_projects_error',
                                                    'create_limit'))
    return None


def note_guest_create(request):
    if request.user.is_anonymous:
        visitor_throttle.note(request, *_guest_create_limits())


def project_cap_reached(user, game_version):
    """Whether a signed-in account holds as many builds of this version as it may."""
    if user is None or user.is_anonymous or user.email in TESTER_USERS:
        return False
    held = (Char.objects.filter(owner=user, game_version=game_version)
            .exclude(deleted=True).count())
    if held < MAXIMUM_NUMBER_OF_PROJECTS:
        return False
    return held >= SUPPORTER_NUMBER_OF_PROJECTS or not is_supporter(user)


def project_cap_refused(request, game_version):
    """The redirect for an account at its cap of builds on this version, else None."""
    from chardata.version_copy import version_path
    if project_cap_reached(request.user, game_version):
        return HttpResponseRedirect(version_path(game_version, 'load_projects_error', 'too_many'))
    return None


def setup(request, char_id=0):
    too_many_projects_problem = False
    is_new_char = (char_id == 0)
    if is_new_char:
        char = Char()
        char.name = ''
        char.level = 200
        char.char_name = ''
        char.char_class = ''
        char.char_build = ''
    else:
        char = get_char_or_raise(request, char_id)
    if is_anon_cant_create(request) and is_new_char:
        can_create = False
        login_problem = True
    else:
        can_create = True
        login_problem = False
    if is_new_char and can_create and has_too_many_projects(request):
        can_create = False
        too_many_projects_problem = True

    game_version = getattr(request, 'game_version', 'dofus3')
    class_to_name = _get_class_to_name()
    kept_keys = set(filter_classes_for_version(class_to_name.values(), game_version))
    classes = [name for name, key in class_to_name.items() if key in kept_keys]
    from chardata.home_view import quick_start_classes
    from chardata.shared_builds_view import class_galleries

    # Item from an encyclopedia page to build around, checked against the catalogue
    lock_item = _wanted_item(request, game_version)
    if is_new_char:
        preview_panel = panel_context(game_version) if can_create else {}
    else:
        preview_panel = edit_panel_context(char)
    if is_new_char:
        more = (with_account_defaults(request.user, game_version,
                                      more_options_context(request, char, game_version))
                if can_create else None)
    else:
        more = edit_options_context(request, char)
    locks = None if is_new_char else lock_section(request, char)
    state = _get_state_from_char(char, request)
    base = base_stats_section(char, game_version, not is_new_char, state.get('base')) if more else None
    forbids = None if is_new_char else forbid_section(char, state['forbids'])

    return set_response(request,
                        'chardata/projdetails.html',
                        {'classes': sorted(classes),
                         'class_tiles': quick_start_classes(game_version) if is_new_char else [],
                         'class_galleries': class_galleries(game_version) if is_new_char else [],
                         'lock_item': lock_item,
                         'free_versions': _free_versions_for_anon(request),
                         'class_to_name': class_to_name,
                         'can_create': can_create,
                         'login_problem': login_problem,
                         'too_many_projects_problem': too_many_projects_problem,
                         'state': json_for_script(state),
                         'char_id': char_id,
                         'aspect_to_name': _get_json_aspect_to_name(),
                         'aspect_layout': json.dumps(setup_columns(game_version)),
                         'inert_aspects': json.dumps(inert_aspects(game_version)),
                         'priorities': priorities(),
                         'mode_layout': json.dumps([[key, str(label)] for key, label
                                                    in option_column_modes(game_version)]),
                         'mode_boxes': json.dumps(mode_boxes(game_version)),
                         'guard_percents': GUARD_PERCENTS,
                         'guard_default': GUARD_DEFAULT_PERCENT,
                         'weights_only_offered': weights_only_offered(game_version),
                         'aim_offered': aim_offered(game_version),
                         'aim_no_damage_note': NO_DAMAGE_NOTE,
                         'recipes': setup_recipes(game_version) if is_new_char else [],
                         'is_new_char_json': json.dumps(is_new_char),
                         'questionmark': json.dumps(get_questionmark_URL(request)),
                         'temporix_available': (
                             is_new_char and version_has_temporix(game_version)),
                         **temporix_window(),
                         **preview_panel,
                         'more': more,
                         'publish_default': user_preferences.get(request.user,
                                                                 user_preferences.PUBLISH_NEW_BUILDS),
                         'effort': effort_context() if more else None,
                         'base': base,
                         'locks': locks,
                         'forbids': forbids,
                         'turn_choice': turn_reach_choice(char, game_version) if can_create else None,
                         'is_new_char': is_new_char},
                        char)


def _free_versions_for_anon(request):
    """The versions a signed-out visitor can still start a project on."""
    if request.user is None or not request.user.is_anonymous:
        return []
    taken = set(get_anon_char_ids(request))
    free = []
    for slug, label in listed_game_versions():
        if slug in taken:
            continue
        free.append({'label': label,
                     'url': '/setup/' if slug == 'dofus3' else '/%s/setup/' % slug})
    return free


def is_anon_cant_create(request):
    # One project per version.
    if not request.user.is_anonymous:
        return False
    game_version = getattr(request, 'game_version', 'dofus3')
    return get_anon_char_id(request, game_version) is not None

def has_too_many_projects(request):
    return project_cap_reached(request.user, getattr(request, 'game_version', 'dofus3'))
            
_memoized_aspect_to_name = {}
def _get_json_aspect_to_name():
    language = get_language()
    if language not in _memoized_aspect_to_name:
        _memoized_aspect_to_name[language] = \
            json.dumps({k: str(v) for k, v in ASPECT_TO_NAME.items()})
    return _memoized_aspect_to_name[language]

_memoized_class_to_name = {}
def _get_class_to_name():
    language = get_language()
    if language not in _memoized_class_to_name:
        _memoized_class_to_name[language] = \
            {str(v): k for k, v in LOCALIZED_CHARACTER_CLASSES.items()}
    return _memoized_class_to_name[language]

@require_POST
@locks_the_build
def save_project(request, char_id=0):
    char_id = int(char_id)
    char = get_char_or_raise(request, char_id)
    
    edits = detail_edits(request.POST)

    def changed(group):
        return edits is None or group in edits

    posted = _get_state_from_post(request, char.game_version or 'dofus3')
    build = any(changed(key) for key in ('class', 'aspects', 'priority', 'play_mode'))
    recompute = request.POST.get('reapply') == 'reapply'
    snapshot = request.POST.get('reapply_if_weights')
    if recompute and snapshot is not None and snapshot != weight_snapshot(char):
        recompute = weights_follow_a_preset(char)
    choices = recompute or build or any(changed(key) for key in ('level', 'guard_pct', 'weights_only'))
    written = preset_minimums(char) if choices else None
    state = dict(posted, char_class=char.char_class, char_level=char.level)
    if choices:
        if not recompute and build:
            priority_before = stored_choices(char)[0]
            boxes_before = get_char_aspects(char)
        char_class, level, boxes, priority, play_mode, _ = merged_details(
            char, edits, posted['char_class'], posted['char_level'], posted['char_build_aspects_set'],
            *posted_choices(request.POST, char))
        if changed('aspects') and not within_focus_limit(boxes):
            return JsonResponse({'error': _too_many_focus_boxes()}, status=400)
        state.update(char_class=char_class, char_level=level)
    with transaction.atomic():
        _save_state_to_char(state, char, edits)
        if 'gender' in request.POST:
            char.gender = posted_gender(request.POST.get('gender'))
        unlocked = remove_invalid_inclusions(char, char.level, char.char_class)

        if choices:
            keep = request.POST.get('keep_choices') == '1' if edits is None else build
            guard = posted_guard(request.POST, char) if changed('guard_pct') else None
            only = posted_weights_only(request.POST, char) if changed('weights_only') else None
            apply_edit_choices(char, boxes, priority, play_mode, recompute, keep=keep,
                               written=written, guard_pct=guard, weights_only=only)
            if not recompute and build:
                priority_now = stored_choices(char)[0]
                moved = priority_now != priority_before or set(get_char_aspects(char)) != set(boxes_before)
                if moved and {priority_before, priority_now} != {DEFAULT_PRIORITY}:
                    move_priority_push(char, priority_before, boxes_before)
        apply_edit_option_groups(request, char)
        if changed('turn'):
            _store_turn_choice(request, char)
        if changed('aim'):
            store_posted_aim(char, request.POST)
        apply_edit_dofus_group(request, char)
        forbid_notes = apply_edit_forbid_group(char, request.POST)
        locked = apply_edit_lock_group(char, request.POST)
        apply_edit_base_stats_group(char, request.POST)
        apply_edit_weight_groups(char, request.POST)

        char.save()
    if char_id > 0:
        remove_cache_for_char(char_id)

    state = _get_state_from_char(char, request)
    if edits is not None and (
            posted['char_level'] != char.level or posted['char_class'] != char.char_class
            or posted['char_build_aspects_set'] != {key for key, on in state['char_build_aspects'].items() if on}
            or request.POST.get('priority', state['priority']) != state['priority']
            or request.POST.get('play_mode', state['play_mode']) != state['play_mode']):
        defaults = default_build_weights(char)
        state['weights']['defaults'] = {key: _shown_value(defaults.get(key, 0))
                                        for key in state['weights']['weights']}
    if locked:
        state['locks'].update(locked)
    if unlocked:
        state['locks']['notes'] = {**unlocked_notes(char, unlocked), **state['locks']['notes']}
    state['forbids']['notes'] = forbid_notes
    return JsonResponse(state)

def _checked_item(brut, game_version):
    """Ankama id of the item to build around, checked against the catalogue, or None."""
    brut = (brut or '').strip()
    if not brut:
        return None
    try:
        ankama_id = int(brut)
    except (TypeError, ValueError, OverflowError):
        return None
    try:
        from fashionistapulp.structure import get_structure
        item = get_structure(game_version).get_item_by_ankama_id(ankama_id)
    except Exception:
        return None
    return ankama_id if item is not None else None


def _wanted_item_from_post(request, game_version):
    return _checked_item(request.POST.get('lock_item'), game_version)


def _wanted_item(request, game_version):
    return _checked_item(request.GET.get('item'), game_version)


def wants_to_publish(request):
    """Whether a new build is published once dressed: as the page's box or the account's settings say, anonymous never."""
    if request.user.is_anonymous:
        return False
    # An unticked box sends nothing; the hidden publish_choice says the box was there
    if 'publish_choice' in request.POST:
        return bool(request.POST.get('publish'))
    # No box was shown (a copy of someone else's build)
    return user_preferences.get(request.user, user_preferences.PUBLISH_NEW_BUILDS)


def _too_many_focus_boxes():
    return gettext('Check at most %(limit)d boxes in the focus column.') % {'limit': FOCUS_LIMIT}


@require_POST
def create_project(request):
    state = _get_state_from_post(request, getattr(request, 'game_version', 'dofus3'))
    if not within_focus_limit(state['char_build_aspects_set']):
        from chardata.views import not_understood
        return not_understood(request, reason=_too_many_focus_boxes())

    refused = (guest_create_refused(request)
               or project_cap_refused(request, getattr(request, 'game_version', 'dofus3'))
               or guest_replace_asked(request, getattr(request, 'game_version', 'dofus3')))
    if refused is not None:
        return refused

    char = Char()
    if not request.user.is_anonymous:
        char.owner = request.user
    char.minimum_stats = pickle.dumps({})
    char.stats_weight = pickle.dumps({})
    char.options = pickle.dumps({})
    char.link_shared = False
    char.auto_publish = wants_to_publish(request)
    char.game_version = getattr(request, 'game_version', 'dofus3')

    _save_state_to_char(state, char)
    
    priority, play_mode = posted_choices(request.POST, char)
    apply_setup_choices(char, state['char_build_aspects_set'], priority, play_mode,
                        True, state['where_to_go'] in ('wizard', 'optimize'),
                        guard_pct=posted_guard(request.POST, char),
                        weights_only=posted_weights_only(request.POST, char))
    set_exclusions_list_and_check_inclusions(char, get_default_exclusions(char))
    initial_options = initial_build_options(char.game_version, char.level)
    if version_has_temporix(char.game_version):
        initial_options['temporix'] = request.POST.get('temporix') == 'on'
    set_options(char, initial_options)
    apply_option_groups(request, char)
    _store_turn_choice(request, char)
    store_posted_aim(char, request.POST)
    apply_touched_fields(char, request.POST)

    char.save()

    typed = typed_at_creation(char, request.POST)
    if typed:
        store_base_stats(char, request.POST, whole=section_whole)
    else:
        full_scroll = max_scroll_for_version(char.game_version, char.level)
        scroll = creation_scroll(request.POST, full_scroll)
        for element_name, _ in STATS_NAMES:
            basestats = CharBaseStats()
            basestats.char = char
            basestats.stat = element_name
            basestats.scrolled_value = scroll
            basestats.total_value = scroll
            basestats.save()
    
    if request.user.is_anonymous:
        remember_anon_char(request, char)
        note_guest_create(request)

    # apply_ankama_ids rejects unknown ids and items above the level
    voulu = _wanted_item_from_post(request, char.game_version)
    if voulu is not None:
        try:
            from fashionistapulp.structure import get_structure
            from chardata.build_import import apply_ankama_ids
            structure = get_structure(char.game_version)
            sexes = getattr(structure.get_item_by_ankama_id(voulu), 'sexes', ())
            if sexes and (char.gender or 0) not in sexes:
                char.gender = sexes[0]
                char.save(update_fields=['gender'])
            rapport = apply_ankama_ids(char, structure, [voulu])
            if rapport['rejected']:
                # Usually an item above the chosen level; the project is still created
                logger.info('build-around item %s not locked on char %s: %d rejected',
                            voulu, char.id, len(rapport['rejected']))
        except Exception:
            # Better a project without the item than an error
            logger.warning('build-around item %s could not be applied',
                           voulu, exc_info=True)
    
    if (state['where_to_go'] in ('wizard', 'optimize') and not char.allow_points_distribution
            and not typed):
        return HttpResponseRedirect(build_section_url(request, char.id, 'characteristics'))
    if state['where_to_go'] == 'wizard':
        return HttpResponseRedirect(build_section_url(request, char.id))
    if state['where_to_go'] == 'optimize':
        return HttpResponseRedirect(version_reverse(request, 'tailoring', char.id))
    return HttpResponseRedirect(version_reverse(request, 'solution', char.id, True))

def _store_turn_choice(request, char):
    stored = read_char_blob(char.options, {}, 'options', char) if char.options else {}
    choice = {key: value for key, value in posted_turn_choice(request.POST, char).items()
              if key not in stored or stored[key] != value}
    if choice:
        set_options(char, choice)

def live_checks(request, char, lock_notes, base_rows=None):
    """What the build details page flags without a solve: minimums above their cap, maximums under their minimum, locks the build cannot wear, settings changed since the set."""
    weights = []
    over = minimums_above_their_cap(char)
    if over:
        weights.append('%s %s' % (
            strip_tags(gettext('Lower these <a href=%(mins_link)s>minimums</a>, which ask for more than this version can reach:') % {'mins_link': '#minimums'}),
            ', '.join('%s (%s)' % (localized_stat_name(entry['name']), entry['max'])
                      for entry in over)))
    conflicts = maximums_below_their_minimum(char)
    if conflicts:
        weights.append('%s %s' % (
            strip_tags(gettext('Raise these <a href=%(mins_link)s>maximums</a> or lower their minimums, as no set can be below its maximum and above its minimum at once:') % {'mins_link': '#minimums'}),
            ', '.join('%s (%s)' % (localized_stat_name(entry['name']),
                                   gettext('minimum %(minimum)s, maximum %(maximum)s') % {
                                       'minimum': entry['min'], 'maximum': entry['max']})
                      for entry in conflicts)))
    return {'weights': weights,
            'locks': sorted(lock_notes),
            'changed': settings_changed_since_the_set(request, char, base_rows) is True}

# TODO: This state should be a class.
def _get_state_from_char(char, request=None):
    aspect_list = get_char_aspects(char)
    aspects_checklist = _get_aspect_checklist(aspect_list)
    priority, play_mode = stored_choices(char)
    turn_choice = turn_reach_choice(char, getattr(char, 'game_version', None) or 'dofus3')
    state = {'proj_name': char.name,
             'char_name': char.char_name,
             'char_level': char.level,
             'char_class': char.char_class,
             'char_build_aspects': aspects_checklist,
             'priority': priority,
             'play_mode': play_mode,
             'shown_mode': shown_play_mode(aspect_list, play_mode,
                                           getattr(char, 'game_version', None) or 'dofus3'),
             'guard_pct': stored_guard(char),
             'weights_only': weights_only(char),
             REACH_OPTION: turn_choice['reach'] if turn_choice else MIXED,
             DISTANCE_OPTION: turn_choice['distance'] if turn_choice else MIN_DISTANCE}
    if aim_offered(char.game_version):
        state['aim'] = aim_state(char)
    if char.pk:
        state['named_by_us'] = named_by_the_site(char)
        state['more'] = edit_options_state(char)
        state['weights'] = edit_state(char)
        base_rows = base_stat_rows(char)
        state['base'] = section_state(char, base_rows)
        state['locks'] = lock_section_state(char)
        state['forbids'] = forbid_section_state(char)
        state['gender'] = 1 if char.gender == 1 else 0
        if request is not None:
            state['checks'] = live_checks(request, char, state['locks']['notes'], base_rows)
    return state

def _get_state_from_post(request, game_version):
    
    if request.POST.get('byhand', None):
        where_to_go = 'solution'
    elif request.POST.get('optimize', None):
        where_to_go = 'optimize'
    else:
        where_to_go = 'wizard'
    aspects_set = set()
    for aspect in ALL_ASPECTS & setup_boxes(game_version):
        if on_off_to_bool(request.POST.get('check_%s' % aspect, 'off')):
            aspects_set.add(aspect)
    return {'proj_name': request.POST.get('project', 'NoName'),
            'char_name': request.POST.get('charname', 'NoName'),
            # Clamped like coaching_view.create_build: it goes to an IntegerField
        'char_level': max(1, min(safe_int(request.POST.get('level', 200),
                                          200), 230)),
            'char_class': request.POST.get('class', 'NoName'),
            'char_build_aspects_set': aspects_set,
            'where_to_go': where_to_go}

def _save_state_to_char(state, char, edits=None):
    proposed = edits is not None and 'proposed' in edits and named_by_the_site(char)
    if edits is None or 'charname' in edits:
        char.char_name = state['char_name']
    char.level = state['char_level']
    requested_class = state['char_class']
    if edits is None or 'project' in edits:
        char.name = cleaned_at_creation(state['proj_name'], requested_class, char.level)
    elif proposed:
        name = '%s %s' % ((char.char_name or '').strip(), char.level)
        char.name = cleaned_at_creation(name, requested_class, char.level)
    if edits is not None and 'class' not in edits:
        return
    char_version = getattr(char, 'game_version', None) or 'dofus3'
    if (requested_class in CHARACTER_CLASSES
            and class_exists_in_version(requested_class, char_version)):
        char.char_class = requested_class
    else:
        char.char_class = (first_class_with_data(CHARACTER_CLASSES, char_version)
                           or CHARACTER_CLASSES[0])

def _get_aspect_checklist(aspect_list):
    aspect_checklist = {aspect: aspect in aspect_list for aspect in ALL_ASPECTS}
    return aspect_checklist

BUILD_LINE_LIMIT = 500


@require_POST
def understand_build_post(request):
    build_line = request.POST.get('build_line', '')[:BUILD_LINE_LIMIT]
    aspects = parse_aspects(build_line)
    
    return JsonResponse(_get_aspect_checklist(aspects))

@require_POST
def save_project_to_user(request, char_id=None):
    if request.user is None or request.user.is_anonymous:
        return HttpResponseText('ok')
    # A signed-out visitor holds one project per version; signing in claims them all.
    char_ids = [char_id] if char_id else list(get_anon_char_ids(request).values())
    for char in Char.objects.filter(pk__in=char_ids):
        # Claimed even at the cap: the visitor would lose the build otherwise.
        char.owner = request.user
        logger.debug('saving char %s to user %s', char.pk, request.user)
        char.save()
    claim_deleted(request)
    forget_anon_char(request)
    return HttpResponseText('ok')
