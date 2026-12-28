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

from django.http import Http404, HttpResponseBadRequest, HttpResponseRedirect, JsonResponse
from django.template.defaultfilters import floatformat
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.db import transaction
from django.db.models import Count
from django.core.cache import cache
import hashlib
import json
import math
import logging
import pickle

logger = logging.getLogger(__name__)

from chardata.aim_choice import aim_report, aim_state
from chardata.build_card import _roll_overrides, forget_cards
from chardata.build_name import display_name
from chardata.gallery_visibility import sentence_for as _gallery_sentence_for
from chardata.translation_util import localized_stat_name
from chardata.min_stats import (counts_up_to_offered, get_max_stats,
                                get_min_stats_digested_by_key)
from chardata.presets import choices_line, guard_facts, guard_line
from chardata.proof import (ABOVE_ZERO, CHANGED, STATED, proof_scope, scope_if_finished,
                            stated_proof)
from chardata.character_look import (CLASS_TO_BREED, DEFAULT_COLORS,
                                     MOUNT_SLOT, PREVIEW_SIZES, SLOT_TO_NODE,
                                     UNDRAWN_SLOTS, breed_colors,
                                     get_character_look, parse_colors,
                                     parse_hidden, preview_box, preview_box_for,
                                     preview_is_on, read_colors)
from chardata.character_assets import asset_formats, asset_token, preload_links
from chardata.char_blobs import read_char_blob
from chardata.gallery_filters import data_revision
from chardata.inventory_changes import last_change
from chardata.inventory_solver import read_solution_rolls
from chardata.closest_set import closest_set_facts
from chardata.dracorune_locks import rune_slots
from chardata import piece_additions, public_counts, text_build_extras
from chardata.encoded_char_id import encode_char_id
from chardata.fashion_action import (continuation_input, fashion, get_options, search_gap,
                                     searched_seconds)
from chardata.fashionista_build import MAX_STAT_VALUE, exos_to_forge
from chardata.lock_forbid import (set_excluded,
                                  set_item_included,
                                  get_every_excluded_row, repeats_ring,
                                  get_empty_slots, get_inclusions_dict,
                                  set_empty_slot)
from chardata.wear_conditions import not_locked_text, reasons_the_build_cannot_wear
from chardata.comment_view import get_comments_for_build
from chardata.supporters import shows_badge
from chardata.data_versions import build_patch_info
from chardata.model_wrappers import WrappedChar
from chardata.models import Char, BuildVote, SolutionGeneration
from chardata.page_turn import TURN_UNFINISHED, turn_of_page
from chardata.transcendence_result import theoretical_build
from chardata.turn_reach import reach_label
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.url_language import SITE_URL
from chardata.user_settings_view import swap_account
import chardata.smart_build
from chardata.search_effort import EFFORT_LEVELS
from chardata.solution import gap_percent, get_solution, set_minimal_solution, solver_facts
from fashionistapulp import weapon_forge
from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS as SOLVER_TIME_LIMIT_SECONDS
from chardata.stats_weights import get_stats_weights
from chardata.solution_history import (get_generation_preview_items, get_generation_solution,
                                       keep_worn_set, recent_generations,
                                       restore_generation_points)
from chardata.solution_scores import (project_build_score, score_breakdown,
                                      score_difference)
from chardata.spell_buffs import compute_full_buff_stats
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from chardata.solution_result import SolutionResult
from chardata import build_sites, dofusbook_export
from chardata.build_saves import locks_the_build
from chardata.util import char_belongs_to_user, set_response, get_char_or_raise, get_alias, get_char_encoded_or_raise, \
    HttpResponseText, HttpResponseJson, get_base_stats_by_attr, \
    version_reverse, get_stats_and_scrolled, read_solution_stats, remove_cache_for_char, posted_gender
from fashionistapulp.dofus_constants import (percent_resist_cap, STAT_ORDER, STATS_NAMES,
                                             TYPE_NAME_TO_SLOT,
                                             TYPE_NAME_TO_SLOT_NUMBER,
                                             slots_for)
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.model import MAXIMUM_TRUNCATE

from static_s3.templatetags.static_s3 import static
from fashionistapulp.structure import get_structure, level_to_wear
from chardata.stat_icons import get_stat_icon_path
from fashionistapulp.modelresult import ModelResultMinimal
from chardata.themes import get_ajax_loader_URL, get_external_image_URL
from fashionistapulp.translation import get_supported_language


SHARED_SOLUTION_CACHE_TIMEOUT = 6 * 60 * 60

_SHARE_SLOT_ORDER = ['Weapon', 'Shield', 'Hat', 'Cloak', 'Amulet', 'Ring',
                     'Belt', 'Boots', 'Dofus', 'Pet', 'Emblem']


# Upgrade hints: at least this many better items, and below this ratio of the best
_UPGRADE_MIN_BETTER = 5
_UPGRADE_SCORE_RATIO = 0.8
_UPGRADE_MAX_HINTS = 4
# Weapons rank on damage/AP and Dofus/Pet on unique effects, not on stat weights
_CHECKED_SLOTS = {'Hat', 'Cloak', 'Amulet', 'Ring', 'Belt', 'Boots', 'Shield'}


_SEARCH_SPACE_MIN_EXPONENT = 6
_NEARLY_OPTIMAL_GAP = 0.05
_LARGEST_GAP_SHOWN = 1.0


def _constraints_reached(char, solution):
    """[{name, asked, reached, met}] for the project's minimums, adv_mins left out."""
    if solution is None:
        return []
    try:
        minimums = get_min_stats_digested_by_key(char)
        atteints = solution.get_stats_total()
    except Exception:
        logger.warning('could not read the minimums for char %s', char.id)
        return []
    lignes = []
    for cle, demande in sorted(minimums.items()):
        if cle == 'adv_mins':
            continue
        try:
            demande = int(demande)
        except (TypeError, ValueError):
            continue
        atteint = atteints.get(cle)
        if atteint is None:
            continue
        atteint = int(round(atteint))
        # localized_stat_name translates names ('AP'), not keys ('ap')
        stat = get_structure().get_stat_by_key(cle)
        if stat is None:
            continue
        lignes.append({'name': localized_stat_name(stat.name),
                       'asked': demande,
                       'reached': atteint,
                       'met': atteint >= demande})
    return lignes


def _maximums_reached(char, solution):
    """[{name, asked, reached, met, truncate}] for the project's maximums; a Counts up to saved on a stat others add to is left out, as the sheet total is not what it cuts."""
    if solution is None:
        return []
    try:
        maximums = get_max_stats(char)
        totals = solution.get_stats_total()
    except Exception:
        logger.warning('could not read the maximums for char %s', char.id)
        return []
    rows = []
    for name, entry in sorted(maximums.items()):
        stat = get_structure().get_stat_by_name(name)
        if stat is None or totals.get(stat.key) is None:
            continue
        truncate = entry['mode'] == MAXIMUM_TRUNCATE
        if truncate and not counts_up_to_offered(char.game_version, name):
            continue
        reached = int(round(totals[stat.key]))
        rows.append({'name': localized_stat_name(name), 'asked': entry['value'],
                     'reached': reached, 'met': truncate or reached <= entry['value'],
                     'truncate': truncate})
    return rows


def _solver_priorities(char):
    try:
        weights = get_stats_weights(char, persist=False)
        stats = {stat.key: stat for stat in get_structure().get_stats_list()}
    except Exception:
        logger.warning('could not read solver priorities for char %s', char.id)
        return []

    priorities = []
    for key, value in weights.items():
        stat = stats.get(key)
        if stat is None:
            continue
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if not numeric:
            continue
        priorities.append((abs(numeric), numeric, localized_stat_name(stat.name)))
    priorities.sort(key=lambda entry: (-entry[0], entry[2]))

    result = []
    for _absolute, numeric, name in priorities[:5]:
        result.append({'name': name,
                       'weight': (int(numeric) if numeric.is_integer()
                                  else round(numeric, 1))})
    return result


def _search_space_exponent(pool):
    """floor(log10) of the number of sets those candidates could form, or None."""
    if not pool:
        return None
    total = 1
    for type_name, slots in TYPE_NAME_TO_SLOT_NUMBER.items():
        available = pool.get(type_name, 0)
        # Same-type slots are interchangeable, and a slot can stay empty
        total *= sum(math.comb(available, taken)
                     for taken in range(0, min(available, slots) + 1))
    exponent = len(str(total)) - 1
    return exponent if exponent >= _SEARCH_SPACE_MIN_EXPONENT else None


def _max_search_url(request, char, stopped):
    """The url starting the build's search at the highest effort level, '' when its set already withstood one that long."""
    level = EFFORT_LEVELS[-1]
    if searched_seconds(stopped) >= SOLVER_TIME_LIMIT_SECONDS * level.scale:
        return ''
    return version_reverse(request, 'long_search_start', char.id)


