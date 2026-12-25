# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A ceiling on the solves a host runs at once, and on the solves one client starts.

A solve holds a gunicorn worker for as long as the search runs. Without a ceiling a
handful of parallel requests keeps every worker busy and the pages wait behind them.

    with solver_turn(request, char):
        ... solve ...

raises SolverRefused when no slot is free or the client has asked for too many solves,
and refused_response() turns that into the page the player sees.

The slots are lock files, so every worker of the host shares them and the operating
system frees a slot when its holder dies. A host that sets no slot count has no
ceiling at all.
"""
import contextlib
import errno
import logging
import math
import os
import tempfile
import time
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

try:
    import fcntl
except ImportError:
    fcntl = None
    import msvcrt

RETRY_AFTER_SECONDS = 15

CLIENT_WINDOW = 600
SOLVES_PER_CLIENT = 40
SOLVES_PER_ADDRESS = 120
FIGHTS_AT_ONCE = 1
FIGHT_CPU_MS_PER_CLIENT = 60000
CARDS_FIGHT_CPU_MS = 120000

cpu_clock = time.thread_time

BUSY = 'busy'
TOO_MANY = 'too_many'


class SolverRefused(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def slot_count():
    value = getattr(settings, 'SOLVER_SLOTS', None)
    if value in (None, ''):
        value = os.environ.get('SOLVER_SLOTS', 0)
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _slot_directory():
    return getattr(settings, 'SOLVER_SLOT_DIR', None) or tempfile.gettempdir()


def _try_lock(descriptor):
    try:
        if fcntl is not None:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EAGAIN):
            raise
        return False
    return True


def _unlock(descriptor):
    if fcntl is not None:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
    else:
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)


def _take_slot(slots, kind='solver', first=0):
    """The descriptor of a slot now held, from the number first on, None when every one is taken."""
    directory = _slot_directory()
    os.makedirs(directory, exist_ok=True)
    for number in range(first, slots):
        descriptor = os.open(os.path.join(directory, '%s-slot-%d.lock' % (kind, number)),
                             os.O_RDWR | os.O_CREAT, 0o600)
        held = False
        try:
            held = _try_lock(descriptor)
        finally:
            if not held:
                os.close(descriptor)
        if held:
            return descriptor
    return None


def _release_slot(descriptor):
    try:
        _unlock(descriptor)
    finally:
        os.close(descriptor)


def _client_ceilings(request, kind='solve', per_client=None, per_address=None):
    from chardata.fashionista_build_view import _caller
    per_client = SOLVES_PER_CLIENT if per_client is None else per_client
    per_address = SOLVES_PER_ADDRESS if per_address is None else per_address
    ceilings = []
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        ceilings.append(('%s-user:%s' % (kind, user.pk), per_client))
    else:
        session = getattr(request, 'session', None)
        session_key = getattr(session, 'session_key', None)
        if session_key:
            ceilings.append(('%s-session:%s' % (kind, session_key), per_client))
    address = _caller(request)
    if address != 'unknown':
        ceilings.append(('%s-address:%s' % (kind, address), per_address))
    return ceilings


def solve_ceilings(request, char):
    return _client_ceilings(request, 'wakfu-solve' if char.game_version == 'wakfu' else 'solve')


def over_solve_limit(ceilings):
    """Count both games together while Wakfu is open, keeping its hits separate for closure."""
    from chardata.models import RateCounter
    from chardata.served_versions import closed_versions
    limits = {key.removeprefix('wakfu-'): cap for key, cap in ceilings}
    keys = list(limits)
    if 'wakfu' not in closed_versions():
        keys.extend('wakfu-' + key for key in limits)
    since = timezone.now() - timedelta(seconds=CLIENT_WINDOW)
    counts = dict(RateCounter.objects.filter(key__in=keys, window_start__gt=since)
                  .values_list('key', 'count'))
    return any(counts.get(key, 0) + counts.get('wakfu-' + key, 0) >= cap
               for key, cap in limits.items())


def solver_turn(request, char):
    """Holds a solver slot for the length of the block; blocks must not nest."""
    slots = slot_count()
    # A Wakfu solve needs over a gigabyte: only the last slot takes one, so two never run together
    return _turn(slots, 'solver', solve_ceilings(request, char),
                 first=slots - 1 if char.game_version == 'wakfu' else 0)


def _fight_ceilings(request, address_shares=1):
    return _client_ceilings(request, 'fight-ms', FIGHT_CPU_MS_PER_CLIENT, address_shares * FIGHT_CPU_MS_PER_CLIENT)


def fights_left(request, address_shares=1):
    """Whether the client may still search turns: it has not had its CPU of the last minutes, nor its address that many times it."""
    from chardata.rate_limit import hits
    return not slot_count() or all(hits(key, CLIENT_WINDOW) < ceiling
                                    for key, ceiling in _fight_ceilings(request, address_shares))


def count_fight(request, seconds):
    """Adds this CPU to what the client's turn searches took."""
    from chardata.rate_limit import note_hit
    if seconds > 0 and slot_count():
        for key, _ceiling in _fight_ceilings(request):
            note_hit(key, CLIENT_WINDOW, math.ceil(1000 * seconds))


