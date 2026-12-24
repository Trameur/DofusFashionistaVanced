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


def builds_just_deleted(request):
    """The builds of this version this visitor deleted within the undo window."""
    kept = request.session.get(SESSION_KEY)
    if not kept or time.time() - kept['at'] > UNDO_WINDOW:
        return []
    game_version = getattr(request, 'game_version', 'dofus3')
    if request.user.is_anonymous and get_anon_char_id(request, game_version) is not None:
        return []
    return list(Char.objects.filter(pk__in=kept['ids'], deleted=True, owner_id=request.user.pk,
                                    game_version=game_version).order_by('pk'))
