# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The coffees of each supporter, the badge they give and the public thanks list.

What arrives from Ko-fi by itself is in chardata.kofi.
"""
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
    """The ids among these accounts that show the badge, in one query."""
    wanted = {user_id for user_id in user_ids if user_id}
    if not wanted:
        return set()
    return set(_active().filter(user_id__in=wanted, show_badge=True)
               .values_list('user_id', flat=True))


def shows_badge(user):
    user_id = getattr(user, 'pk', user)
    return bool(user_id) and user_id in supporter_ids([user_id])


def is_supporter(user):
    """Whether the account is flagged and active, badge shown or hidden."""
    return _active().filter(user_id=user.pk).exists()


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


def _public_names(users):
    """The name of each account by user id, an alias that is an address giving way to the Player handle."""
    return {user_id: public_handle(user_id) if looks_like_an_address(name) else name
            for user_id, name in shown_names(users).items()}


def public_name(user):
    """The name the site shows for the account, with the Player handle in place of a private username."""
    return _public_names([user])[user.pk]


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


MAX_COFFEES = 100000
EARLIEST_DAY = datetime.date(2015, 1, 1)


def coffee_count(text):
    """A posted or typed number of coffees, from 1 to MAX_COFFEES; ValueError otherwise."""
    count = int(str(text).strip())
    if not 1 <= count <= MAX_COFFEES:
        raise ValueError(text)
    return count


def donation_day(text):
    """A posted or typed day, None when empty; ValueError before EARLIEST_DAY or in the future."""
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
    """Adds `coffees` given on the day `on` (today by default); returns (row, created).

    With an account, to its row, created if needed and back for good if it had ended; with
    `entry`, to that anonymous entry; with neither, to a new anonymous entry. The row keeps
    the earliest day. `row.capped` says the total stopped at MAX_COFFEES, `row.ended` is the
    end date it had, which only a credit not made `by_hand` lets an undo bring back.
    """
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
    """Sets the account's total, flagging it if needed and keeping the earliest day; returns (row, created)."""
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
    """Notes a donation from the account: sets the total to `coffees`, else credits `add` or one coffee.

    A `kofi_name` that kofi.remember refuses leaves everything as it was.
    """
    from chardata import kofi
    with transaction.atomic():
        if kofi_name:
            kofi.remember(kofi_name, user)
        if coffees:
            return set_coffees(user, coffees, since)
        return credit(add or 1, since, user=user)


def add_anonymous(coffees, since=None):
    """A donation from someone without an account: a count and a date, never a badge or a name."""
    return Supporter.objects.create(user=None, coffees=coffees,
                                    since=since or timezone.localdate(),
                                    show_badge=False, show_on_list=False)


def link_entry(entry, user):
    """Moves an anonymous entry's coffees onto the account and deletes the entry; the account's row, or None."""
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
    """Removes an entry without an account; True when there was one."""
    with transaction.atomic():
        KofiDonation.objects.filter(entry=row_id).update(state=KofiDonation.ANONYMOUS, message='')
        deleted, _rows = Supporter.objects.filter(pk=row_id, user__isnull=True).delete()
    return bool(deleted)


def unflag(user):
    """Removes the flag, its Ko-fi donations going back to anonymous entries; True when there was a flag."""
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
    """Drops a row without coffees, or keeps it unseen when its owner had chosen what it shows."""
    if row.show_badge and not row.show_on_list:
        row.delete()
    else:
        row.coffees, row.until = 0, None
        row.save(update_fields=['coffees', 'until'])


def take_back(user, donation):
    """Removes a linked donation's coffees from the account's row.

    The total never drops under what the other linked donations hold, unless it was already set
    lower by hand. The row starts on its first remaining donation when they are all it holds, and
    ends again on the day its links had cleared once none of the donations linked since is left.
    """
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
    """(user id, public name) of every account."""
    from django.contrib.auth.models import User
    named = {user_id: alias for user_id, alias in
             UserAlias.objects.values_list('user_id', 'alias') if alias}
    yield from named.items()
    rest = [user for user in User.objects.only('pk', 'username') if user.pk not in named]
    for start in range(0, len(rest), 1000):
        yield from default_public_names(rest[start:start + 1000]).items()


_LIST_ORDER = ('-coffees', 'since', 'pk')


def listing():
    """Every row, most coffees first, as (user id, public name, row); no account gives (None, None, row)."""
    rows = list(Supporter.objects.filter(coffees__gt=0).select_related('user').order_by(*_LIST_ORDER))
    names = _public_names([row.user for row in rows if row.user_id])
    return [(row.user_id, names.get(row.user_id), row) for row in rows]


def _with_a_profile(users, names):
    """The ids whose shown name opens their own profile, by the rule of profile_view._resolve_user."""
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
    """The public list: every active row, most coffees first, named only where its owner chose to be.

    Each entry is {'name', 'coffees', 'linked'}; name is None for anonymous.
    """
    rows = list(_active().select_related('user').order_by(*_LIST_ORDER))
    users = [row.user for row in rows if row.user_id and row.show_on_list]
    names = _public_names(users)
    linked = _with_a_profile(users, names)
    return [{'name': names.get(row.user_id), 'coffees': row.coffees, 'linked': row.user_id in linked}
            for row in rows]
