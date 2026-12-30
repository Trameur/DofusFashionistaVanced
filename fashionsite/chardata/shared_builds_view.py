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

from django.conf import settings
from django.db.models import Count, Exists, F, Func, OuterRef, Q, TextField
from django.db.models.functions import SHA256
from django.core.cache import cache
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.core.paginator import Paginator, EmptyPage, Page, PageNotAnInteger
from django.http import (Http404, HttpResponsePermanentRedirect,
                         HttpResponseRedirect, JsonResponse)
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
import copy
import hashlib
import logging
import json
import pickle

from chardata import gallery_filters, public_counts
from chardata.translation_util import (LOCALIZED_CHARACTER_CLASSES,
                                       localized_stat_name)
from chardata.data_versions import build_patch_info
from chardata.middleware import account_vanished
from chardata.models import BuildComment, BuildTag, BuildVote, Char, CHAR_BLOBS
from chardata.official_site import _slugify_name
from chardata.version_compat import class_exists_in_version
from chardata.pagination import pagination_items
from chardata.proof import stated_proof
from chardata.solution import gap_percent
from chardata.url_language import (SITE_URL, hreflang_alternates, prefixed_page_alternates,
                                   split_language_prefix)
from chardata.util import read_solution_stats, safe_int, set_response, version_reverse
from chardata.encoded_char_id import encode_char_id
from chardata.model_wrappers import (char_build_label, class_label,
                                     translate_build_name)
from chardata.image_store import get_image_url
from chardata.inventory_changes import last_changes
from chardata.public_name import shown_names
from chardata.item_sources import (format_acquisition_counts, source_id,
                                   summarize_by_ankama_id)
from chardata.solution import get_solution
from chardata.served_versions import is_served, served_versions
from chardata.solution_scores import calculate_public_build_score
from chardata.supporters import supporter_ids
from chardata.stat_icons import get_stat_icon_path
from chardata.presets import option_box_labels, setup_columns
from chardata.smart_build import ASPECT_TO_NAME, ASPECT_TO_SHORT_NAME
from fashionistapulp.dofus_constants import TYPE_NAME_TO_SLOT, TYPE_NAME_TO_SLOT_NUMBER, slots_for
from fashionistapulp.fashion_util import strip_accents
from fashionistapulp.game_versions import main_game
from chardata.legacy_ids import repair_minimal_solution
from fashionistapulp.modelresult import get_item_in_slot
from fashionistapulp.structure import (get_current_game_version, get_structure,
                                       set_current_game_version)
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static


logger = logging.getLogger(__name__)

# Create reverse mapping from short names to keys
SHORT_NAME_TO_KEY = {v: k for k, v in ASPECT_TO_SHORT_NAME.items()}
SHARED_BUILDS_PAGE_SIZE = 24
SHARED_BUILD_META_CACHE_TIMEOUT = 6 * 60 * 60

# Below this many shared builds a class page is noindex and out of the sitemap
CLASS_PAGE_MIN_BUILDS = 10
CLASS_COUNTS_CACHE_TIMEOUT = public_counts.LONGEST_KEPT_COUNT_SECONDS
LEVEL_RANGES = ((1, 49), (50, 99), (100, 149), (150, 199), (200, 200))


def _get_valid_slots_for_type(type_name):
    slot_name = TYPE_NAME_TO_SLOT.get(type_name)
    if slot_name is None:
        return set()

    slot_count = TYPE_NAME_TO_SLOT_NUMBER.get(type_name, 1)
    if slot_count > 1:
        return set('%s%d' % (slot_name, idx) for idx in range(1, slot_count + 1))
    return {slot_name}


def _meta_cache_key(pk, modified_time, game_version='dofus3', gender=0, owner_id=None,
                    inventory_time=None, revision=None, forge='', solution_stamp=None):
    parts = (pk, game_version, modified_time, gender, owner_id, inventory_time, forge,
             solution_stamp, revision or gallery_filters.data_revision(game_version),
             get_supported_language())
    return 'shared-build-meta-v10-' + hashlib.sha256(repr(parts).encode()).hexdigest()


def _get_shared_build_meta_cache_key(char, changes=None, revision=None):
    if changes is None:
        changes = last_changes(char.game_version)
    stamp = getattr(char, '_solution_stamp', None)
    if stamp is None:
        stamp = hashlib.sha256(bytes(char.minimal_solution).hex().upper().encode()).hexdigest()
    return _meta_cache_key(char.pk, char.modified_time, char.game_version, char.gender,
                           char.owner_id, changes.get(char.owner_id), revision, char.weapon_forge, stamp)


def _get_preview_items(minimal_solution, structure, game_version):
    preview_items = []
    item_per_slot = getattr(minimal_solution, 'item_per_slot', {}) or {}
    language = get_supported_language()

    for slot in slots_for(game_version):
        item_id = item_per_slot.get(slot)
        if item_id is None:
            continue
        item = get_item_in_slot(structure, item_id, slot)
        if item is None:
            continue
        preview_items.append({
            'slot': slot,
            'name': structure.get_item_name_in_language(item, language),
            'image_url': static(get_image_url(
                structure.get_type_name_by_id(item.type),
                item.name,
                game_version)),
        })
    return preview_items