def _gap_percent(gap):
    """A gap as the percent shown, rounded up so that "at most" holds; None past _LARGEST_GAP_SHOWN."""
    if not gap or gap <= 0 or gap > _LARGEST_GAP_SHOWN:
        return None
    percent = gap * 100
    if percent >= 10:
        return number_format(math.ceil(round(percent, 6)), 0)
    return number_format(math.ceil(round(percent * 10, 6)) / 10, 1)


def _resolve_structure_item(structure, name):
    if not name or name == 'NoItem':
        return None
    item = structure.get_item_by_name(name)
    if item is None and name in structure.or_items:
        item = structure.get_or_item_by_name(name)[0]
    return item


def pieces_above_the_character_level(char, solution):
    """The worn pieces this character's level does not allow, highest first."""
    char_level = char.level or 0
    if not char_level:
        return []
    structure = get_structure()
    above = []
    for _slot, items in solution.items.items():
        for item in items:
            if not getattr(item, 'item_added', False):
                continue
            structure_item = _resolve_structure_item(
                structure, getattr(item, 'name', None))
            if structure_item is None:
                continue
            niveau = level_to_wear(structure_item)
            if niveau and niveau > char_level:
                above.append({
                    'name': structure.get_item_name_in_language(
                        structure_item, get_supported_language()),
                    'level': niveau,
                })
    above.sort(key=lambda piece: -piece['level'])
    return above


def _weighted_rate(structure, item, weights):
    """Item stats weighted by the build's weights, like item_exchange._rate."""
    if item.name in structure.or_items:
        item = structure.get_or_item_by_name(item.name)[0]
    rating = 0
    for stat_id, value in item.stats:
        stat = structure.get_stat_by_id(stat_id)
        if stat is not None and stat.key in weights:
            rating += value * weights[stat.key]
    return rating


# Lazy: built at import, the language is per request
_PIECE_LABELS = {'hat': gettext_lazy('Hat'), 'cloak': gettext_lazy('Cloak'),
                 'shield': gettext_lazy('Shield'), 'weapon': gettext_lazy('Weapon'),
                 'mount': gettext_lazy('Mount')}


def _default_colors(char, look):
    """Game default colors for the class and gender, in the art the look is drawn with."""
    breed = CLASS_TO_BREED.get(char.char_class)
    if breed is None:
        return list(DEFAULT_COLORS)
    return breed_colors(breed, getattr(char, 'gender', 0) or 0, (look or {}).get('family'))


def _preview_pieces(char, look=None):
    hidden = parse_hidden(char.hidden_parts)
    gear = (look or {}).get('gear') or {}
    slots = [slot for slot in sorted(SLOT_TO_NODE)
             if slot not in UNDRAWN_SLOTS
             and (SLOT_TO_NODE[slot] in gear or slot in hidden)]
    # A hidden mount is not in the look, keep its box
    if (look and look.get('mount')) or MOUNT_SLOT in hidden:
        slots.append(MOUNT_SLOT)
    return [{'slot': slot, 'label': _PIECE_LABELS[slot], 'hidden': slot in hidden}
            for slot in slots]


def _undrawn_pieces(look):
    """The worn pieces the preview has no art for."""
    return [_PIECE_LABELS[slot] for slot in sorted((look or {}).get('undrawn', []))
            if slot in _PIECE_LABELS]


def _build_check(char, solution, proven_best=False):
    """Equipped count and the slots whose item is clearly outscored, none when the whole set is proven best."""
    structure = get_structure()
    try:
        weights = pickle.loads(char.stats_weight) if char.stats_weight else None
    except Exception:
        weights = None

    # Resolve equipped items to structure items and tally set membership.
    equipped_entries = []  # (slot, result_item, structure_item)
    set_counts = {}
    for slot, items in solution.items.items():
        for item in items:
            if not getattr(item, 'item_added', False):
                continue
            structure_item = _resolve_structure_item(structure, getattr(item, 'name', None))
            if structure_item is None:
                continue
            equipped_entries.append((slot, item, structure_item))
            if structure_item.set is not None:
                set_counts[structure_item.set] = set_counts.get(structure_item.set, 0) + 1

    equipped_count = len(equipped_entries)
    char_level = char.level or 0

    # Lowering the level does not rerun the solver, the pieces stay
    above_level = pieces_above_the_character_level(char, solution)

    suggestions = []
    if weights and char_level and not proven_best:
        rates_by_type = {}  # type_name -> sorted candidate scores (desc)
        for slot, result_item, structure_item in equipped_entries:
            if slot not in _CHECKED_SLOTS:
                continue
            # A piece kept for an active set bonus often scores poorly on its own.
            if structure_item.set is not None and set_counts.get(structure_item.set, 0) >= 2:
                continue

            type_name = structure.get_type_name_by_id(structure_item.type)
            # Old builds carry ids since reused for an item of another type
            if TYPE_NAME_TO_SLOT.get(type_name, '').lower() != slot.lower():
                continue

            candidate_rates = rates_by_type.get(type_name)
            if candidate_rates is None:
                try:
                    candidates = structure.get_unique_items_by_type_and_level(type_name, char_level)
                except Exception:
                    candidates = []
                candidate_rates = sorted(
                    (_weighted_rate(structure, candidate, weights)
                     for candidate in candidates if not candidate.removed),
                    reverse=True)
                rates_by_type[type_name] = candidate_rates
            if not candidate_rates:
                continue

            best_rate = candidate_rates[0]
            if best_rate <= 0:
                # The build doesn't value this slot's stats, nothing to upgrade toward.
                continue

            equipped_rate = _weighted_rate(structure, structure_item, weights)
            better_count = sum(1 for rate in candidate_rates if rate > equipped_rate)
            if better_count >= _UPGRADE_MIN_BETTER and equipped_rate < best_rate * _UPGRADE_SCORE_RATIO:
                suggestions.append({
                    'slot': slot,
                    'name': structure.get_item_name_in_language(structure_item, get_supported_language()),
                    'better_count': better_count,
                    'gap': best_rate - equipped_rate,
                })

        # Biggest score gaps first.
        suggestions.sort(key=lambda entry: entry['gap'], reverse=True)
        suggestions = suggestions[:_UPGRADE_MAX_HINTS]

    return {
        'equipped_count': equipped_count,
        'suggestions': suggestions,
        'has_hints': bool(suggestions),
        'above_level': above_level,
        # e.g. "Neckross 200, Kroks 200"
        'above_level_text': ', '.join(
            '%s %s' % (piece['name'], piece['level']) for piece in above_level),
    }


# The exo options' words, the same msgids as the stat chips
_SHARE_EXO_WORDS = (('AP', 'ap_exo'), ('MP', 'mp_exo'), ('Range', 'range_exo'))


def _share_roll_lines(structure, item, rolls, lexicon):
    """The piece's own rolls and exos, one "+1 AP" line each, as the text import reads them."""
    from chardata.text_build_import import _lit_ligne_de_stat
    lines = []
    for stat_id, value in sorted(rolls.items()):
        stat = structure.get_stat_by_id(stat_id)
        value = int(value)
        if stat is None or not value and not item.base_stats.get(stat.key):
            continue
        label = _(stat.name)
        if label.startswith('% '):
            line = '%+d%% %s' % (value, label[2:])
        else:
            line = '%+d %s' % (value, label)
        # A line the import cannot read as this stat would be read as an item name
        if _lit_ligne_de_stat(line, lexicon) != {'key': stat.key, 'value': value}:
            continue
        lines.append('  ' + line)
    return lines


def _share_lines_beside(char, slot, item, solution):
    """The weapon element, the rune and the placed exo of a piece, indented under it."""
    try:
        found = text_build_extras.weapon_lines(char) if slot == 'Weapon' else []
        found += text_build_extras.piece_lines(item, getattr(solution, 'exos_are_placed', False))
    except Exception:
        logger.exception('Failed to write the runes for share text (char %s)', char.id)
        return []
    return ['  ' + line for line in found]


def _share_exo_line(char, solution=None, saved_input=None):
    """The line "Exos: AP 1 / MP 1 / Range 0", or None when they are off as a new build's; where the solve placed each exo on a piece, the exos it placed."""
    from chardata.options import get_options as char_options, initial_exo_options
    from fashionistapulp.exo_options import EXO_OPTIONS, exo_count, exo_per_item
    placed = getattr(solution, 'placed_exos', None)
    if saved_input is None:
        options = char_options(char)
        level = char.level
    else:
        options = saved_input.get('options') or {}
        level = saved_input.get('char_level')
        if placed is None and not any(option in options for _, option in _SHARE_EXO_WORDS):
            return None
    per_item = exos_to_forge(options, solution) if exo_per_item(char.game_version) else None
    defaults = initial_exo_options(char.game_version, level) if level is not None else {}
    worn = None if placed is None else {key for _item_id, key in placed.values()}
    stat_key = {option: key for key, option in EXO_OPTIONS}
    chips = []
    shown = False
    for word, option in _SHARE_EXO_WORDS:
        value = options.get(option)
        # Gelano (#1) carries that MP, it is no exo
        if value == 'gelano':
            continue
        if worn is not None:
            count = int(stat_key[option] in worn)
        else:
            count = per_item[stat_key[option]] if per_item is not None else int(value is True)
        shown = shown or bool(count) or bool(exo_count(defaults.get(option)))
        chips.append('%s %d' % (_(word), count))
    if not shown:
        return None
    return '%s: %s' % (_('Exos'), ' / '.join(chips))


