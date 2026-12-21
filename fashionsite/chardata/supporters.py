# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Accounts flagged by hand after a donation, and the badge they show.

Only a flag and dates are kept: no amount, no Ko-fi address, no transaction.
"""
import re

from django.db.models import Q
from django.utils import timezone

from chardata.models import Supporter, UserAlias, public_handle
from chardata.public_name import looks_like_an_address

_HANDLE = re.compile(r'^player(\d+)$', re.IGNORECASE)
_ID = re.compile(r'^#(\d+)$')


def _active():
    return Supporter.objects.filter(Q(until__isnull=True) | Q(until__gte=timezone.localdate()))


def supporter_ids(user_ids):
    """The ids among these accounts that show the badge, in one query."""
    wanted = {user_id for user_id in user_ids if user_id}
    if not wanted:
        return set()
    return set(_active().filter(user_id__in=wanted, show_badge=True)
               .values_list('user_id', flat=True))


def shows_badge(user):
    user_id = getattr(user, 'pk', user)
    return bool(user_id) and user_id in supporter_ids([user_id])


def badge_since(user):
    """The day the badge counts from, None when the account shows none."""
    user_id = getattr(user, 'pk', user)
    if not user_id:
        return None
    return (_active().filter(user_id=user_id, show_badge=True)
            .values_list('since', flat=True).first())


def own_row(user):
    """The account's active row, None for anyone not flagged."""
    if user is None or not user.is_authenticated:
        return None
    return _active().filter(user_id=user.pk).first()


def _shown_name(user, alias):
    if alias:
        return alias
    if looks_like_an_address(user.username):
        return public_handle(user.pk)
    return user.username


def public_name(user):
    """The name the site shows for the account, with the Player handle in place of an address."""
    alias = UserAlias.objects.filter(user_id=user.pk).values_list('alias', flat=True).first()
    return _shown_name(user, alias)


def find_account(text):
    """The account behind a name public_name gives, or behind #<user id>; None when there is none."""
    from django.contrib.auth.models import User
    from chardata.profile_view import _resolve_user
    text = (text or '').strip()
    if not text:
        return None
    by_id = _ID.match(text)
    if by_id:
        return User.objects.filter(pk=int(by_id.group(1))).first()
    user = _resolve_user(text)
    if user is not None:
        return user
    handle = _HANDLE.match(text)
    if handle:
        user = User.objects.filter(pk=int(handle.group(1))).first()
        if user is not None and public_name(user).lower() == text.lower():
            return user
    if looks_like_an_address(text):
        return None
    for user in User.objects.filter(username__iexact=text).order_by('pk')[:10]:
        if public_name(user) == user.username:
            return user
    return None


def flag(user, since=None):
    """Makes the account a supporter for good; returns (row, created)."""
    since = since or timezone.localdate()
    row, created = Supporter.objects.get_or_create(user=user, defaults={'since': since})
    if not created and row.until is not None:
        row.until = None
        row.save(update_fields=['until'])
    return row, created


def unflag(user):
    """Removes the flag; True when there was one."""
    deleted, _rows = Supporter.objects.filter(user=user).delete()
    return bool(deleted)


def listing():
    """Every flagged account, oldest first, as (user id, public name, row)."""
    rows = list(Supporter.objects.select_related('user').order_by('since', 'user_id'))
    aliases = dict(UserAlias.objects.filter(user_id__in=[row.user_id for row in rows])
                   .values_list('user_id', 'alias'))
    return [(row.user_id, _shown_name(row.user, aliases.get(row.user_id)), row)
            for row in rows]
