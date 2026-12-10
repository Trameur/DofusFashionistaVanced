# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Who reported a page in the last minutes, as a salted hash that changes every day."""
import hashlib
import time
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from chardata.models import ActiveVisitor

KEPT_FOR = timedelta(minutes=35)
PRUNE_EVERY_SECONDS = 60
WINDOWS = (5, 30)

_pruned_at = None


def _daily_salt(day):
    return hashlib.sha256(('active-visitor:%s:%s' % (day.isoformat(), settings.SECRET_KEY))
                          .encode('utf-8')).hexdigest()


def visitor_key(address, agent, day=None):
    day = day or timezone.localdate()
    text = '%s|%s|%s' % (_daily_salt(day), address or '', agent or '')
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:32]


def prune(now=None, force=False):
    """Drops rows past KEPT_FOR, at most once a minute in this process."""
    global _pruned_at
    clock = time.monotonic()
    if not force and _pruned_at is not None and clock - _pruned_at < PRUNE_EVERY_SECONDS:
        return
    _pruned_at = clock
    now = now or timezone.now()
    ActiveVisitor.objects.filter(seen__lt=now - KEPT_FOR).delete()


def record(address, agent, human, now=None):
    """Once a browser was seen as a reader, it stays one while its row is kept."""
    now = now or timezone.now()
    key = visitor_key(address, agent, timezone.localdate(now))
    changes = {'seen': now, 'human': True} if human else {'seen': now}
    if not ActiveVisitor.objects.filter(key=key).update(**changes):
        _row, created = ActiveVisitor.objects.get_or_create(
            key=key, defaults={'seen': now, 'human': bool(human)})
        if not created:
            ActiveVisitor.objects.filter(key=key).update(**changes)
    prune(now)


def counts(now=None):
    """{'humans_5': n, 'robots_5': n, 'humans_30': n, 'robots_30': n}."""
    now = now or timezone.now()
    since = {minutes: now - timedelta(minutes=minutes) for minutes in WINDOWS}
    figures = {}
    for minutes in WINDOWS:
        figures['humans_%d' % minutes] = Count('pk', filter=Q(seen__gte=since[minutes], human=True))
        figures['robots_%d' % minutes] = Count('pk', filter=Q(seen__gte=since[minutes], human=False))
    found = ActiveVisitor.objects.filter(seen__gte=since[max(WINDOWS)]).aggregate(**figures)
    return {name: found[name] or 0 for name in figures}
