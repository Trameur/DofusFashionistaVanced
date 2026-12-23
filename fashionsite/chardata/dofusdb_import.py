# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Read a public DofusDB build from its link; only the fields in FIELDS are asked for."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from django.core.cache import cache

from chardata.dofusbook_import import (
    BodyTooLarge, ImportError_, TIMEOUT, _host_and_path, _open_allowlisted,
    read_class, read_exos)

# Their host to our game version
HOSTS = {
    'dofusdb.fr': 'dofus3',
    'www.dofusdb.fr': 'dofus3',
    'beta.dofusdb.fr': 'beta',
}

# Each side keeps its own builds
API_HOSTS = {'dofus3': 'api.dofusdb.fr', 'beta': 'api.beta.dofusdb.fr'}
VERSIONS_WITHOUT_A_SITE = frozenset({'dofus2', 'retro', 'retrobeta', 'touch', 'touchbeta'})

USER_AGENT = 'DofusFashionista build import (+https://dofusfashionista.gg)'

CACHE_SECONDS = 300

# Their answer can also hold the account behind the build: never asked for
FIELDS = ('name', 'level', 'breed', 'items', 'base', 'parchment', 'exo', 'shared')

_BUILD_PAGE = re.compile(r'^(?:/[a-z]{2})?/tools/stuff(?:/([^/]*))?/?$')
_BUILD_ID = re.compile(r'[0-9a-fA-F]{24}')

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')

STATS = (
    ('vitality', 'Vitality'), ('wisdom', 'Wisdom'), ('strength', 'Strength'),
    ('intelligence', 'Intelligence'), ('chance', 'Chance'),
    ('agility', 'Agility'),
)

# The client's characteristic ids to the codes of dofusbook_import.FM_CODES
EXO_CODES = {
    1: 'pa', 10: 'fo', 11: 'vi', 12: 'sa', 13: 'ch', 14: 'ag', 15: 'in',
    16: 'dmg', 18: 'cc', 19: 'po', 23: 'pm', 25: 'pu', 26: 'ic', 27: 'epa',
    28: 'epm', 33: 'rtp', 34: 'rfp', 35: 'rep', 36: 'rap', 37: 'rnp',
    39: 'ec', 40: 'pd', 44: 'ii', 48: 'pp', 49: 'so', 50: 'rv', 54: 'rt',
    55: 'rf', 56: 're', 57: 'ra', 58: 'rn', 69: 'pip', 70: 'pi', 78: 'fu',
    79: 'ta', 82: 'rpa', 83: 'rpm', 84: 'dp', 85: 'rp', 86: 'dc', 87: 'rc',
    88: 'dtf', 89: 'dff', 90: 'def', 91: 'daf', 92: 'dnf', 120: 'dd',
    121: 'rd', 122: 'dw', 123: 'ds', 124: 'rm', 125: 'dm', 142: 'rw',
}


def _build_page(url):
    """What follows /tools/stuff/ in a link on their site, or None when it is another page."""
    host, path = _host_and_path(url)
    if host not in HOSTS:
        return None
    found = _BUILD_PAGE.match(path.partition('?')[0].partition('#')[0])
    return (found.group(1) or '') if found else None


def is_build_page(url):
    return _build_page(url) is not None


def parse_link(url):
    """The 24-character build id of a DofusDB link, lowercase, or None."""
    build_id = _build_page(url)
    if build_id is None or not _BUILD_ID.fullmatch(build_id):
        return None
    return build_id.lower()


