# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import contextlib
import datetime

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

# A counter whose window began longer ago than this is pruned
STALE_AFTER = datetime.timedelta(days=1)
PRUNED_AT_ONCE = 1000
# The last address change of an account ends the reset links mailed before it
ADDRESS_CHANGED = 'account-deletion-hold:'


def _fresh(row, window):
    return timezone.now() - row.window_start < datetime.timedelta(seconds=window)


def hits(key, window):
    from chardata.models import RateCounter
    row = RateCounter.objects.filter(key=key[:190]).first()
    if row is None or not _fresh(row, window):
        return 0
    return row.count


def window_start(key):
    from chardata.models import RateCounter
    return RateCounter.objects.filter(key=key[:190]).values_list('window_start', flat=True).first()


def note_hit(key, window, amount=1):
    from chardata.models import RateCounter
    key = key[:190]
    now = timezone.now()
    row = RateCounter.objects.filter(key=key).first()
    if row is None:
        try:
            with transaction.atomic():
                RateCounter.objects.create(key=key, window_start=now, count=amount)
            _prune_once_committed()
            return amount
        except IntegrityError:
            # Another worker created the key first: increment that row.
            row = RateCounter.objects.filter(key=key).first()
            if row is None:
                return amount
    if not _fresh(row, window):
        RateCounter.objects.filter(pk=row.pk).update(window_start=now, count=amount)
        return amount
    RateCounter.objects.filter(pk=row.pk).update(count=F('count') + amount)
    return row.count + amount


def take_hit(key, window, ceiling):
    """Of two requests at once, only one gets the last place."""
    from chardata.models import RateCounter
    key = key[:190]
    now = timezone.now()
    RateCounter.objects.filter(key=key, window_start__lte=now - datetime.timedelta(seconds=window)).delete()
    try:
        with transaction.atomic():
            RateCounter.objects.create(key=key, window_start=now, count=1)
    except IntegrityError:
        return bool(RateCounter.objects.filter(key=key, count__lt=ceiling).update(count=F('count') + 1))
    _prune_once_committed()
    return True


@contextlib.contextmanager
def one_at_a_time(key):
    from chardata.models import RateCounter
    note_hit(key, 0)
    with transaction.atomic():
        list(RateCounter.objects.select_for_update().filter(key=key[:190]))
        yield


def clear_hits(key):
    from chardata.models import RateCounter
    RateCounter.objects.filter(key=key[:190]).delete()


def _prune_once_committed():
    # Two transactions that each hold a counter would wait for each other's row
    transaction.on_commit(_prune, robust=True)


def _prune():
    from chardata.models import RateCounter
    now = timezone.now()
    reset_links = datetime.timedelta(seconds=settings.PASSWORD_RESET_TIMEOUT)
    stale = RateCounter.objects.filter(window_start__lt=now - STALE_AFTER).exclude(
        key__startswith=ADDRESS_CHANGED, window_start__gte=now - reset_links)
    rows = list(stale.values_list('pk', flat=True)[:PRUNED_AT_ONCE])
    if rows:
        stale.filter(pk__in=rows).delete()
