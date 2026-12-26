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

from django.http import HttpResponseRedirect
from django.utils.translation import gettext
from django.views.decorators.http import require_POST

from chardata.char_blobs import read_char_blob
from chardata.models import CharBaseStats
from chardata.util import (safe_int, get_char_or_raise, HttpResponseJson, build_section_url,
                           base_stat_rows, redirect_to_build_section)
from chardata.version_compat import filter_classes_for_version

from fashionistapulp.dofus_constants import (CHARACTER_CLASSES, get_soft_caps_for, STATS_NAMES,
                                             max_scroll_for_version,
                                             scrolls_push_cost_curve)

import json
import re
from decimal import Decimal, ROUND_FLOOR


MAX_TOTAL_VALUE = 3000
# fashion_action gives 5 points a level above the first
POINTS_PER_LEVEL = 5
HIGHEST_LEVEL = 230
GROUP_FIELD = 'setup_base_stats'
TABLE_GROUP = 'table'
DISTRIBUTION_GROUP = 'distribution'
POINT_CAPS_GROUP = 'point_caps'
GROUPS = (TABLE_GROUP, DISTRIBUTION_GROUP, POINT_CAPS_GROUP)
ROW_FIELD = 'setup_base_stats_row'
NUMBER = re.compile(r'[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)')
DISTRIBUTION_FIELD = 'choose_stats'
# {stat key: most characteristic value the distributed points may give}, in the options blob
POINT_CAPS_OPTION = 'point_caps'
POINT_CAP_FIELD = 'point_cap_%s'


def _bounded(value, ceiling):
    """Clamp to 0..ceiling."""
    return max(0, min(value, ceiling))


def setup_base_stats(request, char_id=0):
    return redirect_to_build_section(request, char_id, 'characteristics')

@require_POST
def save_char(request, char_id):
    char = _post(request, char_id)
    stats = _get_stats(char)
    stats['distrib'] = char.allow_points_distribution
    return HttpResponseJson(json.dumps(stats))

def init_base_stats(request, char_id):
    return redirect_to_build_section(request, char_id, 'characteristics')

@require_POST
def init_base_stats_post(request, char_id):
    char = _post(request, char_id)
    return HttpResponseRedirect(build_section_url(request, char.id))

def _post(request, char_id):
    char = get_char_or_raise(request, char_id)
    store_base_stats(char, request.POST)
    char.allow_points_distribution = posted_distribution(request.POST)
    char.save()
    
    return char


def _whole(raw):
    return safe_int(raw, 0)


def section_whole(raw):
    """A typed number rounded as the section script rounds it (Math.round); anything else is 0."""
    text = str(raw).strip()
    if not NUMBER.fullmatch(text):
        return 0
    return int((Decimal(text) + Decimal('0.5')).to_integral_value(rounding=ROUND_FLOOR))


def store_base_stats(char, post, rows=None, whole=_whole, fields=None):
    """Stores the posted scrolls and points, clamped to what the game allows at the build's level; rows limits it to those stats."""
    max_scroll = max_scroll_for_version(char.game_version, char.level)

    for element_name, abr in STATS_NAMES:
        if rows is not None and abr not in rows:
            continue
        basestats_list = CharBaseStats.objects.filter(char=char, stat=element_name)
        if len(basestats_list) == 0:
            basestats = CharBaseStats()
        else:
            basestats = basestats_list[0]
        basestats.char = char
        basestats.stat = element_name
        scrolled = basestats.scrolled_value
        points = basestats.total_value - scrolled
        if fields is None or 'scrolled_' + abr in fields:
            scrolled = whole(post.get('scrolled_' + abr, 0))
        if fields is None or 'points_' + abr in fields:
            points = whole(post.get('points_' + abr, 0))
        scrolled = _bounded(scrolled, max_scroll)
        points = _bounded(points, MAX_TOTAL_VALUE)
        basestats.total_value = _bounded(points + scrolled, MAX_TOTAL_VALUE)
        basestats.scrolled_value = scrolled
        basestats.save()