def _share_base_stats(char, snapshot):
    if snapshot is None:
        return get_stats_and_scrolled(char)

    points = getattr(snapshot, 'stats', None) or {}
    base = (getattr(snapshot, 'input', None) or {}).get('base_stats_by_attr') or {}
    spent = {name: points.get(key, 0) for name, key in STATS_NAMES}
    # Manual solutions can store spent points and scrolls as a single total.
    if points and base and (any(spent.values()) or all(base.get(name) == 0 for name in spent)):
        return spent, base
    return None


def _proven_above_zero():
    return _('Proven optimum among sets without a negative %% resistance: the solver checked '
             'that none of them scores higher on your criteria.') % {}


def _build_share_text(request, char, solution, facts=None, time_limit=None, tolerance=None,
                      include_link=True, snapshot=None, above_zero=False):
    """Plain-text summary for Discord / forums; facts is (proven, seconds), time_limit a shortened solve's limit, tolerance a quick search's percent and above_zero as in proof.stated_proof, if known."""
    classe = LOCALIZED_CHARACTER_CLASSES.get(char.char_class,
                                             char.char_class or '')
    title = char.char_name or display_name(char) or classe or 'Build'
    saved_input = None if snapshot is None else snapshot.input
    # The version must be in the text: Retro and Touch share item names with Dofus 3
    level = (saved_input or {}).get('char_level') or char.level
    lines = ['%s - %s %s %d - %s' % (title, classe, _('lvl'), level,
                                     get_game_version(char.game_version).label),
             '']
    try:
        from chardata.inventory_solver import get_effective_stat_overrides
        rolls = solution.shown_overrides(get_effective_stat_overrides(char) or {})
    except Exception:
        logger.exception('Failed to read the rolls for share text (char %s)', char.id)
        rolls = {}
    lexicon = None
    for slot in _SHARE_SLOT_ORDER:
        for item in solution.items.get(slot, []):
            name = getattr(item, 'name', None)
            if getattr(item, 'item_added', False) and name and name != 'NoItem':
                # The import reads this back in any of the five languages
                lines.append('%s: %s' % (_(slot), text_build_extras.piece_name(
                    get_structure(char.game_version), get_supported_language(), slot, item)))
                if rolls.get(getattr(item, 'id', None)):
                    if lexicon is None:
                        from chardata.inventory_view import _ocr_stat_lexicon
                        lexicons = _ocr_stat_lexicon(get_structure())
                        lexicon = (lexicons.get(get_supported_language())
                                   or lexicons.get('en') or {})
                    lines += _share_roll_lines(get_structure(), item, rolls[item.id],
                                               lexicon)
                lines += _share_lines_beside(char, slot, item, solution)
    try:
        stats = solution.get_stats_total()
        chips = []
        structure = get_structure()
        for key in ('ap', 'mp', 'range', 'vit', 'pow'):
            value = stats.get(key, 0)
            stat = structure.get_stat_by_key(key)
            if value and stat is not None:
                chips.append('%s %d' % (localized_stat_name(stat.name),
                                        int(value)))
        if chips:
            lines += ['', ' / '.join(chips)]
    except Exception:
        logger.exception('Failed to build stats chips for share text (char %s)', char.id)
    # Base stats
    try:
        base_stats = _share_base_stats(char, snapshot)
        if base_stats is not None:
            spent, scrolled = base_stats
            points = ['%s %d' % (localized_stat_name(nom), spent[nom])
                      for nom, _cle in STATS_NAMES if spent.get(nom)]
            if points:
                lines.append('%s: %s' % (_('Points'), ' / '.join(points)))
            lines.append('%s: %s' % (_('Scrolls'), ' / '.join(
                '%s %d' % (localized_stat_name(nom), scrolled.get(nom, 0))
                for nom, _cle in STATS_NAMES)))
    except Exception:
        logger.exception('Failed to build base stats for share text (char %s)',
                         char.id)
    try:
        exo_line = _share_exo_line(char, solution, saved_input)
        if exo_line:
            lines.append(exo_line)
        sex_line = text_build_extras.sex_line(char)
        temporix_line = text_build_extras.temporix_line(
            char, None if saved_input is None else saved_input.get('options') or {})
        lines += [line for line in (sex_line, temporix_line) if line]
    except Exception:
        logger.exception('Failed to build the exo line for share text (char %s)',
                         char.id)
    # Same msgids as the "Why this result?" panel. None (old pickle) says nothing
    try:
        if facts is not None:
            proven = facts[0]
        else:
            proven, tolerance, above_zero = stated_proof(char, read_char_blob(
                char.minimal_solution, None, 'minimal_solution', char))
            tolerance = gap_percent(tolerance) if tolerance else None
            time_limit = (guard_facts(char.minimal_solution) or {}).get('time_limit')
        if proven is True and above_zero:
            lines += ['', _proven_above_zero()]
        elif proven is True:
            lines += ['', _('Proven optimum. The solver checked that no '
                            'other legal combination scores higher on '
                            'your criteria.')]
        elif proven is False and tolerance and above_zero:
            lines += ['', _('Quick search: the solver stopped as soon as it knew this set is '
                            'within %(gap)s%% of the best one without a negative %% resistance '
                            'on your criteria. A better set may exist, so this is not a proof.')
                      % {'gap': tolerance}]
        elif proven is False and tolerance:
            lines += ['', _('Quick search: the solver stopped as soon as it knew this set '
                            'is within %(gap)s%% of the best on your criteria. A better set '
                            'may exist, so this is not a proof.') % {'gap': tolerance}]
        elif proven is False:
            lines += ['', _('Best set found in %(limit)s seconds. The '
                            'solver ran out of time before it could prove '
                            'that nothing beats it, so this is the best it '
                            'reached, not a proof.')
                      % {'limit': time_limit or SOLVER_TIME_LIMIT_SECONDS}]
    except Exception:
        logger.exception('Failed to add the proof line to share text '
                         '(char %s)', char.id)
    if include_link:
        lines.append('')
        lines.append(generate_link(request, char) if char.link_shared else SITE_URL)
    return '\n'.join(lines)


# Open Graph description: what Discord shows under a pasted link
_OG_PIECES_MAX_CHARS = 200


def _build_og_description(char, solution, proven, tolerance=None, above_zero=False):
    """Class, level, version, pieces and the solver's verdict; tolerance is a quick search's percent, above_zero as in proof.stated_proof."""
    names = []
    for slot in _SHARE_SLOT_ORDER:
        for item in solution.items.get(slot, []):
            name = getattr(item, 'name', None)
            if getattr(item, 'item_added', False) and name and name != 'NoItem':
                names.append(getattr(item, 'localized_name', None) or name)
    head = '%s %s %d, %s' % (
        LOCALIZED_CHARACTER_CLASSES.get(char.char_class, char.char_class or ''),
        _('lvl'), char.level, get_game_version(char.game_version).label)
    kept = []
    length = 0
    for name in names:
        extra = len(name) + (2 if kept else 0)
        if kept and length + extra > _OG_PIECES_MAX_CHARS:
            break
        kept.append(name)
        length += extra
    if len(kept) < len(names):
        kept.append(_('and %(count)d more') % {'count': len(names) - len(kept)})
    sentence = head + (': ' + ', '.join(kept) if kept else '') + '.'
    if proven is True and above_zero:
        sentence += ' ' + _proven_above_zero()
    elif proven is True:
        sentence += ' ' + _('Proven optimum') + '.'
    elif proven is False and tolerance and above_zero:
        sentence += ' ' + _('Within %(gap)s%% of the best without a negative %% resistance, '
                            'not a proof') % {'gap': tolerance} + '.'
    elif proven is False and tolerance:
        sentence += ' ' + _('Within %(gap)s%% of the best, not a proof') % {'gap': tolerance} + '.'
    elif proven is False:
        sentence += ' ' + _('Best found at the time limit, not a proof') + '.'
    return sentence

# Classes for which we ship 6 wizard avatars under chardata/designs/wizard/<class>/.
_CLASS_AVATAR_DIRS = {'Bellaphone', 'Cra', 'Ecaflip', 'Eliotrope', 'Eniripsa', 'Enutrof',
                      'Feca', 'Foggernaut', 'Forgelance', 'Huppermage', 'Iop', 'Masqueraider',
                      'Osamodas', 'Ouginak', 'Pandawa', 'Rogue', 'Sacrier', 'Sadida', 'Sram',
                      'Xelor'}
_CLASS_AVATAR_COUNT = 6