def _get_compact_stats(solution, structure):
    total_stats = solution.get_stats_total()
    compact_stats = []

    def add_chip(key, value, label=None, icon_key=None):
        if not value:
            return
        icon_path = get_stat_icon_path(icon_key or key)
        compact_stats.append({
            'key': key,
            'label': label,
            'value': int(value) if float(value).is_integer() else round(value, 1),
            'icon_url': static(icon_path) if icon_path else None,
        })

    for stat_key in ['ap', 'mp', 'range', 'summon', 'vit', 'wis', 'str', 'int', 'cha', 'agi', 'pow', 'ch']:
        stat = structure.get_stat_by_key(stat_key)
        if stat is None:
            continue
        add_chip(stat_key, total_stats.get(stat_key, 0), label=localized_stat_name(stat.name))

    return compact_stats


def _tolerance_shown(build_meta):
    """The percent of the best a quick search stopped within, in the reader's language; None for any other verdict."""
    tolerance = build_meta.get('solver_tolerance')
    return gap_percent(tolerance) if tolerance and build_meta.get('solver_proven') is False else None


def _get_shared_build_meta(char, changes=None, page=None, revision=None):
    prepared = vars(char).pop('_project_card', None)
    if prepared is not None:
        cache_key, cached_meta = prepared
    else:
        cache_key = _get_shared_build_meta_cache_key(char, changes, revision)
        cached_meta = cache.get(cache_key)
    if cached_meta is not None:
        return cached_meta
    meta = _open_build(char, page=page)
    cache.set(cache_key, meta, SHARED_BUILD_META_CACHE_TIMEOUT)
    return meta


def _invalid_and_temporix(char, changes, revision):
    """What the gallery filters ask of a build, without what only its card shows."""
    meta = cache.get(_get_shared_build_meta_cache_key(char, changes, revision)) or _open_build(char, card=False)
    return meta['is_invalid'], meta.get('temporix', False)


def _open_build(char, card=True, page=None):
    meta = {
        'has_outdated_slots': False,
        'has_condition_issues': False,
        'has_missing_items': False,
        'is_invalid': False,
        # The build page itself can't exist, don't link it
        'cannot_render': False,
        'public_score': 0,
        # True proven optimum, False not proven, None unknown
        'solver_proven': None,
        'solver_tolerance': None,
        'solver_above_zero': False,
        'preview_items': [],
        'compact_stats': [],
        'acquisition_summary': '',
    }

    if not char.minimal_solution:
        return meta

    if char.game_version == 'wakfu':
        from chardata.wakfu_builds import gallery_facts
        meta.update(gallery_facts(char) or {'cannot_render': True})
        return meta

    game_version = char.game_version or 'dofus3'
    previous_game_version = get_current_game_version()
    set_current_game_version(game_version)
    try:
        structure = get_structure(game_version)

        try:
            saved = pickle.loads(char.minimal_solution) if page is None else page[0]
            minimal_solution = copy.copy(saved)
            # Same repair as the build page
            repaired = repair_minimal_solution(char, minimal_solution)
        except Exception:
            meta['has_outdated_slots'] = True
            meta['is_invalid'] = True
            meta['cannot_render'] = True
            return meta

        item_per_slot = getattr(minimal_solution, 'item_per_slot', {}) or {}
        solved_input = getattr(minimal_solution, 'input', None) or {}
        # TemporiX builds go past 12 AP and 6 MP
        solved_options = solved_input.get('options') or {}
        meta['temporix'] = bool(solved_options.get('temporix'))
        if card:
            meta['solver_proven'], meta['solver_tolerance'], meta['solver_above_zero'] = (
                stated_proof(char, minimal_solution, weigh=False) if page is None or repaired else page[2])
            meta['preview_items'] = _get_preview_items(
                minimal_solution, structure, game_version)
        acquisition_entries = []
        for slot, item_id in item_per_slot.items():
            if item_id is None:
                continue

            item = get_item_in_slot(structure, item_id, slot)
            if item is None:
                meta['has_missing_items'] = True
                meta['has_outdated_slots'] = True
                continue

            item_type_name = structure.get_type_name_by_id(item.type)
            if slot not in _get_valid_slots_for_type(item_type_name):
                meta['has_outdated_slots'] = True
            acquisition_entries.append((source_id(item), item_type_name))

        if card:
            counts = summarize_by_ankama_id(acquisition_entries, game_version)
            meta['acquisition_summary'] = format_acquisition_counts(
                counts['craftable'], counts['drop_only'], counts['unknown'])

        try:
            solution = get_solution(char, saved) if page is None else page[1]
        except Exception:
            solution = None

        if solution is None:
            meta['cannot_render'] = True
            meta['is_invalid'] = (
                meta['has_outdated_slots'] or meta['has_condition_issues'])
            return meta

        if card:
            try:
                meta['public_score'] = calculate_public_build_score(
                    solution, game_version) or 0
                meta['compact_stats'] = _get_compact_stats(solution, structure)
            except Exception:
                meta['public_score'] = 0
                meta['compact_stats'] = []

        meta['has_condition_issues'] = any(
            item.item_added and solution.get_violations_on_item(item)
            for item in solution.item_list)
        meta['is_invalid'] = (
            meta['has_outdated_slots'] or meta['has_condition_issues'])
        return meta
    finally:
        set_current_game_version(previous_game_version)


