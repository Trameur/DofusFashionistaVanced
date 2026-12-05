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

from chardata.models import CharBaseStats
from chardata.util import set_response, safe_int, get_char_or_raise, HttpResponseJson, version_reverse
from chardata.version_compat import filter_classes_for_version

from fashionistapulp.dofus_constants import (CHARACTER_CLASSES, get_soft_caps_for, STATS_NAMES,
                                             max_scroll_for_version,
                                             scrolls_push_cost_curve)

import json
import re
from decimal import Decimal, ROUND_FLOOR

from chardata.themes import get_theme

MAX_TOTAL_VALUE = 3000
# fashion_action gives 5 points a level above the first
POINTS_PER_LEVEL = 5
HIGHEST_LEVEL = 230
GROUP_FIELD = 'setup_base_stats'
TABLE_GROUP = 'table'
DISTRIBUTION_GROUP = 'distribution'
GROUPS = (TABLE_GROUP, DISTRIBUTION_GROUP)
ROW_FIELD = 'setup_base_stats_row'
NUMBER = re.compile(r'[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)')
DISTRIBUTION_FIELD = 'choose_stats'


def _bounded(value, ceiling):
    """Clamp to 0..ceiling."""
    return max(0, min(value, ceiling))


def setup_base_stats(request, char_id=0):
    return _page(request, char_id, False)

@require_POST
def save_char(request, char_id):
    char = _post(request, char_id)
    stats = _get_stats(char)
    stats['distrib'] = char.allow_points_distribution
    return HttpResponseJson(json.dumps(stats))

def init_base_stats(request, char_id):
    return _page(request, char_id, True)

@require_POST
def init_base_stats_post(request, char_id):
    char = _post(request, char_id)
    return HttpResponseRedirect(version_reverse(request, 'wizard', char.id))

def _page(request, char_id, is_new_char):
    char = get_char_or_raise(request, char_id)

    max_scroll = max_scroll_for_version(char.game_version, char.level)
    stats = _clamped_to_what_the_game_allows(_get_stats(char), max_scroll)
    stats['distrib'] = char.allow_points_distribution

    soft_caps = get_soft_caps_for(char.game_version, char.char_class)
    lower_soft_caps = {}
    for stat, lis in soft_caps.items():
        new_list = []
        for entry in lis:
            if entry is not None:
                new_list.append(entry + 1)
            else:
                new_list.append(None)
        lower_soft_caps[stat] = new_list

    # Cost tiers 1:2 to 5:1; a tier exists when a stat has a threshold there
    show_tiers = [any((caps[n] is None) or (caps[n] and caps[n] > 0)
                      for caps in soft_caps.values())
                  for n in range(6)]
    last_tier = max((n for n in range(6) if show_tiers[n]), default=1)

    return set_response(request,
                        'chardata/chardata.html',
                        {'char_id': char_id,
                         'is_new_char': json.dumps(is_new_char),
                         'stats_json': json.dumps(stats),
                         'advanced': True,
                         'soft_caps': soft_caps,
                         'lower_soft_caps': lower_soft_caps,
                         'show_tiers': show_tiers,
                         'last_tier': last_tier,
                         'scrolls_push_curve': scrolls_push_cost_curve(char.game_version),
                         'max_scroll': max_scroll,
                         'theme': get_theme(request)},
                        char)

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


def store_base_stats(char, post, rows=None, whole=_whole):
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
        scrolled = _bounded(whole(post.get('scrolled_%s' % abr, 0)), max_scroll)
        points = _bounded(whole(post.get('points_%s' % abr, 0)), MAX_TOTAL_VALUE)
        basestats.total_value = _bounded(points + scrolled, MAX_TOTAL_VALUE)
        basestats.scrolled_value = scrolled
        basestats.save()


def posted_base_groups(post):
    return set(post.getlist(GROUP_FIELD)) & set(GROUPS)


def apply_edit_base_stats_group(char, post):
    """Stores the rows and the distribution box only when the build details page marks them as changed."""
    groups = posted_base_groups(post)
    if TABLE_GROUP in groups:
        store_base_stats(char, post, set(post.getlist(ROW_FIELD)), section_whole)
    if DISTRIBUTION_GROUP in groups:
        char.allow_points_distribution = posted_distribution(post)


def typed_at_creation(char, post):
    """Whether a new build takes the typed table: only when the player places the points."""
    return TABLE_GROUP in posted_base_groups(post) and not char.allow_points_distribution


def posted_distribution(post):
    """Whether the posted form asks for the points to be distributed; an unchecked box posts nothing."""
    raw = post.get(DISTRIBUTION_FIELD)
    return (raw is not None and
            str(raw).strip().lower() not in ('false', '0', 'no', 'off'))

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


def _get_stats(char):
    stats = {}
    for element_name, abr in STATS_NAMES:
        basestats_list = CharBaseStats.objects.filter(char=char, stat=element_name)
        if len(basestats_list) == 0:
            stats['total_%s' % abr] = 0
            stats['scrolled_%s' % abr] = 0
        else:
            basestats = basestats_list[0]
            stats['total_%s' % abr] = basestats.total_value
            stats['scrolled_%s' % abr] = basestats.scrolled_value       
    return stats


def section_values(char):
    """What the Base characteristics section shows: a scroll above the cap lowered to it, points as total minus scrolls."""
    max_scroll = max_scroll_for_version(char.game_version, char.level)
    stats = _clamped_to_what_the_game_allows(_get_stats(char), max_scroll)
    values = {}
    for _name, abr in STATS_NAMES:
        scrolled = stats['scrolled_%s' % abr]
        values['scrolled_%s' % abr] = scrolled
        values['points_%s' % abr] = max(0, stats['total_%s' % abr] - scrolled)
    values[DISTRIBUTION_FIELD] = bool(char.allow_points_distribution)
    return values


def _creation_values(game_version, level):
    full = max_scroll_for_version(game_version, level)
    values = {}
    for _name, abr in STATS_NAMES:
        values['scrolled_%s' % abr] = full
        values['points_%s' % abr] = 0
    values[DISTRIBUTION_FIELD] = True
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


def section_state(char):
    """The section values and summary the build details page replays on Discard and after a save."""
    values = section_values(char)
    return {'values': values, 'summary': section_summary(values)}


def base_stats_section(char, game_version, edit):
    """The Base characteristics section: the stored table when editing, the creation scrolls otherwise."""
    from chardata.wizard_view import HUNDRED
    values = section_values(char) if edit else _creation_values(game_version, char.level)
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
            'summary': section_summary(values) if edit else '',
            'max_scroll': max_scroll_for_version(game_version, char.level),
            'hundred': max_scroll_for_version(game_version) > HUNDRED,
            'data': data}