def class_avatar_path(char):
    """Static path of the stable per-char avatar; placeholder for a class with no art."""
    cls = char.char_class or ''
    if cls not in _CLASS_AVATAR_DIRS:
        return 'chardata/QuestionMark-missing.png'
    idx = 1 + (int(char.id or 0) % _CLASS_AVATAR_COUNT)
    return 'chardata/designs/wizard/%s/myWizard%s%d.png' % (cls, cls, idx)


def get_class_avatar(char):
    """Stable per-char avatar URL; placeholder for a class with no art."""
    return static(class_avatar_path(char))


_OG_CARD = 'chardata/og-card.jpg'


def get_og_image(char):
    """Class avatar, or the generic card: the 16x16 placeholder is too small."""
    if (char.char_class or '') in _CLASS_AVATAR_DIRS:
        return get_class_avatar(char)
    return static(_OG_CARD)


def _build_card_params(char, owner_alias, owner_supporter):
    """The share-as-a-card urls; the large card becomes the page's og:image."""
    from chardata import build_card, build_card_view
    author = build_card._shown_author(owner_alias)
    cards = build_card_view.card_urls(char, author, bool(author) and owner_supporter)
    return {'og_image': cards['large'],
            'og_image_is_card': True,
            'card_sizes': [{'key': key, 'path': url, 'url': SITE_URL + url,
                            'width': build_card.SIZES[key][0],
                            'height': build_card.SIZES[key][1]}
                           for key, url in cards.items()]}


def _get_stat_filter_options():
    structure = get_structure()
    used_stat_keys = structure.get_used_stat_keys()
    stats = sorted(structure.get_stats_list(), key=lambda stat: STAT_ORDER.get(stat.key, 9999))
    result = []
    for stat in stats:
        if stat.key == 'hp':
            continue
        # PVP resists only exist in some versions (retro).
        if stat.key.startswith('pvp') and stat.key not in used_stat_keys:
            continue
        icon_path = get_stat_icon_path(stat.key)
        result.append({
            'key': stat.key,
            'id': stat.id,
            'label': localized_stat_name(stat.name),
            'icon_url': static(icon_path) if icon_path else None,
        })
    return result


def _get_shared_solution_cache_key(char):
    changed = getattr(char, '_solution_changes', {}).get(char.owner_id)
    parts = (char.pk, char.modified_time, char.gender, char.game_version, char.owner_id,
             changed, data_revision(char.game_version), get_supported_language(),
             char.weapon_forge, _roll_overrides(char), hashlib.sha256(char.minimal_solution).digest())
    return 'shared-solution-' + hashlib.sha256(repr(parts).encode()).hexdigest()


def _theoretical_build(char, minimal, solution, refresh_base_stats=True):
    """The banner facts of a set that counts transcendence runes, None when it has none or cannot be read."""
    if isinstance(minimal, (bytes, bytearray, memoryview)):
        minimal = read_char_blob(minimal, None, 'minimal_solution', char)
    if minimal is None or not getattr(minimal, 'transcendences', None):
        return None
    return theoretical_build(char, minimal, solution, refresh_base_stats)


def _get_shared_solution_params(char, solution=None, minimal=None):
    cache_key = _get_shared_solution_cache_key(char)
    cached_params = cache.get(cache_key)
    if cached_params is not None:
        return cached_params

    inclusions = get_inclusions_dict(char)
    exclusions = get_every_excluded_row(char)
    if solution is None:
        solution = get_solution(char)
    solution_result = SolutionResult(solution,
                                     inclusions,
                                     exclusions,
                                     weights=get_stats_weights(char, persist=False),
                                     char_class=char.char_class,
                                     gender=char.gender or 0,
                                     char_name=char.char_name or '')
    cached_params = solution_result.get_params()
    cached_params['theoretical_build'] = _theoretical_build(
        char, minimal if minimal is not None else char.minimal_solution, solution)
    cache.set(cache_key, cached_params, SHARED_SOLUTION_CACHE_TIMEOUT)
    return cached_params


def _get_live_vote_data(request, char):
    vote_data = {
        'like_count': 0,
        'favorite_count': 0,
        'user_liked': False,
        'user_favorited': False,
    }

    if not char.link_shared:
        return vote_data

    try:
        vote_counts = BuildVote.objects.filter(build=char).values('vote_type').annotate(count=Count('id'))
        for vote_count in vote_counts:
            if vote_count['vote_type'] == 'like':
                vote_data['like_count'] = vote_count['count']
            elif vote_count['vote_type'] == 'favorite':
                vote_data['favorite_count'] = vote_count['count']

        if request.user.is_authenticated:
            user_votes = set(BuildVote.objects.filter(user=request.user,
                                                      build=char).values_list('vote_type', flat=True))
            vote_data['user_liked'] = 'like' in user_votes
            vote_data['user_favorited'] = 'favorite' in user_votes
    except Exception as e:
        logger.warning('Error fetching vote data: %s', e)

    return vote_data


def _shown_stat_overrides(char):
    from chardata.inventory_solver import get_effective_stat_overrides
    return {str(item_id): {str(stat_id): val for stat_id, val in stats.items()}
            for item_id, stats in get_effective_stat_overrides(char).items()}


def _sheet(request, char, solution, solution_params, share_text):
    """What a saved roll changes on the owner's page, built as the page itself."""
    figures = {key: json.loads(solution_params['%s_json' % key])
               for key in ('stats_gear', 'stats_total', 'stat_caps', 'stat_sources',
                           'exo_points', 'piece_exos')}
    figures['spell_buffs'] = compute_full_buff_stats(
        char, getattr(request, 'game_version', 'dofus3'), solution.get_stats_total())
    figures['overrides'] = _shown_stat_overrides(char)
    figures['share_text'] = share_text
    worn = {slot: item for slot, item in solution_params['item_per_slot'].items() if item.item_added}
    figures['item_ids'] = {slot: item.id for slot, item in worn.items()}
    figures['cards'] = {
        slot: render_to_string('chardata/solution_item.html', {'item': item, 'request': request})
        for slot, item in worn.items()}
    response = JsonResponse(figures)
    response['Cache-Control'] = 'no-store'
    return response


def _read_page_rolls(char):
    if char.link_shared and not char.deleted:
        # Never cache a card drawn with these rolls under a later inventory change.
        char._solution_changes = {char.owner_id: last_change(char.game_version, char.owner_id)}
    read_solution_rolls(char)


def _page_solution(char):
    if not char.minimal_solution or char.game_version == 'wakfu':
        return None, None
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    if not minimal:
        return None, None
    _read_page_rolls(char)
    read_solution_stats([char])
    return minimal, get_solution(char, minimal)


def solution(request, char_id, empty=False):
    char = get_char_or_raise(request, char_id)
    minimal, solution = _page_solution(char)
    if solution is None:
        if not empty:
            return fashion(request, char_id)
        else:
            input_ = {}
            input_['options'] = get_options(request, char_id)
            input_['base_stats_by_attr'] = get_base_stats_by_attr(request, char_id)
            input_['char_level'] = char.level
            set_minimal_solution(char, ModelResultMinimal.generate_empty_solution(input_))
            minimal, solution = _page_solution(char)
    return _solution(request, char_id, False, char=char, live_solution=solution, solved_minimal=minimal,
                     sheet_only='sheet' in request.POST)


def tailoring(request, char_id):
    """The loading screen a new build waits on while the browser asks for its search."""
    char = get_char_or_raise(request, char_id)
    if get_solution(char) is not None:
        return HttpResponseRedirect(version_reverse(request, 'solution_2', char.id))
    response = set_response(request, 'chardata/tailoring.html',
                            {'request': request,
                             'user': request.user,
                             'char_id': char.id,
                             'noindex': True},
                            char)
    response['Cache-Control'] = 'no-store'
    return response


def _generation_compare_id(generation):
    return 'g%d' % generation.id


def _score_delta_text(delta):
    return '+%d' % delta if delta > 0 else str(delta)


def _generation_score(char, solution, current_score, cached_only=False):
    """The score of a past set and its difference with the current one, as the page shows them; score_pending when cached_only left the weapon hits unread."""
    build_score = None
    score_delta = None
    pending = False
    try:
        build_score = project_build_score(char, solution, cached_only=cached_only)
        if build_score is not None and build_score.weapon_hits is None:
            pending = cached_only
            build_score = None
        score_delta = score_difference(build_score, current_score)
    except Exception:
        build_score = None
        score_delta = None
    score_delta_class = 'same'
    if score_delta is not None:
        if score_delta > 0:
            score_delta_class = 'positive'
        elif score_delta < 0:
            score_delta_class = 'negative'
    return {
        'score': build_score.total if build_score is not None else None,
        'score_lines': score_breakdown(char, solution, score=build_score) if build_score is not None else None,
        'has_score': build_score is not None,
        'score_pending': pending,
        'score_delta': score_delta,
        'score_delta_text': _score_delta_text(score_delta) if score_delta is not None else '',
        'score_delta_class': score_delta_class,
        'has_score_delta': score_delta is not None,
    }


def _current_score(char, current_solution=None):
    try:
        return project_build_score(char, (current_solution or get_solution)(char))
    except Exception:
        return None