# Params that filter the list, closed on purpose: utm_source is not a filter
_FILTER_PARAMS = frozenset({
    'char_class', 'min_level', 'max_level', 'order_by', 'search',
    'user_search', 'show_liked', 'show_favorited', 'hide_invalid', 'tag',
    'temporix', 'role',
})
_ASPECT_PREFIX = 'check_'
_TEMPORIX_FILTER_VALUES = frozenset({'only', 'hide'})


def _canonical_url(request, page_obj):
    """Canonical url with the page number, the plain list for a filtered view."""
    filtered = any(
        (key in _FILTER_PARAMS or key.startswith(_ASPECT_PREFIX))
        and any((value or '').strip() for value in values)
        for key, values in request.GET.lists() if key != 'page')
    address = SITE_URL + request.path
    number = getattr(page_obj, 'number', 1) or 1
    if filtered or number <= 1:
        return address
    return '%s?page=%d' % (address, number)


def _shared_chars(game_version=None):
    builds = Char.objects.filter(link_shared=True, deleted=False).exclude(minimal_solution=b'')
    if game_version is None:
        return builds.filter(game_version__in=served_versions())
    return builds.filter(game_version=game_version) if is_served(game_version) else builds.none()


def readable_build(char):
    try:
        if char.game_version == 'wakfu':
            from chardata.wakfu_builds import filter_facts
            return 'role' in filter_facts(char)
        return not _open_build(char, card=False)['cannot_render']
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def range_label(level_range):
    low, high = level_range
    return str(low) if low == high else '%d-%d' % (low, high)


_RANGE_BY_LABEL = {range_label(level_range): level_range
                   for level_range in LEVEL_RANGES}


def _class_level_counts(game_version):
    """{char_class: (shared builds, {level range: shared builds})}."""
    if not is_served(game_version):
        return {}
    key = 'shared-builds-class-levels-v1-%s-%s' % (game_version, public_counts.mark(game_version))
    counts = cache.get(key)
    if counts is None:
        counts = {}
        rows = (_shared_chars(game_version)
                .values('char_class', 'level')
                .annotate(n=Count('id'))
                .order_by('char_class', 'level'))
        for row in rows:
            char_class = row['char_class']
            if not char_class or not class_exists_in_version(char_class, game_version):
                continue
            total, by_range = counts.get(char_class, (0, {}))
            for low, high in LEVEL_RANGES:
                if low <= row['level'] <= high:
                    by_range[low, high] = by_range.get((low, high), 0) + row['n']
            counts[char_class] = (total + row['n'], by_range)
        cache.set(key, counts, CLASS_COUNTS_CACHE_TIMEOUT)
    return counts


def has_shared_builds(game_version):
    if not is_served(game_version):
        return False
    return cache.get_or_set('shared-builds-any-v1-%s' % game_version,
                            lambda: _shared_chars(game_version).exists(),
                            CLASS_COUNTS_CACHE_TIMEOUT)


def class_build_counts(game_version):
    """{char_class: shared builds} for the classes this version has."""
    return {char_class: total for char_class, (total, _by_range)
            in _class_level_counts(game_version).items()}


def level_range_counts(game_version, char_class):
    """[(level range, shared builds)] for the ranges that have their own page."""
    if game_version == 'wakfu':
        return []
    total, by_range = _class_level_counts(game_version).get(char_class, (0, {}))
    # A range holding every build of the class would copy the class page
    return [(level_range, by_range[level_range]) for level_range in LEVEL_RANGES
            if CLASS_PAGE_MIN_BUILDS <= by_range.get(level_range, 0) < total]


def indexable_level_pages(game_version):
    """[(class slug, range label)] of the level pages of this version."""
    return sorted((slug_for_class(char_class), range_label(level_range))
                  for char_class in class_build_counts(game_version)
                  if char_class in LOCALIZED_CHARACTER_CLASSES
                  for level_range, _count in level_range_counts(game_version, char_class))


def count_votes(chars):
    """Set like_count and favorite_count on each of these builds."""
    counts = {}
    if chars:
        for row in (BuildVote.objects.filter(build_id__in=[char.id for char in chars])
                    .values('build_id', 'vote_type').annotate(cnt=Count('id'))):
            counts[(row['build_id'], row['vote_type'])] = row['cnt']
    for char in chars:
        char.like_count = counts.get((char.id, 'like'), 0)
        char.favorite_count = counts.get((char.id, 'favorite'), 0)


_VOTE_ORDERS = {'likes': 'like', 'favorites': 'favorite'}


def _most_voted_rows(rows, order_by):
    """Rows led by the id of a build, most voted first when the order asks for it."""
    if order_by not in _VOTE_ORDERS:
        return rows
    votes = dict(BuildVote.objects.filter(vote_type=_VOTE_ORDERS[order_by])
                 .values_list('build_id').annotate(Count('id')))
    return sorted(rows, key=lambda row: -votes.get(row[0], 0))


