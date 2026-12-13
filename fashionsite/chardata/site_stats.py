# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The sidebar counters, computed at most once an hour and shared by every process through SiteSetting.

The search workers refresh the row while they idle; a page only reads it. A page
starts a background refresh only when no worker did it for a while (dev server,
dead worker), and computes inline only when the row does not exist yet.
"""
import json
import logging
import threading
import time

from django.db import connection
from django.db.models import Count, Q, Sum
from django.utils import timezone

logger = logging.getLogger(__name__)

KEY = 'site_stats'
CACHE_KEY = 'site_stats_v4'
REFRESH_SECONDS = 3600
# A page refreshes only once the workers are this late
PAGE_GRACE_SECONDS = 600
CACHE_SECONDS = 300
WORKER_CHECK_SECONDS = 60

_next_worker_check = 0.0


def compute():
    """The raw counts: users, and per game version characters, shared builds and solver answers."""
    from django.contrib.auth.models import User
    from chardata.models import Char, SolutionCounter
    versions = {}
    chars = (Char.objects.order_by().values('game_version')
             .annotate(characters=Count('id'),
                       shared=Count('id', filter=Q(link_shared=True, deleted=False))))
    for row in chars:
        versions.setdefault(row['game_version'], [0, 0, 0])
        versions[row['game_version']][0] = int(row['characters'])
        versions[row['game_version']][1] = int(row['shared'])
    runs = (SolutionCounter.objects.order_by().values('game_version')
            .annotate(runs=Sum('get_count')))
    for row in runs:
        versions.setdefault(row['game_version'], [0, 0, 0])
        versions[row['game_version']][2] = int(row['runs'] or 0)
    return {'made': timezone.now().timestamp(), 'users': User.objects.count(),
            'versions': versions}


def _row():
    from chardata.models import SiteSetting
    return SiteSetting.objects.filter(key=KEY).values_list('value', flat=True).first()


def _store(raw):
    from chardata.models import SiteSetting
    SiteSetting.objects.update_or_create(key=KEY, defaults={'value': json.dumps(raw)})


def _age(raw):
    return timezone.now().timestamp() - raw.get('made', 0)


def _claim(value, raw):
    """Marks the row fresh so no other process starts the same refresh; True for the one that wins."""
    from chardata.models import SiteSetting
    claimed = dict(raw, made=timezone.now().timestamp())
    return SiteSetting.objects.filter(key=KEY, value=value).update(value=json.dumps(claimed)) == 1


def refresh_if_stale(max_age=REFRESH_SECONDS):
    """Recomputes the row when older than max_age and this process wins the claim; True when it did."""
    value = _row()
    if value is None:
        _store(compute())
        return True
    try:
        raw = json.loads(value)
    except ValueError:
        raw = {}
    if _age(raw) < max_age or not _claim(value, raw):
        return False
    _store(compute())
    return True


def refresh_from_worker():
    """Called by an idle search worker; reads the row at most once a minute."""
    global _next_worker_check
    now = time.monotonic()
    if now < _next_worker_check:
        return
    _next_worker_check = now + WORKER_CHECK_SECONDS
    try:
        refresh_if_stale()
    except Exception:
        logger.warning('the site stats could not be refreshed', exc_info=True)


def _refresh_in_background():
    try:
        refresh_if_stale(REFRESH_SECONDS + PAGE_GRACE_SECONDS)
    except Exception:
        logger.warning('the site stats could not be refreshed', exc_info=True)
    finally:
        connection.close()


def _start_background_refresh():
    threading.Thread(target=_refresh_in_background, daemon=True).start()


def raw_stats():
    """The stored counts; computes them only when no process ever stored them."""
    value = _row()
    if value is None:
        raw = compute()
        _store(raw)
        return raw
    raw = json.loads(value)
    if _age(raw) >= REFRESH_SECONDS + PAGE_GRACE_SECONDS:
        _start_background_refresh()
    return raw


def for_template(raw, active_versions):
    """The context the sidebar template reads, in the switcher order."""
    per_version = []
    for slug, label in active_versions:
        characters, shared, runs = raw['versions'].get(slug, (0, 0, 0))
        if characters or shared or runs:
            per_version.append({
                'label': label,
                'characters': f"{characters:,}",
                'characters_n': characters,
                'solver_runs': f"{runs:,}",
                'solver_runs_n': runs,
                'shared_builds': f"{shared:,}",
                'shared_builds_n': shared,
            })
    users = raw['users']
    return {
        'stat_users': f"{users:,}",
        'stat_users_n': users,
        'stat_per_version': per_version,
    }
