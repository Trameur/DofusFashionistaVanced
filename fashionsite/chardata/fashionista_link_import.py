# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Our own links pasted into the import: share links, spells pages, the API export, solution pages, sent builds."""

import json
import re
import urllib.parse

from django.conf import settings

from chardata import fashionista_build
from chardata.dofusbook_import import ImportError_
from chardata.url_language import SITE_URL
from fashionistapulp.game_versions import GAME_VERSIONS, version_keys

SITE = 'dofusfashionista.gg'

HOSTS = frozenset(host for host in (SITE, 'www.' + SITE,
                                    urllib.parse.urlsplit(SITE_URL).hostname)
                   if host)

_SCHEME = re.compile(r'^[a-z][a-z0-9+.-]*://', re.I)

_BUILD_ID = re.compile(r'[0-9]{1,18}')

_SHARED_PAGES = ('s', 'spells_linked')

_ENCODED_ID_PAGES = ('best_combo_linked', 'best_defense_linked', 'duplicatesomeonesproject')

# Pages whose next segment is the build's own id; the solution page's privacy holds
_BUILD_ID_PAGES = frozenset((
    'solution', 'spells', 'best_combo', 'best_defense', 'project', 'setup', 'stats',
    'min_stats', 'options', 'inclusions', 'exclusions', 'wizard', 'fashion',
    'tailoring', 'infeasible', 'loadproject', 'longsearch'))


def _prefixes():
    return ({code for code, _name in settings.LANGUAGES}
            | {GAME_VERSIONS[key].prefix for key in GAME_VERSIONS if GAME_VERSIONS[key].prefix})


def _split(url):
    url = (url or '').strip()
    if not _SCHEME.match(url):
        url = 'https://' + url
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or '').rstrip('.').lower()
    except ValueError:
        return None, ''
    return parts, host


def parse_link(url):
    """('shared', code), ('solution', id), ('data', data) or ('home',) for a link to our site, None for any other."""
    parts, host = _split(url)
    if parts is None or host not in HOSTS:
        return None
    segments = [urllib.parse.unquote(s) for s in parts.path.split('/') if s]
    prefixes = _prefixes()
    for _prefix in range(2):
        if segments and segments[0] in prefixes:
            segments.pop(0)
    if len(segments) >= 2 and segments[0] in _SHARED_PAGES:
        return ('shared', segments[-1])
    if len(segments) >= 4 and segments[:3] == ['api', 'v1', 'shared-builds']:
        return ('shared', segments[3])
    if len(segments) >= 2 and segments[0] in _ENCODED_ID_PAGES:
        return ('shared', segments[1])
    if len(segments) >= 2 and segments[0] in _BUILD_ID_PAGES and _BUILD_ID.fullmatch(segments[1]):
        return ('solution', int(segments[1]))
    if (len(segments) >= 3 and segments[0] == 'export'
            and segments[1] in ('fashionista', 'dofusbook') and _BUILD_ID.fullmatch(segments[2])):
        return ('solution', int(segments[2]))
    if segments[:2] == ['import', 'build']:
        data = urllib.parse.parse_qs(parts.query).get('data')
        if data and data[0].strip():
            return ('data', data[0])
    return ('home',)


def is_build_link(url):
    """Whether the link is one of ours that carries a build."""
    kind = parse_link(url)
    return kind is not None and kind[0] != 'home'


def _char(kind, request, versions=None):
    from chardata.encoded_char_id import decode_char_id
    from chardata.models import Char
    from chardata.util import char_belongs_to_user
    if kind[0] == 'shared':
        char_id = decode_char_id(kind[1])
    else:
        char_id = kind[1]
    char = (Char.objects.filter(id=char_id, deleted=False).first()
            if char_id is not None else None)
    if char is None or char.game_version not in (versions or version_keys()):
        raise ImportError_('not_found')
    if char.link_shared or char_belongs_to_user(request, char):
        return char
    raise ImportError_('private_build' if kind[0] == 'solution' else 'not_found')


def read(url, request, language='en'):
    """The build behind one of our links, shaped like the other readers' builds; raises ImportError_."""
    kind = parse_link(url)
    if kind is None or kind[0] == 'home':
        raise ImportError_('not_a_link')
    if kind[0] == 'data':
        try:
            text = fashionista_build.decode_link_data(kind[1])
        except fashionista_build.FormatError:
            raise ImportError_('bad_link')
        return fashionista_build.read_build(text, language)
    char = _char(kind, request)
    payload = fashionista_build.export_build(char)
    if payload is None:
        raise ImportError_('empty')
    try:
        build = fashionista_build.read_build(json.dumps(payload), language)
    except fashionista_build.FormatError:
        raise ImportError_('unreadable')
    build['sent'] = False
    build['private'] = not char.link_shared
    return build
