# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The builds a visitor has just deleted, kept in the session so they can bring them back."""
import secrets
import time

from chardata.anon_projects import get_anon_char_id
from chardata.models import Char

SESSION_KEY = 'builds_just_deleted'
RESTORED_KEY = 'builds_just_restored'
UNDO_WINDOW = 10 * 60


def remember_deleted(request, char_ids):
    pending = [entry for entry in deletion_batches(request) if entry.get('blocked') or entry.get('made_room')]
    version = getattr(request, 'game_version', 'dofus3')
    made_room = (any(entry.get('blocked') == version for entry in pending)
                 and not any(entry.get('made_room') for entry in pending))
    request.session[SESSION_KEY] = {'ids': list(char_ids), 'at': time.time(),
                                    'batch': secrets.token_hex(16), 'made_room': made_room,
                                    'pending': pending}


def deletion_batches(request):
    kept = request.session.get(SESSION_KEY)
    if not kept:
        return []
    if 'batch' not in kept:
        kept = dict(kept, batch=secrets.token_hex(16))
        request.session[SESSION_KEY] = kept
    latest = dict(kept)
    pending = latest.pop('pending', [])
    now = time.time()
    return [entry for entry in [latest, *pending] if now - entry['at'] <= UNDO_WINDOW]


def forget_deleted(request, batch, remaining=()):
    kept = []
    for entry in deletion_batches(request):
        if entry['batch'] != batch:
            kept.append(entry)
        elif remaining:
            kept.append(dict(entry, ids=[char.pk for char in remaining],
                             blocked=remaining[0].game_version))
    if kept:
        request.session[SESSION_KEY] = dict(kept[0], pending=kept[1:])
    else:
        request.session.pop(SESSION_KEY, None)


def remember_restored(request, batch, builds):
    request.session[RESTORED_KEY] = {'batch': batch, 'at': time.time(),
                                     'ids': [char.pk for char in builds]}


def already_restored(request, batch, entry=None):
    """Whether another press on this undo form has just brought its builds back."""
    entry = entry or request.session.get(RESTORED_KEY)
    if not entry or entry['batch'] != batch or time.time() - entry['at'] > UNDO_WINDOW:
        return False
    states = Char.objects.filter(pk__in=entry['ids'], owner_id=request.user.pk,
                                 game_version=getattr(request, 'game_version', 'dofus3'))
    return set(states.values_list('deleted', flat=True)) == {False}


def claim_deleted(request, user):
    """Gives an account the builds its visitor deleted before signing in, still deleted, so that undoing works on."""
    ids = [pk for entry in deletion_batches(request) for pk in entry['ids']]
    Char.objects.filter(pk__in=ids, deleted=True, owner=None).update(owner=user)


def builds_just_deleted(request, entry):
    """The builds of this version this visitor deleted within the undo window."""
    game_version = getattr(request, 'game_version', 'dofus3')
    if request.user.is_anonymous and get_anon_char_id(request, game_version) is not None:
        return []
    return list(Char.objects.filter(pk__in=entry['ids'], deleted=True, owner_id=request.user.pk,
                                    game_version=game_version).order_by('pk'))