class MostVotedFirst:
    """Build ids for a paginator, most voted first, then the others in their own order."""

    def __init__(self, builds, vote_type):
        self._builds = builds
        votes = BuildVote.objects.filter(vote_type=vote_type)
        self._voted = (votes.filter(build__in=builds.order_by().values('id'))
                       .values('build_id').annotate(votes=Count('id'))
                       .order_by('-votes', '-build__modified_time', '-build_id'))
        self._others = (builds.filter(~Exists(votes.filter(build=OuterRef('pk'))))
                        .values_list('id', flat=True))

    def count(self):
        return self._builds.count()

    def __getitem__(self, part):
        ids = [row['build_id'] for row in self._voted[part]]
        missing = part.stop - part.start - len(ids)
        if missing:
            voted = part.start + len(ids) if ids else self._voted.count()
            start = max(part.start - voted, 0)
            ids += self._others[start:start + missing]
        return ids


def slug_for_class(char_class):
    return char_class.lower()


def indexable_class_slugs(game_version):
    """Slugs of the class pages of this version that ask to be indexed."""
    return sorted(slug_for_class(char_class)
                  for char_class, count in class_build_counts(game_version).items()
                  if char_class in LOCALIZED_CHARACTER_CLASSES
                  and count >= CLASS_PAGE_MIN_BUILDS)


def class_galleries(game_version):
    """The class pages worth a link, in the page language: [{slug, label, title}]."""
    links = []
    for char_class, count in class_build_counts(game_version).items():
        if char_class in LOCALIZED_CHARACTER_CLASSES and count >= CLASS_PAGE_MIN_BUILDS:
            label = str(class_label(char_class, game_version))
            title = (_('Wakfu %(class_name)s Builds') if game_version == 'wakfu'
                     else _('%(class_name)s Builds'))
            links.append({'slug': slug_for_class(char_class), 'label': label,
                          'title': title % {'class_name': label}})
    return sorted(links, key=lambda link: _sort_key(link['label']))


def level_galleries(game_version):
    """The class pages of each level range, in the page language: [{label, classes: [{slug, label}]}]."""
    by_label = {}
    for slug, label in indexable_level_pages(game_version):
        char_class = _class_for_slug(slug)[0]
        by_label.setdefault(label, []).append(
            {'slug': slug, 'label': str(LOCALIZED_CHARACTER_CLASSES[char_class])})
    return [{'label': label, 'classes': sorted(by_label[label], key=lambda link: _sort_key(link['label']))}
            for label in map(range_label, LEVEL_RANGES) if label in by_label]


def class_gallery(game_version, char_class):
    """The link to one class's page, None while that page is not indexed."""
    slug = slug_for_class(char_class or '')
    return next((link for link in class_galleries(game_version)
                 if link['slug'] == slug), None)


NEXT_GUIDES = ('which-element-for-my-class', 'what-to-wear-at-each-level')


def _next_guides(game_version):
    """The guides a reader of a class page opens next: its element, then its gear by level."""
    from chardata.guides_content import list_guides
    guides = {guide['key']: guide for guide in list_guides(translation.get_language(), game_version)}
    return [guides[key] for key in NEXT_GUIDES if key in guides]


_classes_by_slug = None


def _class_for_slug(slug):
    """(class, canonical slug) for a canonical or localized slug, else None."""
    global _classes_by_slug
    if _classes_by_slug is None:
        found = {slug_for_class(char_class): char_class
                 for char_class in LOCALIZED_CHARACTER_CLASSES}
        for language, _name in settings.LANGUAGES:
            with translation.override(language):
                for char_class, label in LOCALIZED_CHARACTER_CLASSES.items():
                    alias = _slugify_name(str(label), '')
                    if alias:
                        found.setdefault(alias, char_class)
        _classes_by_slug = found
    char_class = _classes_by_slug.get(slug)
    if char_class is None:
        return None
    return char_class, slug_for_class(char_class)


def _gallery_path(request):
    """The version's gallery, prefixes kept: /fr/touch/sharedbuilds/."""
    return request.path.rsplit('/sharedbuilds/', 1)[0] + '/sharedbuilds/'


def _sort_key(label):
    return strip_accents(str(label)).lower()


def shared_builds_for_class(request, class_slug, level_range=None):
    levels = _RANGE_BY_LABEL.get(level_range)
    if level_range is not None and levels is None:
        raise Http404
    found = _class_for_slug(class_slug)
    if found is None:
        raise Http404
    char_class, canonical_slug = found
    gallery_path = _gallery_path(request)
    if not url_has_allowed_host_and_scheme(gallery_path, allowed_hosts=None):
        raise Http404
    game_version = getattr(request, 'game_version', 'dofus3')
    if not class_exists_in_version(char_class, game_version):
        return HttpResponseRedirect(gallery_path)
    if class_slug != canonical_slug:
        target = '%s%s/' % (gallery_path, canonical_slug)
        if levels:
            target += 'level-%s/' % level_range
        query = request.META.get('QUERY_STRING', '')
        if query:
            target = '%s?%s' % (target, query)
        if not url_has_allowed_host_and_scheme(target, allowed_hosts=None):
            raise Http404
        return HttpResponsePermanentRedirect(target)
    if not class_build_counts(game_version).get(char_class):
        return HttpResponseRedirect(gallery_path)
    if levels and levels not in dict(level_range_counts(game_version, char_class)):
        return HttpResponseRedirect('%s%s/' % (gallery_path, canonical_slug))
    return _gallery(request, forced_class=char_class, forced_levels=levels)


