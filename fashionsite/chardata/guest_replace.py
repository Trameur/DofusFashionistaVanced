# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Ask a guest before a new build takes the place of the one they hold."""

from chardata.anon_projects import get_anon_char_id
from chardata.models import Char
from chardata.readable_versions import native_name
from chardata.util import set_response
from chardata.version_copy import version_path

FIELD = 'replace_guest_build'
_NOT_CARRIED = (FIELD, 'csrfmiddlewaretoken')


def guest_replace_asked(request, game_version):
    """The page asking whether to replace the guest's build, or None when nothing is in the way."""
    if not request.user.is_anonymous:
        return None
    held_id = get_anon_char_id(request, game_version)
    if held_id is None or request.POST.get(FIELD) == str(held_id):
        return None
    held = Char.objects.filter(pk=held_id, deleted=False).only('name').first()
    if held is None:
        return None
    return set_response(request, 'chardata/guest_replace.html', {
        'noindex': True,
        'version_name': native_name(game_version),
        'held_name': held.name,
        'held_url': version_path(game_version, 'load_a_project', held_id),
        'held_id': str(held_id),
        'field': FIELD,
        'action': request.get_full_path(),
        'posted': [(name, value) for name, values in request.POST.lists()
                   if name not in _NOT_CARRIED for value in values],
    })
