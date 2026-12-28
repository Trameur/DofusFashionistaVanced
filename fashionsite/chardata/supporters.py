# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Track supporter coffees, badges and public thanks."""
import datetime
import re

from django.db import transaction
from django.db.models import Min, Q, Sum
from django.db.models.functions import Lower
from django.utils import timezone

from chardata.models import KofiDonation, KofiName, Supporter, UserAlias, public_handle
from chardata.public_name import default_public_names, folded_name, looks_like_an_address, shown_names

_HANDLE = re.compile(r'^player(\d{1,18})$', re.IGNORECASE)
_ID = re.compile(r'^#(\d{1,18})$')


def _active():
    return Supporter.objects.filter(Q(until__isnull=True) | Q(until__gte=timezone.localdate()),
                                    coffees__gt=0)


def supporter_ids(user_ids):
    """Return IDs of the given users who show the badge."""
    wanted = {user_id for user_id in user_ids if user_id}
    if not wanted:
        return set()
    return set(_active().filter(user_id__in=wanted, show_badge=True)
               .values_list('user_id', flat=True))


def shows_badge(user):
    user_id = getattr(user, 'pk', user)
    return bool(user_id) and user_id in supporter_ids([user_id])


def is_supporter(user):
    return _active().filter(user_id=user.pk).exists()


def badge_since(user):
    user_id = getattr(user, 'pk', user)
    if not user_id:
        return None
    return (_active().filter(user_id=user_id, show_badge=True)
            .values_list('since', flat=True).first())


def own_row(user):
    if user is None or not user.is_authenticated:
        return None
    return _active().filter(user_id=user.pk).first()


def _public_names(users):
    """Return public names by user ID. Replace email-like names with player handles."""
    return {user_id: public_handle(user_id) if looks_like_an_address(name) else name
            for user_id, name in shown_names(users).items()}


def public_name(user):
    """Use a player handle in place of a private username."""
    return _public_names([user])[user.pk]


def find_account(text):
    """Find an account by public name or #<user ID>, None when another account shows that #<user ID> as its name."""
    from django.contrib.auth.models import User
    from chardata.profile_view import _resolve_user
    text = (text or '').strip()
    if not text:
        return None
    by_id = _ID.match(text)
    if by_id:
        user = User.objects.filter(pk=int(by_id.group(1))).first()
        return user if _resolve_user(text) in (None, user) else None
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


MAX_COFFEES = 100000
EARLIEST_DAY = datetime.date(2015, 1, 1)


def coffee_count(text):
    """Accept coffee counts from 1 to MAX_COFFEES."""
    count = int(str(text).strip())
    if not 1 <= count <= MAX_COFFEES:
        raise ValueError(text)
    return count


def donation_day(text):
    """Accept a date from EARLIEST_DAY through today, or None for a blank value."""
    text = (text or '').strip()
    if not text:
        return None
    day = datetime.date.fromisoformat(text)
    if not EARLIEST_DAY <= day <= timezone.localdate():
        raise ValueError(text)
    return day


def _start(row, on):
    return min(row.since, on) if row.coffees else on


def _renewed_by_hand(user):
    KofiDonation.objects.filter(user=user, ended__isnull=False).update(ended=None)


def credit(coffees, on=None, user=None, entry=None, by_hand=True):
    """Return (row, created). row.capped marks the cap and row.ended holds the previous end date."""
    on = on or timezone.localdate()
    with transaction.atomic():
        if user is not None:
            row, created = (Supporter.objects.select_for_update()
                            .get_or_create(user=user, defaults={'since': on, 'coffees': coffees}))
        elif entry is not None:
            row, created = Supporter.objects.select_for_update().get(pk=entry, user__isnull=True), False
        else:
            row, created = add_anonymous(coffees, on), True
        row.capped = not created and row.coffees + coffees > MAX_COFFEES
        row.ended = row.until
        if not created:
            row.since = _start(row, on)
            row.coffees = min(MAX_COFFEES, row.coffees + coffees)
            row.until = None
            row.save(update_fields=['coffees', 'since', 'until'])
        if user is not None and by_hand:
            _renewed_by_hand(user)
    return row, created


def set_coffees(user, coffees, since=None):
    """Return (row, created) for the account's total, keeping the earliest day."""
    since = since or timezone.localdate()
    with transaction.atomic():
        row, created = (Supporter.objects.select_for_update()
                        .get_or_create(user=user, defaults={'since': since, 'coffees': coffees}))
        row.capped = False
        if not created:
            row.since = _start(row, since)
            row.coffees = coffees
            row.until = None
            row.save(update_fields=['coffees', 'since', 'until'])
        _renewed_by_hand(user)
    return row, created