def _fight_place(ceilings):
    return _turn(min(slot_count(), FIGHTS_AT_ONCE), 'fight', ceilings, count_cpu=True)


def fight_turn(request):
    """solver_turn for the turn searches of the pages: a slot of their own, one search at a time on the host, and for each client the CPU they took in place of their number."""
    return _fight_place(_fight_ceilings(request))


def card_fight_turn():
    """fight_turn for the share cards, which a few addresses ask for: one count for all of them."""
    return _fight_place([('fight-ms-cards', CARDS_FIGHT_CPU_MS)])


def gallery_turn():
    """solver_turn for the checks of the gallery filters: one request at a time on the host, never counted."""
    return _turn(min(slot_count(), 1), 'gallery', [])


@contextlib.contextmanager
def _turn(slots, kind, ceilings, count_cpu=False, first=0):
    if not slots:
        yield
        return
    from chardata.rate_limit import hits, note_hit
    over = (over_solve_limit(ceilings) if kind == 'solver' else
            any(hits(key, CLIENT_WINDOW) >= ceiling for key, ceiling in ceilings))
    if over:
        raise SolverRefused(TOO_MANY)
    try:
        descriptor = _take_slot(slots, kind, first)
    except OSError:
        logger.warning('the solver slots could not be opened in %s; solving without one, still counted',
                       _slot_directory(), exc_info=True)
        descriptor = False
    if descriptor is None:
        raise SolverRefused(BUSY)
    begun = cpu_clock()
    try:
        if not count_cpu:
            for key, _ceiling in ceilings:
                note_hit(key, CLIENT_WINDOW)
        yield
    finally:
        if descriptor is not False:
            _release_slot(descriptor)
        if count_cpu:
            spent = math.ceil(1000 * (cpu_clock() - begun))
            for key, _ceiling in ceilings:
                note_hit(key, CLIENT_WINDOW, spent)


def refused_response(request, char, reason):
    """The 429 page: a GET route refreshes itself, a POST route points back at the build."""
    from chardata.util import set_response, version_reverse
    again_by_itself = request.method == 'GET' and reason == BUSY
    if request.method == 'GET':
        retry_url = request.get_full_path()
    else:
        retry_url = version_reverse(request, 'solution_2', char.id)
    response = set_response(request, 'chardata/solver_busy.html',
                            {'request': request,
                             'user': request.user,
                             'char_id': 0,
                             'noindex': True,
                             'reason': reason,
                             'retry_url': retry_url,
                             'refresh_seconds': RETRY_AFTER_SECONDS if again_by_itself else 0})
    response.status_code = 429
    response['Retry-After'] = str(CLIENT_WINDOW if reason == TOO_MANY
                                  else RETRY_AFTER_SECONDS)
    response['Cache-Control'] = 'no-store'
    return response
