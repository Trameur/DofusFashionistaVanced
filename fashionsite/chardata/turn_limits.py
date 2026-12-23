# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The CPU a request gives its turn searches, and the answers every worker of the host reads back from them."""
import contextlib
import logging
import pickle
import threading
import time
import zlib

from django.core.cache import caches

PAGE_CPU_SECONDS = 1.0
QUICK_CPU_SECONDS = 0.5
REQUEST_CPU_SECONDS = 2.0
LAST_SEARCH_ENDS_AT = 4
SHARED_FROM_CPU_SECONDS = 0.05

cpu_clock = time.thread_time
_here = threading.local()


class SearchStopped(BaseException):
    """The request has no CPU left for a search. Not an Exception: a failed turn is swallowed in places, this must reach the view."""


class UnfinishedTurn(list):
    """The casts of a turn whose search ended at the limit: the best one found by then."""


class _Limit(object):

    def __init__(self, seconds, finishes):
        self.seconds = seconds
        self.finishes = finishes
        self.begun = None
        self.searched = 0

    def left(self):
        """The CPU left, on a clock that starts at the first search: loading the game data is not counted."""
        if self.begun is None:
            self.begun = cpu_clock()
        return self.seconds - (cpu_clock() - self.begun)

    def spent(self):
        return 0.0 if self.begun is None else cpu_clock() - self.begun


@contextlib.contextmanager
def _limited(seconds, finishes):
    before = getattr(_here, 'limit', None)
    _here.limit = limit = _Limit(seconds, finishes)
    try:
        yield limit
    finally:
        _here.limit = before


def at_most(seconds):
    """Searches stop once the block has spent this CPU, even in the middle of one; 0 reads the kept answers alone."""
    return _limited(seconds, False)


def until(seconds):
    """No search starts once this CPU is spent: the one that runs then ends at LAST_SEARCH_ENDS_AT times it with the best turn it has."""
    return _limited(seconds, True)


def checkpoint():
    """To be called all along a search: True once it has to end with the best turn it has."""
    limit = getattr(_here, 'limit', None)
    if limit is None:
        return False
    left = limit.left()
    if limit.finishes:
        return limit.seconds - left >= limit.seconds * LAST_SEARCH_ENDS_AT
    if left <= 0:
        raise SearchStopped()
    return False


def read_shared(keys):
    """{key: value} of what the host keeps under these keys, this worker's own memory included, all there is when the shared folder or one of its files cannot be read."""
    found = caches['best_turn'].get_many(keys)
    try:
        found.update(caches['fights'].get_many(keys))
    except (OSError, EOFError, ValueError, zlib.error, pickle.UnpicklingError) as problem:
        logging.getLogger(__name__).warning('kept turns not read: %s', problem)
    return found


def keep_shared(key, value, seconds):
    try:
        caches['fights'].set(key, value, seconds)
    except OSError as problem:
        logging.getLogger(__name__).warning('turn not kept: %s', problem)
        caches['best_turn'].set(key, value, seconds)


def is_unfinished(answer):
    """Whether this answer of a turn search, damage or defense, was cut at the limit."""
    if isinstance(answer, dict):
        return bool(answer.get('unfinished'))
    return isinstance(answer, tuple) and any(isinstance(part, UnfinishedTurn) for part in answer)


def kept_answer(key, search, seconds):
    """search()'s answer, never None, kept on this worker, and for the whole host in a request that has a limit. A caller without one is never given a turn cut at it."""
    own = caches['best_turn']
    found = own.get(key)
    limit = getattr(_here, 'limit', None)
    if found is not None and not (limit is None and is_unfinished(found)):
        return found
    if limit is None:
        found = search()
    else:
        found = _searched_within(limit, key, search, seconds)
    own.set(key, found, seconds)
    return found


def _searched_within(limit, key, search, seconds):
    answer_key, slow_key = 'turn:' + key, 'slow:' + key
    kept = read_shared([answer_key, slow_key])
    if kept.get(answer_key) is not None:
        return kept[answer_key]
    left = limit.left()
    if limit.finishes:
        refused = limit.searched and left <= 0
    else:
        refused = left <= 0 or (kept.get(slow_key) or 0) >= left * 0.9
    if refused:
        raise SearchStopped()
    begun = cpu_clock()
    try:
        found = search()
    except SearchStopped:
        keep_shared(slow_key, cpu_clock() - begun, seconds)
        raise
    limit.searched += 1
    if limit.finishes or cpu_clock() - begun >= SHARED_FROM_CPU_SECONDS:
        keep_shared(answer_key, found, seconds)
    return found
