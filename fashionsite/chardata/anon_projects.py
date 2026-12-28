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

"""One project per game version for a signed-out visitor."""

from django.contrib import auth

SESSION_KEY = 'char_ids'
LEGACY_SESSION_KEY = 'char_id'


def _char_version(char_id):
    from chardata.models import Char
    char = Char.objects.filter(pk=char_id).only('game_version').first()
    return char.game_version if char is not None else None


def get_anon_char_ids(request):
    """Return a map from game version to character ID, migrating the legacy session key."""
    ids = request.session.get(SESSION_KEY)
    if not isinstance(ids, dict):
        ids = {}
    legacy_id = request.session.get(LEGACY_SESSION_KEY)
    if legacy_id is not None:
        memo = getattr(request, '_anon_legacy_version', None)
        if memo is None or memo[0] != legacy_id:
            memo = request._anon_legacy_version = (legacy_id, _char_version(legacy_id))
        version = memo[1]
        if version is not None and version not in ids:
            ids[version] = legacy_id
            request.session[SESSION_KEY] = ids
            request.session.modified = True
    return ids


def get_anon_char_id(request, game_version):
    return get_anon_char_ids(request).get(game_version)


def owns_anon_char(request, char_id):
    try:
        char_id = int(char_id)
    except (TypeError, ValueError):
        return False
    return char_id in set(get_anon_char_ids(request).values())


def forget_missing_account(request):
    """Clears what a deleted account left in the session: the next sign-in would drop the guest's builds with it."""
    from django.contrib.auth.models import User
    from chardata.just_deleted import SESSION_KEY as deleted_builds
    if (auth.SESSION_KEY in request.session and request.user.is_anonymous
            and not User.objects.filter(pk=request.session[auth.SESSION_KEY]).exists()):
        for key in (auth.SESSION_KEY, auth.BACKEND_SESSION_KEY, auth.HASH_SESSION_KEY, deleted_builds):
            request.session.pop(key, None)


def remember_anon_char(request, char):
    forget_missing_account(request)
    ids = dict(get_anon_char_ids(request))
    ids[char.game_version] = char.pk
    request.session[SESSION_KEY] = ids
    # Legacy readers expect the last project created.
    request.session[LEGACY_SESSION_KEY] = char.pk
    request.session.modified = True


def claim_guest_builds(request, user):
    """Gives an account the builds its visitor made or just deleted before signing in, even at the cap: they would be lost."""
    from django.utils import timezone
    from chardata.just_deleted import claim_deleted
    from chardata.models import Char
    Char.objects.filter(pk__in=list(get_anon_char_ids(request).values()), owner=None,
                        deleted=False).update(owner=user, modified_time=timezone.now())
    claim_deleted(request, user)
    forget_anon_char(request)


def forget_anon_char(request, char_id=None):
    """Drop all projects if no ID is given."""
    ids = dict(get_anon_char_ids(request))
    if char_id is None:
        ids = {}
    else:
        try:
            char_id = int(char_id)
        except (TypeError, ValueError):
            return
        ids = {version: pk for version, pk in ids.items() if pk != char_id}
    if ids:
        request.session[SESSION_KEY] = ids
    else:
        request.session.pop(SESSION_KEY, None)
    legacy_id = request.session.get(LEGACY_SESSION_KEY)
    if legacy_id is not None and (char_id is None or int(legacy_id) == char_id):
        request.session.pop(LEGACY_SESSION_KEY, None)
    request.session.modified = True
