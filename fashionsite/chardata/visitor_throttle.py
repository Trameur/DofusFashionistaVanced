# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Rate limits by address and by session, with a CSRF cookie fallback."""
import hashlib

from django.conf import settings

from chardata.rate_limit import hits, note_hit


def _visitor(request):
    session = getattr(request, 'session', None)
    token = (getattr(session, 'session_key', None)
             or request.COOKIES.get(settings.CSRF_COOKIE_NAME))
    if not token:
        return None
    return hashlib.sha256(token.encode('utf-8')).hexdigest()[:24]


def _keys(request, name, per_session, per_address):
    from chardata.fashionista_build_view import _caller
    keys = [('%s-address:%s' % (name, _caller(request)), per_address)]
    if name == 'import-post-account':
        keys.append(('%s:%s' % (name, request.user.pk), per_session))
        return keys
    visitor = _visitor(request)
    if visitor:
        keys.append(('%s-session:%s' % (name, visitor), per_session))
    return keys


def reached(request, name, window, per_session, per_address):
    return any(hits(key, window) >= ceiling
               for key, ceiling in _keys(request, name, per_session, per_address))


def note(request, name, window, per_session, per_address):
    session = getattr(request, 'session', None)
    if session is not None and session.session_key is None and session.modified:
        session.save()
    for key, _ceiling in _keys(request, name, per_session, per_address):
        note_hit(key, window)