def _build_generation_history(request, char, current_generation=None, current_score=None,
                              current_solution=None, solved_minimal=None):
    generations = recent_generations(char)
    if current_generation is not None and not any(
            generation.id == current_generation.id for generation in generations):
        generations.append(current_generation)
    if current_score is None:
        current_score = _current_score(char, current_solution)
    entries = []
    shown_blob = (current_generation or char).minimal_solution
    for generation in generations:
        minimal = (solved_minimal if solved_minimal is not None and generation.minimal_solution == shown_blob
                   else read_char_blob(generation.minimal_solution, None, 'minimal_solution', char))
        try:
            solution = get_generation_solution(char, generation, minimal) if minimal else None
        except Exception:
            solution = None
        compare_id = _generation_compare_id(generation)
        entries.append({
            **_generation_score(char, solution, current_score, cached_only=True),
            'id': generation.id,
            'created_time': generation.created_time,
            'score_url': version_reverse(request, 'generation_score', char.id, generation.id),
            'preview_items': (get_generation_preview_items(generation, minimal_solution=minimal)
                              if minimal is not None else []),
            'view_url': version_reverse(request, 'solution_generation', char.id, generation.id),
            'restore_url': version_reverse(request, 'restore_generation', char.id, generation.id),
            'kept': generation.kept,
            'name': generation.name,
            'keep_url': version_reverse(request, 'keep_generation', char.id, generation.id),
            'name_url': version_reverse(request, 'name_generation', char.id, generation.id),
            'compare_id': compare_id,
            'compare_with_current_url': version_reverse(
                request, 'compare_sets', '%s/%s' % (char.id, compare_id)),
            'is_current_snapshot': (
                current_generation is not None and current_generation.id == generation.id),
            'is_broken': solution is None,
        })
    return entries


def generation_score(request, char_id, generation_id):
    """The score line of one past set, its weapon hits read: up to seconds, so the page asks for one at a time."""
    char = get_char_or_raise(request, char_id)
    generation = get_object_or_404(SolutionGeneration,
                                   pk=generation_id,
                                   char=char,
                                   game_version=char.game_version)
    read_solution_rolls(char)
    score = _generation_score(char, get_generation_solution(char, generation), _current_score(char))
    response = JsonResponse({'html': render_to_string('chardata/generation_score.html',
                                                      {'generation': score})})
    response['Cache-Control'] = 'no-store'
    return response


def solution_generation(request, char_id, generation_id):
    char = get_char_or_raise(request, char_id)
    generation = get_object_or_404(SolutionGeneration,
                                   pk=generation_id,
                                   char=char,
                                   game_version=char.game_version)
    _read_page_rolls(char)
    return _solution(request, char_id, False, char=char, generation=generation)


@locks_the_build
def restore_generation(request, char_id, generation_id):
    if request.method != 'POST':
        raise Http404
    char = get_char_or_raise(request, char_id)
    generation = get_object_or_404(SolutionGeneration,
                                   pk=generation_id,
                                   char=char,
                                   game_version=char.game_version)
    if get_generation_solution(char, generation) is None:
        raise Http404
    with transaction.atomic():
        keep_worn_set(char, generation.pk)
        restore_generation_points(char, generation)
        char.minimal_solution = generation.minimal_solution
        char.solved_version = generation.data_version
        char.solved_time = generation.created_time
        char.stuff_time = generation.created_time
        char.save()
    from chardata.util import remove_cache_for_char
    remove_cache_for_char(char.id)
    return HttpResponseRedirect(version_reverse(request, 'solution_2', char.id))