def flag(user, since=None, coffees=None, add=None, kofi_name=''):
    from chardata import kofi
    with transaction.atomic():
        if kofi_name:
            kofi.remember(kofi_name, user)
        if coffees:
            return set_coffees(user, coffees, since)
        return credit(add or 1, since, user=user)


def add_anonymous(coffees, since=None):
    return Supporter.objects.create(user=None, coffees=coffees,
                                    since=since or timezone.localdate(),
                                    show_badge=False, show_on_list=False)


def link_entry(entry, user):
    """Return the account row after moving the coffees, or None if the entry cannot be linked."""
    donation = KofiDonation.objects.filter(entry=entry).values_list('pk', flat=True).first()
    if donation is not None:
        from chardata import kofi
        return kofi.link(donation, user)
    with transaction.atomic():
        row = Supporter.objects.select_for_update().filter(pk=entry, user__isnull=True).first()
        if row is None:
            return None
        account_row, _created = credit(row.coffees, row.since, user=user)
        row.delete()
    return account_row


def remove_anonymous(row_id):
    """Return True if an anonymous entry was removed."""
    with transaction.atomic():
        KofiDonation.objects.filter(entry=row_id).update(state=KofiDonation.ANONYMOUS, message='')
        deleted, _rows = Supporter.objects.filter(pk=row_id, user__isnull=True).delete()
    return bool(deleted)


def unflag(user):
    """Return True if a flag was removed. Its Ko-fi donations become anonymous."""
    from chardata import kofi
    with transaction.atomic():
        flagged = Supporter.objects.filter(user=user, coffees__gt=0).exists()
        for donation in KofiDonation.objects.filter(user=user).values_list('pk', flat=True):
            kofi.undo(donation, KofiDonation.ANONYMOUS)
        KofiName.objects.filter(user=user).delete()
        row = Supporter.objects.select_for_update().filter(user=user).first()
        if row is not None:
            _empty(row)
    return flagged


def _empty(row):
    if row.show_badge and not row.show_on_list:
        row.delete()
    else:
        row.coffees, row.until = 0, None
        row.save(update_fields=['coffees', 'until'])


def take_back(user, donation):
    row = Supporter.objects.select_for_update().filter(user=user).first()
    if row is None:
        return
    others = KofiDonation.objects.filter(user=user).exclude(pk=donation.pk)
    held = others.aggregate(total=Sum('coffees'), first=Min('day'))
    left = max(row.coffees - donation.coffees, min(row.coffees, held['total'] or 0))
    if not left:
        _empty(row)
        return
    if held['total'] == left:
        row.since = held['first']
    if donation.ended and row.until is None and not others.filter(ended__isnull=False).exists():
        row.until = donation.ended
    row.coffees = left
    row.save(update_fields=['coffees', 'since', 'until'])


def every_public_name():
    """Yield (user ID, public name) pairs."""
    from django.contrib.auth.models import User
    named = {user_id: alias for user_id, alias in
             UserAlias.objects.values_list('user_id', 'alias') if alias}
    yield from named.items()
    rest = [user for user in User.objects.only('pk', 'username') if user.pk not in named]
    for start in range(0, len(rest), 1000):
        yield from default_public_names(rest[start:start + 1000]).items()


_LIST_ORDER = ('-coffees', 'since', 'pk')


def listing():
    """Return (user ID, public name, row) by descending coffee count. Anonymous IDs and names are None."""
    rows = list(Supporter.objects.filter(coffees__gt=0).select_related('user').order_by(*_LIST_ORDER))
    names = _public_names([row.user for row in rows if row.user_id])
    return [(row.user_id, names.get(row.user_id), row) for row in rows]


def _with_a_profile(users, names):
    """Return the IDs whose public name resolves to their own profile."""
    if not users:
        return set()
    shown = [names[user.pk] for user in users]
    by_alias = {}
    for user_id, alias in (UserAlias.objects.annotate(lowered=Lower('alias'))
                           .filter(Q(alias__in=shown) | Q(lowered__in=[name.lower() for name in shown]))
                           .order_by('pk').values_list('user_id', 'alias')):
        by_alias.setdefault(alias, user_id)
    folded = {folded_name(alias) for alias in by_alias}
    linked = set()
    for user in users:
        name = names[user.pk]
        if name in by_alias:
            if by_alias[name] == user.pk:
                linked.add(user.pk)
        elif name == user.username and folded_name(name) not in folded:
            linked.add(user.pk)
    return linked


def thanks_list():
    """Return {name, coffees, linked} rows in coffee order. Anonymous names are None."""
    rows = list(_active().select_related('user').order_by(*_LIST_ORDER))
    users = [row.user for row in rows if row.user_id and row.show_on_list]
    names = _public_names(users)
    linked = _with_a_profile(users, names)
    return [{'name': names.get(row.user_id), 'coffees': row.coffees, 'linked': row.user_id in linked}
            for row in rows]
