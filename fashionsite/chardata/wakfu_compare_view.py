# Copyright (C) 2026 The Dofus Fashionista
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

"""Two to four Wakfu builds side by side, with the totals their result pages show."""

from django.core.exceptions import PermissionDenied
from django.http import Http404

from chardata import wakfu_builds, wakfu_enchant, wakfu_solution, wakfu_solution_page
from chardata import wakfu_encyclopedia_data as data
from chardata.build_name import display_name
from chardata.compare_sets_view import (_generate_share_compare_link, _process_parameters)
from chardata.solution_view import generate_link
from chardata.util import (char_belongs_to_user, get_char_possibly_encoded_or_raise,
                           set_response, version_reverse)
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_slots import SOLVED_SLOTS


def _build(request, asked, language):
    char = get_char_possibly_encoded_or_raise(request, asked)
    stored = wakfu_solution.read(char) if wakfu_builds.is_wakfu(char) else None
    if stored is None:
        raise Http404
    structure = get_structure(data.GAME_VERSION)
    page = wakfu_solution_page.build(
        structure, wakfu_enchant.edited_solution(structure, char, stored), language,
        include_turn=False)
    is_guest = not char_belongs_to_user(request, char)
    own = version_reverse(request, 'solution', char.id)
    return dict(
        page, id=char.id, asked=asked, link_shared=char.link_shared,
        name=char.char_name or display_name(char),
        link=generate_link(request, char) if is_guest else own,
        page_url=wakfu_builds.shared_page(char) if is_guest else own,
        worn={one['key']: one for one in page['slots']},
        stats={row['key']: row for group in page['stat_groups'] for row in group['rows']})


def _difference(cells, column):
    """The second build minus the first, None unless two are compared."""
    if len(cells) != 2:
        return None
    first, second = (one[column] if one else 0 for one in cells)
    return wakfu_solution_page._whole(round(second - first, 1))


def _stat_groups(builds):
    groups = []
    for index, group in enumerate(builds[0]['stat_groups']):
        rows = {}
        for build in builds:
            for row in build['stat_groups'][index]['rows']:
                rows.setdefault(row['key'], row)
        out = []
        for key, row in rows.items():
            cells = [build['stats'].get(key) for build in builds]
            out.append({'name': row['name'], 'is_game': row['is_game'], 'cells': cells,
                        'sheet_difference': _difference(cells, 'sheet'),
                        'fight_difference': _difference(cells, 'fight')})
        groups.append({'name': group['name'], 'rows': out})
    return groups


def compare_sets(request, sets_params):
    language = get_supported_language()
    builds = []
    for asked in _process_parameters(sets_params):
        try:
            builds.append(_build(request, asked, language))
        except (Http404, PermissionDenied):
            continue
    if len(builds) < 2:
        raise Http404
    idents = [one['id'] for one in builds]
    return set_response(request, 'chardata/wakfu/compare.html', {
        'request': request, 'char_id': 0, 'noindex': True,
        'builds': builds, 'has_difference': len(builds) == 2,
        'slot_rows': [{'name': builds[0]['worn'][position]['name'],
                       'cells': [one['worn'][position] for one in builds]}
                      for position in SOLVED_SLOTS],
        'stat_groups': _stat_groups(builds),
        'share_url': (_generate_share_compare_link(request, idents)
                      if all(one['link_shared'] for one in builds) else ''),
        'sets_params': '/'.join(one['asked'] for one in builds),
        'game_text_lang': wakfu_solution_page.text_language(language),
    })
