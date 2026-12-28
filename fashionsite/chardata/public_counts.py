# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A mark shared by all workers for each game's public builds."""
from uuid import uuid4

from django.db import transaction

from chardata.turn_limits import keep_shared, read_shared

KEY = 'public-builds-mark-v1-%s'
LONGEST_KEPT_COUNT_SECONDS = 10 * 60


def mark(game_version='dofus3'):
    """What a kept count of public builds carries in its key, read before counting; a new one when the store lost it."""
    key = KEY % game_version
    return read_shared([key]).get(key) or changed(game_version)


def changed(game_version='dofus3'):
    renewed = uuid4().hex
    keep_shared(KEY % game_version, renewed, 2 * LONGEST_KEPT_COUNT_SECONDS)
    return renewed


def after_commit(game_version):
    transaction.on_commit(lambda: changed(game_version))