def prepare_project_cards(chars, changes):
    shared = [char for char in chars if char.link_shared and not char.deleted and char.minimal_solution]
    if not shared:
        return
    revision = gallery_filters.data_revision(shared[0].game_version)
    keys = [_get_shared_build_meta_cache_key(char, changes, revision) for char in shared]
    cached = cache.get_many(keys)
    missing = []
    for char, key in zip(shared, keys):
        char._project_card = key, cached.get(key)
        if key not in cached:
            missing.append(char)
    read_solution_stats(missing)


def _page_cards(page_ids, game_version, changes, revision):
    rows = _shared_chars(game_version).filter(id__in=page_ids).select_related('owner')
    # A continuation can change the proof without touching modified_time. HEX gives SQLite text too.
    stamp = SHA256(Func('minimal_solution', function='HEX', output_field=TextField()))
    chars = rows.defer(*CHAR_BLOBS).annotate(_solution_stamp=stamp).in_bulk()
    keys = {pk: _get_shared_build_meta_cache_key(char, changes, revision)
            for pk, char in chars.items()}
    cached = cache.get_many(keys.values())
    meta = {pk: cached[key] for pk, key in keys.items() if key in cached}
    missing = list(rows.filter(id__in=chars.keys() - meta.keys()))
    if game_version != 'wakfu':
        read_solution_stats(missing)
    for char in missing:
        chars[char.pk] = char
        meta[char.pk] = _get_shared_build_meta(char, changes, revision=revision)
    return [chars[pk] for pk in page_ids if pk in meta], meta


def shared_builds(request):
    """Display a page with all shared builds, with search and filter options."""
    return _gallery(request)