def _solution(request, char_id, is_guest, encoded_char_id=None, char=None, generation=None,
              live_solution=None, solved_minimal=None, sheet_only=False):
    if char is None:
        char = get_object_or_404(Char, pk=char_id)

    built = [live_solution]

    def current_solution(char=char):
        if built[0] is None:
            built[0] = get_solution(char)
        return built[0]

    snapshot_solution = None
    is_generation_snapshot = generation is not None
    shared_solution = char.link_shared and not is_generation_snapshot
    if generation is not None:
        solved_minimal = read_char_blob(generation.minimal_solution, None, 'minimal_solution', char)
        if not solved_minimal:
            raise Http404
        snapshot_solution = get_generation_solution(char, generation, solved_minimal)
        if snapshot_solution is None:
            raise Http404

    solver_proven, solver_seconds, solver_pool = solver_facts(solved_minimal)
    stopped = solved_minimal if solver_proven is False else None
    solver_scope = (proof_scope(char, solved_minimal)
                    if solver_proven is True or getattr(solved_minimal, 'swapped', False) else None)
    reach = scope_if_finished(char, stopped) if stopped is not None else solver_scope
    holds, above_zero = reach in STATED, reach == ABOVE_ZERO
    shown = stated_proof(char, solved_minimal, reach)
    shown_proven, shown_tolerance = shown[:2]
    gallery_refusal = ''
    if not is_guest and not is_generation_snapshot:
        page = solved_minimal, live_solution, shown
        gallery_refusal = gallery_refusal_sentence(char, page)

    solver_constraints = []
    solver_maximums = []
    solver_closest = None
    if is_guest and char.link_shared and generation is None:
        solution_params = _get_shared_solution_params(char, live_solution, solved_minimal)
    else:
        inclusions = get_inclusions_dict(char)
        exclusions = get_every_excluded_row(char)
        empty_slots = get_empty_slots(char)
        solution = snapshot_solution if snapshot_solution is not None else current_solution()
        solution_result = SolutionResult(solution,
                                         inclusions,
                                         exclusions,
                                         empty_slots,
                                         weights=get_stats_weights(char, persist=False),
                                         char_class=char.char_class,
                                         gender=char.gender or 0,
                                         char_name=char.char_name or '')
        solution_params = solution_result.get_params()
        if not is_guest and not is_generation_snapshot:
            try:
                piece_additions.card_controls(char, [
                    item for section in solution_params['item_sections']
                    for column in section for item in column],
                    (getattr(solution, 'input', None) or {}).get('options'))
            except Exception:
                logger.exception('Failed to build the next generation controls (char %s)', char.id)
        solution_params['theoretical_build'] = _theoretical_build(
            char, solved_minimal, solution, refresh_base_stats=snapshot_solution is None)
        solver_constraints = _constraints_reached(char, solution)
        solver_maximums = _maximums_reached(char, solution)
        solver_closest = closest_set_facts(char, solved_minimal, solution)

    # "Why this result?" panel. None on solutions pickled before these facts
    solver_guard = getattr(solved_minimal, 'guard', None)
    if not isinstance(solver_guard, dict):
        solver_guard = {}
    solver_aim = getattr(solved_minimal, 'aim', None) or {}
    if solver_seconds is not None:
        # The safeguard's own count already holds the aimed solves
        solver_seconds += solver_guard.get('other_seconds') or solver_aim.get('other_seconds') or 0
    stopped_search = (getattr(stopped, 'search', None) or {}) if stopped is not None else {}
    stopped_gap = search_gap(stopped_search) if stopped is not None and holds else None
    solver_time_limit = (stopped_search.get('limit') or solver_guard.get('time_limit')
                         or SOLVER_TIME_LIMIT_SECONDS)
    solver_tolerance = gap_percent(shown_tolerance) if shown_tolerance else None
    continue_search_url = ''
    if stopped is not None and not is_guest and not is_generation_snapshot:
        try:
            if continuation_input(request, char, stopped) is not None:
                continue_search_url = version_reverse(request, 'continue_search', char.id)
        except Exception:
            logger.exception('Failed to check whether the search can go on (char %s)', char.id)
    max_search_url = ''
    if stopped is not None and not is_guest and not is_generation_snapshot:
        max_search_url = _max_search_url(request, char, stopped)
    solver_priorities = _solver_priorities(char)
    solver_pool_total = None if solver_pool is None else sum(solver_pool.values())
    solver_space_exponent = _search_space_exponent(solver_pool)

    def share_text_of(worn):
        return _build_share_text(
            request, char, worn,
            facts=(shown_proven, solver_seconds),
            time_limit=solver_time_limit, tolerance=solver_tolerance,
            include_link=not is_generation_snapshot,
            snapshot=solved_minimal if is_generation_snapshot else None,
            above_zero=above_zero)

    if sheet_only:
        return _sheet(request, char, solution, solution_params, share_text_of(solution))

    vote_data = _get_live_vote_data(request, char)
    owner_alias = get_alias(char.owner)
    owner_supporter = shows_badge(char.owner_id)
    class_avatar = get_class_avatar(char)
    character_look = get_character_look(
        char, snapshot_solution if snapshot_solution is not None else current_solution(),
        getattr(request, 'game_version', 'dofus3'))
    from chardata.shared_builds_view import class_gallery
    build_class_gallery = (class_gallery(char.game_version, char.char_class)
                           if char.link_shared else None)
    seo_class = str(LOCALIZED_CHARACTER_CLASSES.get(char.char_class, char.char_class or ''))
    seo_build = WrappedChar(char).build_string() if char.char_build else ''

    share_text = ''
    og_description = ''
    build_check = None
    build_score = None
    try:
        _sol_for_text = snapshot_solution if snapshot_solution is not None else current_solution()
        if _sol_for_text is not None:
            share_text = share_text_of(_sol_for_text)
            if char.link_shared:
                try:
                    og_description = _build_og_description(
                        char, _sol_for_text, shown_proven, solver_tolerance, above_zero)
                except Exception:
                    logger.exception('Failed to build the og description '
                                     '(char %s)', char.id)
            build_check = _build_check(
                char, _sol_for_text,
                proven_best=bool(solver_proven and solver_scope != CHANGED
                                 and not solver_closest
                                 and not solver_aim.get('kept')))
            build_score = project_build_score(char, _sol_for_text, stored_only=is_guest)
    except Exception:
        share_text = ''
        og_description = ''
        build_check = None
        build_score = None

    own_build = not is_guest or char_belongs_to_user(request, char)
    aimed_fight = None
    aimed_fight_known = True
    ignored_aim = None
    try:
        _sol_for_aim = snapshot_solution if snapshot_solution is not None else current_solution()
        aimed_fight, aimed_fight_known = turn_of_page(
            request, lambda: aim_report(char, solved_minimal, _sol_for_aim), own_build)
        if not is_guest and not is_generation_snapshot:
            ignored_aim = aim_state(char)
    except Exception:
        logger.exception('Failed to build the fight of the aimed search (char %s)', char.id)

    # Best turn
    best_turn = None
    best_turn_known = True
    best_turn_later = 0
    best_turn_note = ''
    best_turn_casts = []
    best_turn_ap_used = None
    best_turn_ap_given_back = 0
    best_turn_ap_available = None
    best_turn_reach = ''
    try:
        # Local import: spells_view imports this module
        from chardata.spells_view import _best_combo
        _sol_for_turn = (snapshot_solution if snapshot_solution is not None
                         else current_solution())
        if _sol_for_turn is not None:
            _combo, best_turn_known = turn_of_page(
                request,
                lambda: _best_combo(char, _sol_for_turn, getattr(request, 'game_version', 'dofus3'),
                                    note_without_buffs=False),
                own_build)
            best_turn = _combo['total'] if _combo else None
            if _combo:
                best_turn_later = _combo.get('later_total') or 0
                best_turn_casts = _combo['casts']
                best_turn_ap_used = _combo['ap_used']
                best_turn_ap_given_back = _combo['ap_given_back']
                best_turn_ap_available = _combo['ap_available']
                best_turn_reach = reach_label(_combo.get('reach'))
                # Same notes as the spell and compare pages
                best_turn_note = ' '.join(
                    part for part in (_combo.get('unfinished_note'),
                                      _combo.get('reach_note'),
                                      _combo.get('buff_note'),
                                      _combo.get('rank_note'),
                                      _combo.get('melee_note'),
                                      _combo.get('item_effects_note'),
                                      _combo.get('crit_failure_note'),
                                      _combo.get('hand_note'))
                    if part)
    except Exception:
        logger.exception('Failed to build the best turn (char %s)', char.id)
        best_turn = None
        best_turn_later = 0
        best_turn_note = ''
        best_turn_casts = []
        best_turn_ap_used = None
        best_turn_ap_given_back = 0
        best_turn_ap_available = None
        best_turn_reach = ''

    params = {'char_id': char_id,
              'best_turn': best_turn,
              'best_turn_known': best_turn_known,
              'turn_unfinished': TURN_UNFINISHED,
              'best_turn_later': best_turn_later,
              'best_turn_note': best_turn_note,
              'best_turn_casts': best_turn_casts,
              'best_turn_ap_used': best_turn_ap_used,
              'best_turn_ap_given_back': best_turn_ap_given_back,
              'best_turn_ap_available': best_turn_ap_available,
              'best_turn_reach': best_turn_reach,
              'resist_cap': percent_resist_cap(getattr(request, 'game_version', 'dofus3')),
              'lock_item': static('chardata/lock-icon.png'),
              'switch_item': static('chardata/1412645636_Left-right.png'),
              'delete_item': static('chardata/delete-icon.png'),
              'add_item': static('chardata/add-icon.png'),
              'ajax_loader': json.dumps(get_ajax_loader_URL(request)),
              'link_external_image': json.dumps(get_external_image_URL(request)),
              'is_guest': is_guest,
              'is_guest_json': json.dumps(is_guest),
              'dracorune_slots_json': json.dumps(rune_slots(char.game_version)),
              'set_bonus_box_json': json.dumps(bool(char.minimal_solution)),
              'swap_account_json': json.dumps(swap_account(request)),
              'encoded_char_id': encoded_char_id,
              'link_shared': char.link_shared,
              'publishes_later': char.auto_publish and not char.link_shared,
              # Why the gallery hides this build, if it does
              'gallery_refusal': gallery_refusal,
              'owner_alias': owner_alias,
              'owner_supporter': owner_supporter,
              'is_dueler': chardata.smart_build.char_has_aspect(char, 'duel'),
              'class_avatar': class_avatar,
              'og_image': get_og_image(char),
              'character_look': json.dumps(character_look) if character_look else '',
              'character_colors': parse_colors(char.colors, _default_colors(char, character_look)) if character_look else [],
              'character_pieces': _preview_pieces(char, character_look) if character_look else [],
              'character_undrawn': _undrawn_pieces(character_look),
              'character_asset_version': asset_token() if character_look else '',
              'character_asset_formats': json.dumps(asset_formats()),
              'character_preloads': preload_links(character_look),
              'canonical_path': shared_build_path(char) if shared_solution else '',
              # No hreflang: all five languages share one canonical url
              'hreflang_urls': {},
              # Same guard as canonical_path
              'breadcrumb_jsonld': _shared_build_breadcrumb(
                  char, seo_class, seo_build, build_class_gallery) if shared_solution else '',
              'build_jsonld': _shared_build_jsonld(
                  char, seo_class, seo_build, og_description,
                  _sol_for_text) if shared_solution else '',
              'preview_box': preview_box_for(request.user) if character_look else None,
              'preview_boxes': json.dumps({percent: preview_box(percent)
                                           for percent in PREVIEW_SIZES}),
              'seo_class': seo_class,
              'class_gallery': build_class_gallery,
              'seo_build': seo_build,
              'share_text': share_text,
              'private_share_url': SITE_URL,
              'og_description': og_description,
              'dofusbook_export': (not is_guest
                                   and not is_generation_snapshot
                                   and build_sites.enabled(build_sites.DOFUSBOOK)
                                   and dofusbook_export.supports(
                                       char.game_version)),
              'fashionista_export': not is_guest and not is_generation_snapshot,
              'build_check': build_check,
              'build_score': build_score.total if build_score is not None else None,
              'build_score_hits': build_score.weapon_hits if build_score is not None else None,
              'build_score_lines': (score_breakdown(char, _sol_for_text, score=build_score)
                                    if build_score is not None else None),
              'has_build_score': build_score is not None,
              # A snapshot passes None: deltas compare against the current build
              'generation_history': [] if is_guest else _build_generation_history(
                  request, char, generation,
                  None if is_generation_snapshot else build_score, current_solution, solved_minimal),
              'is_generation_snapshot': is_generation_snapshot,
              'generation_created_time': generation.created_time if generation else None,
              'restore_generation_url': (
                  version_reverse(request, 'restore_generation', char.id, generation.id)
                  if generation else ''),
              'current_solution_url': version_reverse(request, 'solution_2', char.id),
              'current_solution_compare_id': char.id,
              'disable_solution_item_actions': is_generation_snapshot,
              'solver_proven': solver_proven,
              'solver_scope': solver_scope,
              'solver_above_zero': above_zero,
              'solver_swapped': bool(getattr(solved_minimal, 'swapped', False)),
              'solver_unsaid': solver_proven is False and shown_proven is None,
              'solver_aimed': bool(solver_aim.get('kept')),
              'aimed_fight': aimed_fight,
              'aimed_fight_known': aimed_fight_known,
              'ignored_aim': ignored_aim,
              'solver_closest': solver_closest,
              'solver_counted': (getattr(solved_minimal, 'beyond_weights', None) or {}).get('counted', ''),
              'solver_constraints': solver_constraints,
              'solver_maximums': solver_maximums,
              'solver_priorities': solver_priorities,
              'setup_choices': choices_line(char),
              'setup_guard': guard_line(solver_guard),
              'solver_pool_total': solver_pool_total,
              'solver_space_exponent': solver_space_exponent,
              'solver_seconds': (None if solver_seconds is None
                                 else round(solver_seconds, 1)),
              'solver_time_limit': solver_time_limit,
              'solver_tolerance': solver_tolerance,
              'search_gap': _gap_percent(stopped_gap),
              'search_gap_is_small': (stopped_gap or 0) <= _NEARLY_OPTIMAL_GAP,
              'continue_search_url': continue_search_url,
              'continue_search_seconds': SOLVER_TIME_LIMIT_SECONDS,
              'max_search_url': max_search_url,
              'max_search_level': EFFORT_LEVELS[-1].key,
              'search_longer': solver_proven is False and bool(continue_search_url
                                                               or max_search_url),
              'stat_filter_options_json': json.dumps(_get_stat_filter_options())}
              
    if shared_solution:
        params['initial_link'] = generate_link(request, char)
        params.update(_build_card_params(char, owner_alias, owner_supporter))
    if char.link_shared:
        params['comments'] = get_comments_for_build(char, request.user)
        params['comments_json'] = json.dumps(params['comments'])
    else:
        params['comments'] = []
        params['comments_json'] = '[]'
        params['card_needs_sharing'] = not is_guest and not is_generation_snapshot

    # "With buffs" stat preview: the character's class self-buffs fully active.
    game_version = getattr(request, 'game_version', 'dofus3')
    worn = snapshot_solution if snapshot_solution is not None else current_solution()
    spell_buff_stats = compute_full_buff_stats(char, game_version, worn.get_stats_total())
    params['spell_buff_stats_json'] = json.dumps(spell_buff_stats)
    params['has_spell_buffs'] = bool(spell_buff_stats)

    params['build_tags'] = [{'id': t.id, 'name': t.display_name, 'slug': t.name}
                            for t in char.tags.all().order_by('created_time')]
    params['can_edit_tags'] = (not is_guest
                               and char.owner_id is not None
                               and request.user.is_authenticated
                               and char.owner_id == request.user.id)

    params.update(vote_data)
    params.update(solution_params)
    params['build_patch'] = build_patch_info(char, generation)
    params['max_stat_value'] = MAX_STAT_VALUE
    if is_guest:
        params['shown_totals'], params['shown_base'] = _shown_figures(worn, params)

    if not is_guest:
        from chardata.item_exchange import _owned_item_ids
        params['stat_overrides_json'] = json.dumps(_shown_stat_overrides(char))
        owned_ids = _owned_item_ids(request, char)
        params['owned_item_ids_json'] = json.dumps(sorted(owned_ids)) if owned_ids else None

    response = set_response(request,
                            'chardata/solution.html',
                            params,
                            char)
    return response