def _whole(value):
    """value as an int, or None when it is not a whole number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if value == value // 1 else None


def _stats(theirs):
    """{our stat: value} with every stat they state, zeros included."""
    if not isinstance(theirs, dict):
        return {}
    read = {ours: _whole(theirs.get(key)) for key, ours in STATS}
    return {ours: value for ours, value in read.items()
            if value is not None and value >= 0}


def _pieces(items):
    """[(slot, item id, {language: name})] over their slots, rings and dofus being lists."""
    pieces = []
    for slot, held in (items.items() if isinstance(items, dict) else ()):
        for item in (held if isinstance(held, list) else [held]):
            # Stored as a bare id, sent as the whole item
            item = item if isinstance(item, dict) else {'id': item}
            item_id = _whole(item.get('id'))
            if item_id is None:
                continue
            names = item.get('name')
            names = names if isinstance(names, dict) else {}
            pieces.append((str(slot)[:20], item_id, {
                language: names[language][:100] for language in LANGUAGES
                if isinstance(names.get(language), str)}))
    return pieces


def _exo_lines(exo):
    """{characteristic id: total} over their build-wide exo lines."""
    lines = {}
    for line in (exo if isinstance(exo, list) else ()):
        if not isinstance(line, dict):
            continue
        stat, value = _whole(line.get('stat')), _whole(line.get('value'))
        if stat is not None and value:
            lines[stat] = lines.get(stat, 0) + value
    return lines


def _kept(answer):
    """The parts of their answer an import uses, and nothing else."""
    name, breed = answer.get('name'), answer.get('breed')
    return {
        'name': name.strip()[:50] if isinstance(name, str) else '',
        'level': _whole(answer.get('level')),
        'breed': _whole(breed.get('id') if isinstance(breed, dict) else breed),
        'pieces': _pieces(answer.get('items')),
        'points': _stats(answer.get('base')),
        'scrolls': _stats(answer.get('parchment')),
        'exos': _exo_lines(answer.get('exo')),
        'public': answer.get('shared') in (None, 'public'),
    }


def _json_object(body):
    try:
        answer = json.loads(body)
    except ValueError:
        return None
    return answer if isinstance(answer, dict) else None


def fetch_build(build_id, opener=None, game_version='dofus3'):
    """What we keep of one build, from the cache when it was read moments ago."""
    if not _BUILD_ID.fullmatch(build_id):
        raise ImportError_('bad_link')
    api_host = API_HOSTS[game_version]
    key = 'dofusdb-build-%s-%s' % (game_version, build_id)
    kept = cache.get(key)
    if kept is not None:
        return kept
    request = urllib.request.Request(
        'https://%s/stuffs/%s?%s' % (api_host, build_id, urllib.parse.urlencode(
            [('$select[]', field) for field in FIELDS], safe='$[]')),
        headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    try:
        body = _open_allowlisted(request, (api_host,), opener, TIMEOUT)
    except urllib.error.HTTPError as error:
        raise ImportError_('not_shared' if error.code == 404
                           else 'private_build' if error.code == 401
                           else 'unreachable' if error.code >= 500 else 'refused')
    except BodyTooLarge:
        raise ImportError_('unreadable')
    except Exception:
        raise ImportError_('unreachable')
    answer = _json_object(body)
    if answer is None or not isinstance(answer.get('items'), dict):
        raise ImportError_('unreadable')
    kept = _kept(answer)
    cache.set(key, kept, CACHE_SECONDS)
    return kept


def read_build(url, opener=None):
    """The same shape as dofusbook_import.read_build; their builds state no sex and no roll."""
    from fashionistapulp.exo_options import exo_per_item
    from fashionistapulp.structure import get_structure
    from fashionistapulp.translation import get_supported_language
    build_id = parse_link(url)
    if build_id is None:
        raise ImportError_('bad_link' if is_build_page(url) else 'not_a_link')
    host = _host_and_path(url)[0]
    game_version = HOSTS[host]
    kept = fetch_build(build_id, opener=opener, game_version=game_version)
    if not kept['public']:
        raise ImportError_('private_build')
    if not kept['pieces']:
        raise ImportError_('empty')

    structure = get_structure(game_version)
    language = get_supported_language()
    item_ids, missing, unknown_ids = [], [], []
    for slot, ankama_id, names in kept['pieces']:
        item = structure.items_dict_ankama.get(ankama_id)
        if item is None:
            missing.append(names.get(language) or names.get('en')
                           or '#%d (%s)' % (ankama_id, slot))
            unknown_ids.append(ankama_id)
        else:
            item_ids.append(item.id)
    if not item_ids:
        raise ImportError_('wrong_version')

    build_wide = {EXO_CODES.get(stat, '#%d' % stat): value
                  for stat, value in kept['exos'].items()}
    exo_options, left_over = read_exos({}, build_wide, game_version)
    if not exo_per_item(game_version):
        # An exo option is worth one point: the rest is said, not dropped
        for code in ('pa', 'pm', 'po'):
            if build_wide.get(code, 0) > 1:
                left_over[code] = build_wide[code] - 1

    char_class = read_class({'allowed_classes': [kept['breed']]}, game_version)
    level = kept['level']
    build = {
        'game_version': game_version,
        'source_host': host,
        'build_id': build_id,
        'name': kept['name'],
        'level': level if level is not None and 1 <= level <= 200 else None,
        'item_ids': item_ids,
        'missing': missing,
        'missing_ankama_ids': unknown_ids,
        'base_points': {stat: value for stat, value in kept['points'].items() if value},
        'base_scrolled': {stat: value for stat, value in kept['scrolls'].items() if value},
        'base_stats_complete': (len(kept['points']) == len(STATS)
                                and len(kept['scrolls']) == len(STATS)),
        'fm_global': left_over,
        'exo_options': exo_options,
        'class_is_unknown': char_class is None,
    }
    if char_class is not None:
        build['char_class'] = char_class
    return build
