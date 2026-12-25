# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The builds a visitor has just deleted, kept in the session so they can bring them back."""
import time

from chardata.anon_projects import get_anon_char_id
from chardata.models import Char

SESSION_KEY = 'builds_just_deleted'
UNDO_WINDOW = 10 * 60


def remember_deleted(request, char_ids):
    request.session[SESSION_KEY] = {'ids': list(char_ids), 'at': time.time()}


def forget_deleted(request):
    request.session.pop(SESSION_KEY, None)


def _ids_in_the_window(request):
    kept = request.session.get(SESSION_KEY)
    if not kept or time.time() - kept['at'] > UNDO_WINDOW:
        return []
    return kept['ids']


def claim_deleted(request):
    """Gives an account the builds its visitor deleted before signing in, still deleted, so that undoing works on."""
    Char.objects.filter(pk__in=_ids_in_the_window(request), deleted=True, owner=None).update(owner=request.user)


def builds_just_deleted(request):
    """The builds of this version this visitor deleted within the undo window."""
    ids = _ids_in_the_window(request)
    if not ids:
        return []
    game_version = getattr(request, 'game_version', 'dofus3')
    if request.user.is_anonymous and get_anon_char_id(request, game_version) is not None:
        return []
    return list(Char.objects.filter(pk__in=ids, deleted=True, owner_id=request.user.pk,
                                    game_version=game_version).order_by('pk'))