def gallery_refusal_sentence(char, page=None):
    """The sentence to show the author, or ''."""
    return _gallery_sentence_for(char, getattr(char, '_solution_changes', None), page)


# Named, not only the changed ones: a solve may publish the build while its owner hides it
SHARING_FIELDS = ('link_shared', 'auto_publish', 'modified_time')


@require_POST
def get_sharing_link(request, char_id):
    """Publish a build. POST only: no CSRF check on a GET."""
    char = get_char_or_raise(request, char_id)

    was_shared = char.link_shared
    char.link_shared = True
    # The author chose, auto_publish no longer applies
    char.auto_publish = False
    char.save(update_fields=SHARING_FIELDS)
    if not was_shared:
        public_counts.after_commit(char.game_version)

    return HttpResponseText(generate_link(request, char))


@require_POST
def hide_sharing_link(request, char_id):
    char = get_char_or_raise(request, char_id)

    was_shared = char.link_shared
    char.link_shared = False
    # Same here: a private build must stay private through later solves
    char.auto_publish = False
    char.save(update_fields=SHARING_FIELDS)
    if was_shared:
        public_counts.after_commit(char.game_version)
    forget_cards([char.pk])

    return HttpResponseText('hid')

def get_client_ip(request):
    """The address our proxies saw, an IPv6 one as its /64, or None; never an X-Forwarded-For entry the caller wrote."""
    from chardata.fashionista_build_view import _caller
    address = _caller(request)
    return None if address == 'unknown' else address

def solution_linked(request, char_name, encoded_char_id):
    char = get_char_encoded_or_raise(encoded_char_id)
    if char.game_version != getattr(request, 'game_version', 'dofus3'):
        raise Http404
    # Missing or unreadable solution: 404, not 500
    try:
        minimal, solution = _page_solution(char)
        if solution is None:
            raise Http404
    except Http404:
        raise
    except Exception:
        logger.warning('shared build %s has an unreadable solution', char.id,
                       exc_info=True)
        raise Http404

    # Counted by page_seen_view once a browser reports having shown the page
    request.seen_build = encoded_char_id
    return _solution(request, char.pk, True, encoded_char_id, char=char,
                     live_solution=solution, solved_minimal=minimal)

# robots.txt `Disallow: /*/word/` words, matched at any depth, so also in /s/<name>/
RESERVED_PATH_WORDS = frozenset((
    'account_deletion', 'addtag', 'best_defense', 'best_defense_linked', 'build_targets', 'change_password', 'check_username',
    'check_your_email',
    'choose_item', 'choose_set', 'compare_turns', 'confirm_account_deletion', 'confirm_email',
    'confirm_email_change',
    'copysharedtoversion',
    'copytoversion', 'createproject',
    'delete_account', 'delete_account_password',
    'delete_item', 'delete_set', 'deletecomment', 'deleteprojects',
    'do_recover_password', 'duplicatemyproject', 'duplicateproject',
    'duplicatesomeonesproject', 'edit_item', 'edit_set', 'email_change',
    'email_confirmed',
    'exchange', 'exclusions', 'exclusionspost', 'fashion', 'feed',
    'follow', 'forbidcatalogue', 'get_compare_sharing_link', 'get_item_stats_compare',
    'getitemdetails', 'getsharinglink', 'hidesharinglink', 'inclusions',
    'inclusionspost', 'initbasestats', 'initbasestatspost', 'inventory',
    'itemadd', 'itemexchange', 'loadproject', 'local_login', 'login',
    'login_page', 'manageaccount', 'minstatspost', 'monster_targets',
    'options', 'optionspost', 'out', 'postcomment', 'project', 'random', 'register',
    'remove', 'removetag', 'reportcomment', 'restoreprojects', 'save_char', 'saveaccount',
    'saveproject', 'saveprojecttouser', 'send', 'setitemforbidden',
    'setitemlocked', 'setitemstatoverride', 'setslotlockempty', 'settings', 'setup',
    'setuppreview',
    'solution', 'spells', 'statspost', 'unfollow', 'update_item',
    'update_set', 'votebuild', 'weightsminspost', 'wizard', 'wizardgetsliders',
    'wizardpost', 'workshop',
    'best_combo', 'choose_compare_sets_post', 'closestset', 'compare_set_search_proj_name',
    'continuesearch', 'edit_item_search_item', 'edit_item_search_sets', 'exclusionsreset',
    'export', 'generationscore', 'infeasible', 'keepclosest', 'keepgeneration', 'longsearch',
    'min_stats', 'namegeneration', 'restoregeneration', 'searchagain', 'setcharcolors',
    'setchargender', 'setcharhidden', 'setpieceadditions', 'setweaponforge',
    'solutiongeneration', 'stats', 'tailoring',
))


def _off_the_robots_rules(slug):
    """The slug, with -build appended when it is exactly a robots rule word."""
    if slug.lower() in RESERVED_PATH_WORDS:
        return slug + '-build'
    return slug


def _shared_build_slug(char):
    """The build's name, or its class and level when it has none."""
    if char.char_name and char.char_name not in ('.', '..'):
        return _off_the_robots_rules(char.char_name)
    parts = [str(char.char_class or '').strip(), str(char.level or '').strip()]
    slug = '-'.join(p for p in parts if p).lower().replace(' ', '-')
    return _off_the_robots_rules(slug or 'shared')


def _shared_build_breadcrumb(char, seo_class, seo_build, class_gallery=None):
    """Breadcrumb JSON-LD of a shared build: site, community list, class page when indexed, build."""
    from chardata.encyclopedia_view import _breadcrumb_jsonld
    prefix = ('' if char.game_version in (None, '', 'dofus3')
              else '/' + char.game_version)
    leaf = ' '.join(part for part in (seo_class, seo_build,
                                      str(char.level or '')) if part)
    gallery_url = '%s%s/sharedbuilds/' % (SITE_URL, prefix)
    crumbs = [('Dofus Fashionista', SITE_URL + '/'),
              (str(_('Community Dofus Builds')), gallery_url)]
    if class_gallery:
        crumbs.append((class_gallery['title'],
                       '%s%s/' % (gallery_url, class_gallery['slug'])))
    crumbs.append((leaf, SITE_URL + shared_build_path(char)))
    return _breadcrumb_jsonld(crumbs)