def _gallery(request, forced_class=None, forced_levels=None):
    # Get filter parameters from GET request
    char_class = forced_class or request.GET.get('char_class', '')
    min_level = request.GET.get('min_level', '')
    max_level = request.GET.get('max_level', '')
    if forced_levels:
        min_level, max_level = forced_levels
    order_by = request.GET.get('order_by', 'created')  # views, modified, created, likes, favorites
    search_query = request.GET.get('search', '')
    user_search = request.GET.get('user_search', '')
    show_liked = request.GET.get('show_liked', '')  # Show only liked builds by current user
    show_favorited = request.GET.get('show_favorited', '')  # Show only favorited builds by current user
    hide_invalid = request.GET.get('hide_invalid', '')
    tag_filter = (request.GET.get('tag') or '').strip().lower()
    page_number = request.GET.get('page', 1)

    # Dofus Touch only, ignored on other versions
    game_version = getattr(request, 'game_version', 'dofus3')
    temporix_filter = request.GET.get('temporix', '')
    if main_game(game_version) != 'touch' or temporix_filter not in _TEMPORIX_FILTER_VALUES:
        temporix_filter = ''

    role_filter = ''
    if game_version == 'wakfu':
        from fashionistapulp.wakfu_presets import PRESETS
        role_filter = request.GET.get('role', '')
        if role_filter not in PRESETS:
            role_filter = ''

    # Get selected build aspects from checkboxes
    selected_aspects = []
    for aspect in ['str', 'int', 'cha', 'agi', 'omni', 'vit', 'res', 'wis', 
                   'glasscannon', 'dam', 'crit', 'noncrit', 'heal', 'aprape', 'mprape',
                   'pvp', 'duel', 'trap', 'summon', 'pushback', 'pp', 'pods', 'balanced']:
        if request.GET.get(f'check_{aspect}'):
            selected_aspects.append(aspect)
    
    builds = _shared_chars(game_version)

    # Apply filters
    if char_class:
        builds = builds.filter(char_class=char_class)
    
    # Omni stands alone in char_build, although the page ticks its four elements too
    asked_aspects = [aspect for aspect in selected_aspects
                     if 'omni' not in selected_aspects or aspect not in ('str', 'int', 'cha', 'agi')]
    if 'crit' in asked_aspects:
        builds = builds.exclude(char_build__icontains=ASPECT_TO_SHORT_NAME['noncrit'])

    # Filter by selected build aspects (if any)
    if selected_aspects:
        # Balanced builds store no focus aspect
        if 'balanced' in selected_aspects:
            # Get all the focus aspects that should NOT be in the build
            focus_aspects = ['vit', 'glasscannon', 'dam', 'heal', 'aprape', 'mprape', 
                           'crit', 'res', 'wis', 'pp', 'pods', 'trap', 'summon', 
                           'pushback', 'noncrit']
            
            # Remove balanced from the list and filter for other aspects normally
            aspects_to_filter = [aspect for aspect in asked_aspects if aspect != 'balanced']
            
            # Match builds that contain the selected non-balanced aspects
            for aspect in aspects_to_filter:
                aspect_short = ASPECT_TO_SHORT_NAME.get(aspect, aspect)
                builds = builds.filter(char_build__icontains=aspect_short)
            
            # Exclude builds that contain any focus aspect (these are not balanced)
            for focus_aspect in focus_aspects:
                focus_short = ASPECT_TO_SHORT_NAME.get(focus_aspect, focus_aspect)
                builds = builds.exclude(char_build__icontains=focus_short)
        else:
            # Match builds that contain ALL selected aspects
            for aspect in asked_aspects:
                # Map aspect keys to their short names for matching
                aspect_short = ASPECT_TO_SHORT_NAME.get(aspect, aspect)
                builds = builds.filter(char_build__icontains=aspect_short)
    
    lowest, highest = safe_int(min_level, None), safe_int(max_level, None)
    # A Wakfu card shows the level of the stored set, which the level column can have left
    level_of_the_set = game_version == 'wakfu' and (lowest is not None or highest is not None)
    if not level_of_the_set:
        if lowest is not None:
            builds = builds.filter(level__gte=lowest)
        if highest is not None:
            builds = builds.filter(level__lte=highest)
    
    if search_query:
        builds = builds.filter(
            Q(name__icontains=search_query) |
            Q(char_name__icontains=search_query)
        )

    if tag_filter:
        builds = builds.filter(tags__name=tag_filter)
    
    # Filter by user
    if user_search:
        # The public name only: a username can hold an address
        builds = builds.filter(owner__useralias__alias__icontains=user_search)
    
    # Filter by liked/favorited (only for logged-in users)
    if request.user.is_authenticated:
        if show_liked:
            builds = builds.filter(buildvote__user=request.user, buildvote__vote_type='like')
        if show_favorited:
            builds = builds.filter(buildvote__user=request.user, buildvote__vote_type='favorite')
    
    # Order results
    if order_by == 'views':
        builds = builds.order_by('-view_count', '-modified_time')
    elif order_by == 'modified':
        builds = builds.order_by(
            F('modified_time').desc(nulls_last=True),
            F('created_time').desc(nulls_last=True),
            '-id'
        )
    elif order_by == 'created':
        builds = builds.order_by(
            F('created_time').desc(nulls_last=True),
            F('modified_time').desc(nulls_last=True),
            '-id'
        )
    elif order_by in _VOTE_ORDERS:
        builds = builds.order_by('-modified_time', '-created_time', '-id')
    else:
        builds = builds.order_by('-view_count', '-modified_time')

    # Sort and paginate on ids only, full rows drag the blobs through the MySQL sort buffer
    changes = last_changes(game_version)
    revision = gallery_filters.data_revision(game_version)

    def _rows_to_check():
        rows = builds.values_list('id', 'modified_time', 'gender', 'owner_id', 'weapon_forge')
        return _most_voted_rows(rows, order_by)

    builds_data = []
    complete = True
    if game_version == 'wakfu' and (hide_invalid or role_filter or level_of_the_set):
        from chardata.wakfu_builds import filter_facts

        def check(char):
            meta = cache.get(_get_shared_build_meta_cache_key(char, changes, revision)) or filter_facts(char)
            return meta['is_invalid'], meta.get('role'), meta.get('level', 0)

        def keeps(invalid, role, level):
            return (not (hide_invalid and invalid)
                    and (not role_filter or role == role_filter)
                    and (lowest is None or level >= lowest)
                    and (highest is None or level <= highest))

        listed, complete = gallery_filters.kept_ids(
            _rows_to_check(), game_version, keeps, check, page_number, SHARED_BUILDS_PAGE_SIZE,
            changes, _shared_chars(game_version), revision)
    elif hide_invalid or temporix_filter:
        def keeps(invalid, temporix):
            return not (hide_invalid and invalid
                        or temporix_filter == 'only' and not temporix
                        or temporix_filter == 'hide' and temporix)

        listed, complete = gallery_filters.kept_ids(
            _rows_to_check(), game_version, keeps,
            lambda char: _invalid_and_temporix(char, changes, revision), page_number, SHARED_BUILDS_PAGE_SIZE,
            changes, _shared_chars(game_version), revision)
    elif order_by in _VOTE_ORDERS:
        listed = MostVotedFirst(builds, _VOTE_ORDERS[order_by])
    else:
        listed = builds.values_list('id', flat=True)
    paginator = Paginator(listed, SHARED_BUILDS_PAGE_SIZE)
    try:
        builds_page = paginator.page(page_number)
    except PageNotAnInteger:
        builds_page = paginator.page(1)
    except EmptyPage:
        requested = int(page_number)
        if not complete and requested > paginator.num_pages:
            builds_page = Page([], requested, paginator)
        else:
            builds_page = paginator.page(paginator.num_pages)

    page_chars, meta_by_id = _page_cards(list(builds_page.object_list), game_version, changes, revision)

    count_votes(page_chars)

    owner_ids = [char.owner_id for char in page_chars if char.owner_id]
    names = shown_names({char.owner for char in page_chars if char.owner})
    supporter_owner_ids = supporter_ids(owner_ids)

    # Bulk-fetch tags for the page items.
    tags_by_char = {}
    comment_counts = {}
    if page_chars:
        page_char_ids_for_chips = [c.id for c in page_chars]
        for t in BuildTag.objects.filter(char_id__in=page_char_ids_for_chips).order_by('created_time'):
            tags_by_char.setdefault(t.char_id, []).append(
                {'name': t.display_name, 'slug': t.name})
        for row in (BuildComment.objects
                    .filter(build_id__in=page_char_ids_for_chips, deleted=False)
                    .values('build_id')
                    .annotate(cnt=Count('id'))):
            comment_counts[row['build_id']] = row['cnt']

    from chardata.solution_view import _shared_build_slug
    for char in page_chars:
        # Unreadable stored solution, no page to link to
        if meta_by_id.get(char.id, {}).get('cannot_render'):
            continue
        encoded_id = encode_char_id(int(char.id))
        link = request.build_absolute_uri(version_reverse(
            request, 'solution_linked', _shared_build_slug(char), encoded_id))

        creator_name = names.get(char.owner_id)

        build_meta = meta_by_id[char.id]
        if game_version == 'wakfu':
            char._gallery_level = build_meta['level']
            char._gallery_role = build_meta['role']
        build_name_translated = char_build_label(char)
        builds_data.append({
            'char': char,
            'link': link,
            'encoded_id': encoded_id,
            'public_score': build_meta.get('public_score', 0),
            # .get: older cached metas don't have this key
            'solver_proven': build_meta.get('solver_proven'),
            'solver_tolerance': _tolerance_shown(build_meta),
            'solver_above_zero': build_meta.get('solver_above_zero', False),
            'temporix': build_meta.get('temporix', False),
            'patch': build_patch_info(char, has_solution=True),
            'preview_items': build_meta['preview_items'],
            'compact_stats': build_meta['compact_stats'],
            'stats_in_fight': build_meta.get('stats_in_fight', False),
            'acquisition_summary': build_meta.get('acquisition_summary', ''),
            'view_count': char.view_count,
            'build_name_translated': build_name_translated,
            'creator_name': creator_name,
            'creator_supporter': char.owner_id in supporter_owner_ids,
            'like_count': char.like_count,
            'favorite_count': char.favorite_count,
            'user_liked': False,
            'user_favorited': False,
            'has_outdated_slots': build_meta['has_outdated_slots'],
            'has_condition_issues': build_meta['has_condition_issues'],
            'is_invalid': build_meta['is_invalid'],
            'tags': tags_by_char.get(char.id, []),
            'comment_count': comment_counts.get(char.id, 0),
        })

    # Get user's votes if logged in.
    if request.user.is_authenticated and builds_data:
        build_ids = [build['char'].id for build in builds_data]
        user_likes = set(BuildVote.objects.filter(
            user=request.user, vote_type='like', build_id__in=build_ids
        ).values_list('build_id', flat=True))
        user_favorites = set(BuildVote.objects.filter(
            user=request.user, vote_type='favorite', build_id__in=build_ids
        ).values_list('build_id', flat=True))

        for build in builds_data:
            build['user_liked'] = build['char'].id in user_likes
            build['user_favorited'] = build['char'].id in user_favorites
    
    class_counts = class_build_counts(game_version)
    all_classes = sorted(
        class_counts,
        key=lambda name: _sort_key(class_label(name, game_version)))
    class_links = [
        {'slug': slug_for_class(name),
         'label': str(class_label(name, game_version)),
         'count': class_counts[name],
         'current': name == forced_class}
        for name in all_classes if name in LOCALIZED_CHARACTER_CLASSES]

    canonical_url = _canonical_url(request, builds_page)
    gallery_url = SITE_URL + _gallery_path(request)
    trail = [
        {'@type': 'ListItem', 'position': 1,
         'name': 'Dofus Fashionista',
         'item': SITE_URL + split_language_prefix(request.path)[0] + '/'},
        {'@type': 'ListItem', 'position': 2,
         'name': str(_('Community Wakfu Builds') if game_version == 'wakfu'
                     else _('Community Dofus Builds')),
         'item': gallery_url if forced_class else canonical_url},
    ]
    class_title = ''
    class_description = ''
    class_introduction = ''
    level_links = []
    noindex = False
    if forced_class:
        class_name = str(class_label(forced_class, game_version))
        class_title = (_('Wakfu %(class_name)s Builds') if game_version == 'wakfu'
                       else _('%(class_name)s Builds')) % {'class_name': class_name}
        class_description = (_(
            '%(class_name)s builds for Wakfu, shared by players: equipment, runes '
            'and sublimations by level and role. Copy one, or start your '
            'own.') if game_version == 'wakfu' else _(
            'Browse %(class_name)s builds shared by Dofus players: optimized '
            'equipment sets by level and build type, with full stats. Find '
            'one to start your own.')) % {'class_name': class_name}
        if game_version == 'wakfu':
            class_introduction = _(
                '%(class_name)s builds for Wakfu, shared by players, by level '
                'and role.') % {'class_name': class_name}
        class_url = '%s%s/' % (gallery_url, slug_for_class(forced_class))
        trail.append({'@type': 'ListItem', 'position': 3, 'name': class_title,
                      'item': class_url if forced_levels else canonical_url})
        if forced_levels:
            words = {'class_name': class_name, 'levels': range_label(forced_levels)}
            class_title = _('%(class_name)s Builds, level %(levels)s') % words
            class_description = _(
                '%(class_name)s builds for level %(levels)s shared by Dofus '
                'players: full equipment sets with their stats. Find one to '
                'start your own.') % words
            trail.append({'@type': 'ListItem', 'position': 4,
                          'name': class_title, 'item': canonical_url})
        level_links = [
            {'slug': slug_for_class(forced_class), 'label': range_label(level_range),
             'count': count, 'current': level_range == forced_levels}
            for level_range, count in level_range_counts(game_version, forced_class)]
        noindex = class_counts.get(forced_class, 0) < CLASS_PAGE_MIN_BUILDS

    # Prepare aspect names and layout for checkboxes (same as projdetails.html)
    aspect_to_name = {k: str(v) for k, v in ASPECT_TO_NAME.items()}
    aspect_to_name.update({k: str(v) for k, v in option_box_labels(game_version).items()})
    aspect_layout = setup_columns(game_version)
    
    params = {
        'builds': builds_data,
        'page_obj': builds_page,
        # Every tenth page plus neighbours, so any page is a few clicks away
        'page_links': pagination_items(builds_page) if builds_page.object_list else [],
        'complete': complete,
        'nobody_shared': not builds_data and not _shared_chars(game_version).exists(),
        'previous_page': min(builds_page.number - 1, paginator.num_pages),
        'canonical_url': canonical_url,
        'breadcrumb_jsonld': json.dumps({
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            'itemListElement': trail,
        }, ensure_ascii=False),
        'all_classes': all_classes,
        'class_links': class_links,
        'level_links': level_links,
        'current_levels': forced_levels,
        'current_class': forced_class or '',
        'class_title': class_title,
        'class_description': class_description,
        'class_introduction': class_introduction,
        'next_guides': _next_guides(game_version) if forced_class and game_version != 'wakfu' else [],
        'aspect_to_name': json.dumps(aspect_to_name),
        'aspect_layout': json.dumps(aspect_layout),
        'selected_aspects': json.dumps(selected_aspects),
        'filters': {
            'char_class': char_class,
            'min_level': min_level,
            'max_level': max_level,
            'order_by': order_by,
            'search': search_query,
            'user_search': user_search,
            'show_liked': show_liked,
            'show_favorited': show_favorited,
            'hide_invalid': hide_invalid,
            'tag': tag_filter,
            'temporix': temporix_filter,
            'role': role_filter,
        }
    }
    if game_version == 'wakfu':
        from chardata.wakfu_solution_page import role_label
        from chardata.wakfu_build_options import top_level
        params['roles'] = [{'key': preset, 'label': role_label(preset)} for preset in PRESETS]
        params['top_level'] = top_level(get_structure(game_version))
    if request.GET:
        query = '?' + request.GET.urlencode()
        params['alternate_urls'] = {language: url + query for language, url
                                    in prefixed_page_alternates(request).items()}
        params['hreflang_urls'] = hreflang_alternates(request, canonical_url)
    if noindex or not complete:
        params['noindex'] = True
        params['hreflang_urls'] = {}

    response = set_response(request,
                            'chardata/shared_builds.html',
                            params)
    if not complete:
        response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@require_POST