def posted_base_groups(post):
    return set(post.getlist(GROUP_FIELD)) & set(GROUPS)


def apply_edit_base_stats_group(char, post):
    """Stores the rows and the distribution box only when the build details page marks them as changed."""
    groups = posted_base_groups(post)
    fields = set(post.getlist('setup_base_field'))
    if fields:
        rows = {key for _name, key in STATS_NAMES
                if 'scrolled_' + key in fields or 'points_' + key in fields}
        if rows:
            store_base_stats(char, post, rows, section_whole, fields)
        if DISTRIBUTION_FIELD in fields:
            char.allow_points_distribution = posted_distribution(post)
        if any(POINT_CAP_FIELD % key in fields for _name, key in STATS_NAMES):
            store_point_caps(char, posted_point_caps(post, fields, point_caps(char)))
        return
    if TABLE_GROUP in groups:
        store_base_stats(char, post, set(post.getlist(ROW_FIELD)), section_whole)
    if DISTRIBUTION_GROUP in groups:
        char.allow_points_distribution = posted_distribution(post)
    if POINT_CAPS_GROUP in groups:
        store_point_caps(char, posted_point_caps(post))


def typed_at_creation(char, post):
    """Whether a new build takes the typed table: only when the player places the points."""
    return TABLE_GROUP in posted_base_groups(post) and not char.allow_points_distribution


def posted_distribution(post):
    """Whether the posted form asks for the points to be distributed; an unchecked box posts nothing."""
    raw = post.get(DISTRIBUTION_FIELD)
    return (raw is not None and
            str(raw).strip().lower() not in ('false', '0', 'no', 'off'))

def posted_point_caps(post, fields=None, current=None):
    """{stat key: cap} of the posted caps; an empty or unreadable one is no cap."""
    caps = dict(current or {})
    for _name, abr in STATS_NAMES:
        if fields is not None and POINT_CAP_FIELD % abr not in fields:
            continue
        caps.pop(abr, None)
        text = str(post.get(POINT_CAP_FIELD % abr, '')).strip()
        if NUMBER.fullmatch(text):
            caps[abr] = _bounded(section_whole(text), MAX_TOTAL_VALUE)
    return caps


def point_caps(char):
    """{stat key: cap} the build stores, only the readable ones."""
    options = read_char_blob(char.options, {}, 'options', char)
    stored = options.get(POINT_CAPS_OPTION) if isinstance(options, dict) else None
    if not isinstance(stored, dict):
        return {}
    keys = {abr for _name, abr in STATS_NAMES}
    return {abr: _bounded(cap, MAX_TOTAL_VALUE) for abr, cap in stored.items()
            if abr in keys and isinstance(cap, int) and not isinstance(cap, bool)}


def solver_point_caps(char):
    """The caps the solver applies: none when the player places the points."""
    return point_caps(char) if char.allow_points_distribution else {}


def store_point_caps(char, caps):
    from chardata.options import set_options
    set_options(char, {POINT_CAPS_OPTION: dict(caps)})


def _clamped_to_what_the_game_allows(stats, max_scroll):
    """Bring a scroll above the game's cap back down, without touching distributed points."""
    ajuste = dict(stats)
    for cle in [c for c in stats if c.startswith('scrolled_')]:
        parchemin = stats[cle]
        if parchemin <= max_scroll:
            continue
        abr = cle[len('scrolled_'):]
        ajuste[cle] = max_scroll
        ajuste['total_%s' % abr] = max(
            0, stats.get('total_%s' % abr, 0) - (parchemin - max_scroll))
    return ajuste


def _get_stats(char, rows=None):
    if rows is None:
        rows = base_stat_rows(char)
    stats = {}
    for _name, abr, total, scrolled in rows:
        stats['total_%s' % abr] = total
        stats['scrolled_%s' % abr] = scrolled
    return stats