def _shared_build_jsonld(char, seo_class, seo_build, description, solution):
    """The build as structured data: what it is, for which game, and every piece worn."""
    from chardata.encyclopedia_view import json_for_ld
    from chardata.official_site import get_item_link
    version = char.game_version or 'dofus3'
    label = get_game_version(version).label
    pieces = []
    for slot in _SHARE_SLOT_ORDER:
        for item in (solution.items.get(slot, []) if solution is not None else []):
            name = getattr(item, 'name', None)
            if not (getattr(item, 'item_added', False) and name and name != 'NoItem'):
                continue
            name = getattr(item, 'localized_name', None) or name
            piece = {'@type': 'ListItem', 'position': len(pieces) + 1, 'name': name}
            link = get_item_link(getattr(item, 'ankama_type', None),
                                 getattr(item, 'ankama_id', None), name, version)
            if link:
                piece['url'] = SITE_URL + link
            pieces.append(piece)
    payload = {
        '@context': 'https://schema.org',
        '@type': 'CreativeWork',
        'name': char.char_name or ' '.join(
            part for part in (seo_class, seo_build, str(char.level or '')) if part),
        'description': description,
        'url': SITE_URL + shared_build_path(char),
        'inLanguage': get_supported_language(),
        'about': {'@type': 'VideoGame',
                  'name': label if label.startswith('Dofus') else 'Dofus ' + label},
    }
    if char.solved_time:
        payload['dateModified'] = char.solved_time.isoformat()
    if pieces:
        payload['mainEntity'] = {'@type': 'ItemList', 'numberOfItems': len(pieces),
                                 'itemListElement': pieces}
    return json_for_ld(payload)


def _shown_figures(solution, params):
    """(totals, base points) written as the page's script writes them, for readers that run no script."""
    exos = json.loads(params['exo_points_json'])
    piece_exos = json.loads(params.get('piece_exos_json', 'null'))
    if piece_exos is not None:
        exos = piece_exos['points']
    elif exos is None:
        options = json.loads(params['options_json'])
        exos = {key: 1 for key in ('ap', 'mp', 'range')
                if options.get(key + '_exo') is True}
    totals = {}
    for key, value in solution.get_stats_total().items():
        exo = exos.get(key) or 0
        totals[key] = floatformat(value - exo, '0g') + ('+%d' % exo if exo else '')
    return totals, {key: floatformat(value, '0g')
                    for key, value in solution.get_stats_base().items()}


def shared_build_path(char):
    """Canonical url of a shared build. The view reads only the id."""
    from urllib.parse import quote
    prefix = '' if char.game_version in (None, '', 'dofus3') else '/' + char.game_version
    return '%s/s/%s/%s/' % (prefix,
                            quote(_shared_build_slug(char).encode('utf-8'),
                                  safe=''),
                            encode_char_id(int(char.id)))


def generate_link(request, char):
    """Canonical link of the build, on SITE_URL whatever host the request used."""
    return SITE_URL + shared_build_path(char)

def _item_id_for_name(structure, item_name, posted_id=None):
    """Id the lock and forbid lists store, or None if the version lacks the item."""
    try:
        posted = structure.get_item_by_id(int(posted_id))
    except (TypeError, ValueError):
        posted = None
    if (posted is not None and not getattr(posted, 'dofus_touch', False)
            and item_name in (posted.name, getattr(posted, 'or_name', None))):
        return posted.id
    item = structure.get_item_by_name(item_name)
    if item is not None:
        return item.id
    branches = structure.get_or_item_by_name(item_name)
    return branches[0].id if branches else None


@require_POST
@locks_the_build
def set_item_locked(request, char_id):
    char = get_char_or_raise(request, char_id)
        
    slot = request.POST.get('slot', None)
    item_name = request.POST.get('equip', None)
    locked = request.POST.get('locked', None)

    if slot not in slots_for(char.game_version):
        return HttpResponseBadRequest('unknown slot')

    structure = get_structure()
    item_id = _item_id_for_name(structure, item_name, request.POST.get('item_id'))
    if item_id is None:
        return HttpResponseBadRequest('unknown item')
    if locked == 'true':
        if not set_item_included(char, item_id, slot, True):
            locks = get_inclusions_dict(char)
            if repeats_ring(char, slot, item_id, locks):
                return HttpResponseBadRequest(_('The game does not let you wear this item twice.'),
                                              content_type='text/plain; charset=utf-8')
            beside = {other for other_slot, other in locks.items()
                      if other_slot != slot and other != ''}
            reasons = reasons_the_build_cannot_wear(
                char, structure.get_item_by_id(item_id), beside)
            return HttpResponseBadRequest(not_locked_text(reasons),
                                          content_type='text/plain; charset=utf-8')
    elif locked == 'false':
        set_item_included(char, item_id, slot, False)
    
    return HttpResponseText('ok')

@require_POST
def set_char_gender(request, char_id):
    """The preview and the one-sex pieces read it; the stored solution is left as it is."""
    char = get_char_or_raise(request, char_id)
    char.gender = posted_gender(request.POST.get('gender'))
    char.save(update_fields=['gender'])
    solution = get_solution(char)
    look = dict(get_character_look(char, solution,
                                   getattr(request, 'game_version', 'dofus3')) or {})
    look['wears_a_one_sex_piece'] = any(
        item.item_added and getattr(item, 'sexes', ())
        for item in getattr(solution, 'item_list', None) or ())
    return HttpResponseJson(json.dumps(look))


@require_POST
@locks_the_build
def set_weapon_forge(request, char_id):
    char = get_char_or_raise(request, char_id)
    version = char.game_version
    choice = weapon_forge.read_choice(char.weapon_forge)
    for kind in weapon_forge.KINDS:
        if kind not in request.POST:
            continue
        if kind not in weapon_forge.kinds(version):
            return HttpResponseBadRequest()
        value = request.POST[kind]
        if value == '':
            choice.pop(kind, None)
        elif value == 'none':
            choice[kind] = None
        else:
            entry = weapon_forge.read_option(version, kind, value)
            if entry is None:
                return HttpResponseBadRequest()
            choice[kind] = entry
    char.weapon_forge = weapon_forge.write_choice(choice)
    char.save(update_fields=['weapon_forge'])
    remove_cache_for_char(char.id)
    return HttpResponseText('ok')


@require_POST
@locks_the_build
def set_piece_additions(request, char_id):
    """Keeps a transcendence rune or an exo on a locked piece, or bars a piece from a kind of addition, for the next generation."""
    char = get_char_or_raise(request, char_id)
    post = request.POST
    before = piece_additions.locked_additions(char)
    try:
        item_id = int(post.get('item_id', ''))
        if 'transcendence' in post:
            rune_id = int(post['transcendence']) if post['transcendence'] else None
            done = piece_additions.lock_transcendence(char, post.get('slot'), item_id, rune_id)
        elif 'exo' in post:
            done = piece_additions.lock_exo(char, post.get('slot'), item_id, post['exo'] or None)
        else:
            done = piece_additions.bar_addition(char, item_id, post.get('bar'),
                                                post.get('barred') == 'true')
    except ValueError:
        done = False
    if not done:
        return HttpResponseBadRequest()
    remove_cache_for_char(char.id)
    removed = '' if 'bar' in post else piece_additions.removed_locks_text(char, before, post.get('slot'))
    if removed:
        return HttpResponseJson(json.dumps({'message': removed}))
    return HttpResponseText('ok')


@require_POST
def set_char_colors(request, char_id):
    """Preview only, never the build."""
    char = get_char_or_raise(request, char_id)
    game_version = getattr(request, 'game_version', 'dofus3')
    solution = get_solution(char)
    current = get_character_look(char, solution, game_version)
    if current is None and preview_is_on():
        char.colors = ','.join(read_colors(request.POST.get('colors')))
    else:
        defaults = _default_colors(char, current)
        wanted = parse_colors(request.POST.get('colors'), defaults)
        char.colors = '' if wanted == defaults else ','.join(wanted)
    char.save(update_fields=['colors'])
    look = get_character_look(char, solution, game_version)
    return HttpResponseJson(json.dumps(look or {}))


@require_POST
def set_char_hidden(request, char_id):
    """Which pieces the preview leaves off. The solution keeps them all."""
    char = get_char_or_raise(request, char_id)
    char.hidden_parts = ','.join(parse_hidden(request.POST.get('hidden')))
    char.save(update_fields=['hidden_parts'])
    look = get_character_look(char, get_solution(char),
                              getattr(request, 'game_version', 'dofus3'))
    return HttpResponseJson(json.dumps(look or {}))


@require_POST
@locks_the_build
def set_item_forbidden(request, char_id):
    char = get_char_or_raise(request, char_id)
        
    slot = request.POST.get('slot', None)
    item_name = request.POST.get('equip', None)
    forbidden = request.POST.get('forbidden', None)
    
    structure = get_structure()
    item_id = _item_id_for_name(structure, item_name, request.POST.get('item_id'))
    if item_id is None:
        return HttpResponseBadRequest('unknown item')

    if forbidden == 'true':
        set_excluded(char, item_id, True)
    elif forbidden == 'false':
        set_excluded(char, item_id, False)

    return HttpResponseText('ok')

@require_POST
@locks_the_build
def set_slot_lock_empty(request, char_id):
    char = get_char_or_raise(request, char_id)

    slot = request.POST.get('slot', None)
    locked = request.POST.get('locked', None)

    if slot not in slots_for(char.game_version):
        return HttpResponseBadRequest('unknown slot')

    set_empty_slot(char, slot, locked == 'true')

    return HttpResponseText('ok')