def vote_build(request, build_id):
    """API endpoint to add/remove a vote (like or favorite) on a build"""
    try:
        build = Char.objects.get(id=build_id, link_shared=True, deleted=False)
        if not is_served(build.game_version):
            return JsonResponse({'error': _('Build not found')}, status=404)
        vote_type = request.POST.get('vote_type')  # 'like' or 'favorite'
        action = request.POST.get('action')  # 'add' or 'remove'
        
        if vote_type not in ['like', 'favorite']:
            return JsonResponse({'error': _('Invalid vote type')}, status=400)
        
        if action == 'add':
            BuildVote.objects.get_or_create(user=request.user, build=build, vote_type=vote_type)
            message = 'Added'
        elif action == 'remove':
            BuildVote.objects.filter(user=request.user, build=build, vote_type=vote_type).delete()
            message = 'Removed'
        else:
            return JsonResponse({'error': _('Invalid action')}, status=400)
        
        # Get updated counts
        like_count = BuildVote.objects.filter(build=build, vote_type='like').count()
        favorite_count = BuildVote.objects.filter(build=build, vote_type='favorite').count()
        
        return JsonResponse({
            'success': True,
            'message': message,
            'like_count': like_count,
            'favorite_count': favorite_count
        })
    except Char.DoesNotExist:
        return JsonResponse({'error': _('Build not found')}, status=404)
    except Exception as error:
        if account_vanished(request, error):
            raise
        logger.exception('Unexpected error while voting on build', extra={'build_id': build_id})
        return JsonResponse({'error': _('Internal server error')}, status=500)