def section_values(char, rows=None):
    """What the Base characteristics section shows: a scroll above the cap lowered to it, points as total minus scrolls."""
    max_scroll = max_scroll_for_version(char.game_version, char.level)
    stats = _clamped_to_what_the_game_allows(_get_stats(char, rows), max_scroll)
    values = {}
    for _name, abr in STATS_NAMES:
        scrolled = stats['scrolled_%s' % abr]
        values['scrolled_%s' % abr] = scrolled
        values['points_%s' % abr] = max(0, stats['total_%s' % abr] - scrolled)
    values[DISTRIBUTION_FIELD] = bool(char.allow_points_distribution)
    caps = point_caps(char)
    for _name, abr in STATS_NAMES:
        values[POINT_CAP_FIELD % abr] = '' if abr not in caps else str(caps[abr])
    return values


def _creation_values(game_version, level):
    full = max_scroll_for_version(game_version, level)
    values = {}
    for _name, abr in STATS_NAMES:
        values['scrolled_%s' % abr] = full
        values['points_%s' % abr] = 0
    values[DISTRIBUTION_FIELD] = True
    for _name, abr in STATS_NAMES:
        values[POINT_CAP_FIELD % abr] = ''
    return values


def section_summary(values):
    """What the folded section says: the scrolls, then who places the points."""
    scrolls = [values['scrolled_%s' % abr] for _name, abr in STATS_NAMES]
    if len(set(scrolls)) == 1:
        scrolled = gettext('%(n)s scrolled') % {'n': scrolls[0]}
    else:
        scrolled = _named(gettext('Scrolled'), ', '.join('%s %d' % (gettext(name), values['scrolled_%s' % abr])
                                                         for name, abr in STATS_NAMES))
    if values[DISTRIBUTION_FIELD]:
        points = gettext('Automatic')
        capped = ', '.join('%s %s' % (gettext(name), values[POINT_CAP_FIELD % abr])
                           for name, abr in STATS_NAMES
                           if values.get(POINT_CAP_FIELD % abr, '') != '')
        if capped:
            points = '%s (%s)' % (points, _named(gettext('Maximum from points'), capped))
    else:
        points = ', '.join('%s %d' % (gettext(name), values['points_%s' % abr])
                           for name, abr in STATS_NAMES
                           if values['points_%s' % abr] > 0) or gettext('None')
    return '%s \u00b7 %s' % (scrolled, _named(gettext('Characteristic points'), points))


def _named(name, value):
    return gettext('%(name)s: %(value)s') % {'name': name, 'value': value}


def _scroll_caps(game_version):
    ladder = []
    for level in range(1, HIGHEST_LEVEL + 1):
        cap = max_scroll_for_version(game_version, level)
        if not ladder or ladder[-1][1] != cap:
            ladder.append([level, cap])
    return ladder


def section_state(char, rows=None):
    """The section values and summary the build details page replays on Discard and after a save."""
    values = section_values(char, rows)
    return {'values': values, 'summary': section_summary(values)}


def base_stats_section(char, game_version, edit, state=None):
    """The Base characteristics section: the stored table when editing, the creation scrolls otherwise."""
    from chardata.wizard_view import HUNDRED
    if edit and state is None:
        state = section_state(char)
    values = state['values'].copy() if edit else _creation_values(game_version, char.level)
    classes = filter_classes_for_version(CHARACTER_CLASSES, game_version)
    data = {'values': values,
            'caps': {char_class: get_soft_caps_for(game_version, char_class) for char_class in classes},
            'default_caps': get_soft_caps_for(game_version, None),
            'push': scrolls_push_cost_curve(game_version),
            'scroll_caps': _scroll_caps(game_version),
            'hundred': HUNDRED,
            'total': MAX_TOTAL_VALUE,
            'per_level': POINTS_PER_LEVEL}
    return {'edit': edit,
            'summary': state['summary'] if edit else '',
            'max_scroll': max_scroll_for_version(game_version, char.level),
            'hundred': max_scroll_for_version(game_version, char.level) > HUNDRED,
            'stats': STATS_NAMES,
            'data': data}
