# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""When a player last changed an inventory: the rolls of a folder reach builds that were not saved again."""
from chardata.models import RateCounter
from chardata.rate_limit import STALE_AFTER, clear_hits, note_hit, window_start


def _prefix(game_version):
    return 'inventory-changed:%s:' % game_version


def note_change(user, game_version):
    key = _prefix(game_version) + str(user.pk)
    clear_hits(key)
    note_hit(key, STALE_AFTER.total_seconds())


def last_change(game_version, owner_id):
    if owner_id is not None:
        return window_start(_prefix(game_version) + str(owner_id))


def last_changes(game_version):
    """{user id: moment} of the last day, longer than the gallery keeps what it read of a build."""
    prefix = _prefix(game_version)
    return {int(key[len(prefix):]): moment for key, moment
            in RateCounter.objects.filter(key__startswith=prefix).values_list('key', 'window_start')}


def last_touched(modified_time, owner_id, changes):
    """The later of a build's last save and the last change of its owner's inventories."""
    return max(filter(None, (modified_time, changes.get(owner_id))), default=None)
