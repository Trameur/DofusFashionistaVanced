# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Logs what the content security policy would have blocked."""

import json
import logging
import re

from django.core.cache import cache
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from chardata.middleware import normalise_path
from chardata.url_language import strip_language_prefix
from fashionistapulp.game_versions import DEFAULT_VERSION, version_keys

logger = logging.getLogger(__name__)

# A browser report is a few hundred bytes
MAX_CORPS = 8192

# Log lines per minute for one violation
MAX_PAR_MINUTE = 5

# Log lines per minute for all of them
MAX_LINES_PER_MINUTE = 20
_LINES = 'csp:lines'

# Length of the counting window
FENETRE = 60


_CONTROL_CHARACTERS = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]')


def _clean_text(value, limit):
    """The field when it is a string, without control characters, cut short."""
    if not isinstance(value, str):
        return ''
    return _CONTROL_CHARACTERS.sub('', value)[:limit]


def _resume(rapport):
    """(directive, blocked origin, page path), truncated."""
    directive = (_clean_text(rapport.get('effective-directive'), 60)
                 or _clean_text(rapport.get('violated-directive'), 60))
    bloquee = _clean_text(rapport.get('blocked-uri'), 200)
    page = _clean_text(rapport.get('document-uri'), 2000)
    # Path only: the query string may carry what the reader searched
    if '://' in page:
        reste = page.split('://', 1)[1]
        page = '/' + reste.split('/', 1)[1] if '/' in reste else '/'
    page = page.split('?')[0][:120]
    return directive, bloquee, page


def _without_names(page):
    """The path as the page counts keep it, without the names and links of accounts."""
    first = strip_language_prefix(page).lstrip('/').split('/', 1)[0]
    return normalise_path(page, first if first in version_keys() else DEFAULT_VERSION)


def _may_be_logged(key):
    try:
        if cache.get(_LINES, 0) >= MAX_LINES_PER_MINUTE:
            return False
        seen = cache.get_or_set(key, 0, FENETRE)
        cache.set(key, seen + 1, FENETRE)
        if seen >= MAX_PAR_MINUTE:
            return False
        cache.add(_LINES, 0, FENETRE)
        cache.incr(_LINES)
    except Exception:
        return False
    return True


@csrf_exempt
@require_POST
def csp_report(request):
    """The browser posts here what the policy would have refused."""
    corps = request.body[:MAX_CORPS + 1]
    if len(corps) > MAX_CORPS:
        return HttpResponseBadRequest('too large')
    try:
        charge = json.loads(corps.decode('utf-8'))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return HttpResponseBadRequest('unreadable')

    rapport = charge.get('csp-report') if isinstance(charge, dict) else None
    if not isinstance(rapport, dict):
        return HttpResponseBadRequest('not a report')

    directive, bloquee, page = _resume(rapport)
    if not directive and not bloquee:
        return HttpResponseBadRequest('empty report')

    if _may_be_logged('csp:%s:%s' % (directive, bloquee)):
        logger.warning('csp would have blocked %s on %s (page %s)',
                       bloquee or '(inline)', directive or '(unknown)', _without_names(page))

    # 204: the browser expects nothing
    return HttpResponse(status=204)
