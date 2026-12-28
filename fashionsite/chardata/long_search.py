# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every solver search: queued in the database, run by the long_search_worker command, one process per lane."""
import collections
import ctypes
import gc
import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.db import (IntegrityError, OperationalError, close_old_connections, connection,
                       transaction)
from django.db.models import Case, F, Q, Value, When
from django.http import Http404, HttpRequest
from django.utils import timezone
from django.utils.crypto import salted_hmac

from chardata.char_blobs import read_char_blob
from chardata.models import Char, LongSearch, LongSearchLease
from chardata.served_versions import closed_versions

logger = logging.getLogger(__name__)

BEAT_SECONDS = 10
#: A running search or a worker lease without a beat for this long is dead
DEAD_SECONDS = 90
#: A queued search no page asked about for this long is dropped
UNSEEN_SECONDS = 600
KEPT_DAYS = 2
#: High and Max searches one visitor and one address may start per day; one queued or running at a time
DAILY_PER_VISITOR = 40
DAILY_PER_ADDRESS = 150
#: With this many High and Max searches waiting or running, a new one runs as Standard
QUEUE_CAP = 10
#: With this many Standard searches waiting or running, a new one is refused as busy
STANDARD_QUEUE_CAP = 30
#: Wakfu may fill one part in this many of either queue, so the Dofus games always find room
WAKFU_PART = 2
#: Places of the Wakfu part of the Standard queue only a piece change takes, so full searches never refuse one
CHANGE_PLACES = 3
#: Beside a running Wakfu search, another lets pass the searches of the other games that came up to this long after it
PASS_SECONDS = 600
#: Searches of one visitor waiting or running at once
ACTIVE_PER_VISITOR = 3
#: Runs a search gets when its worker dies under it, then it fails
MAX_TRIES = 2
#: Seconds a search may run past its budget before the worker fails it and exits
CAP_MARGIN_SECONDS = 60
EXIT_OVERRUN = 3
#: The last full Wakfu searches the announced wait is read from, and the fewest that tell one
PACE_SEARCHES, PACE_LEAST = 20, 3
#: Seconds a Standard search and a piece change take when the searches ahead are counted
USUAL_SECONDS, USUAL_CHANGE_SECONDS = 60, 5
# A Standard Wakfu search takes this share of its time while another waits; at 0.4 the solver skips
# its first stages and the sets are far weaker
SHARED_SCALE = 0.6

ACTIVE = (LongSearch.QUEUED, LongSearch.RUNNING)
DONE = (LongSearch.FOUND, LongSearch.NO_SET)
ENDED = (LongSearch.FAILED, LongSearch.CHANGED)
#: In the args of a running search from the write of its set on: a worker that stops leaves it found
STORED = '"stored": true'
#: The lease of lane 0, which also serializes the enqueues and the starts of Wakfu searches
LEASE_ID = 1

SOLVE = 'solve'
CONTINUE = 'continue'
CLOSEST = 'closest'
#: A Wakfu set with one piece swapped in or taken off
CHANGE = 'change'

WAKFU = 'wakfu'

#: A lane that runs every search, and one kept for Standard searches
ANY = 'any'
STANDARD = 'standard'
DEFAULT_LANES = 'any,standard'
MAX_LANES = 8

#: Why a search was not queued; CLOSED solves in the request, the others answer 429
CLOSED = 'closed'


def lane_kinds():
    """The worker lanes from SEARCH_LANES, a comma list of 'any' and 'standard'; lane 0 is always 'any'."""
    raw = os.environ.get('SEARCH_LANES', '') or DEFAULT_LANES
    kinds = [part.strip().lower() for part in raw.split(',')]
    kinds = [kind for kind in kinds if kind in (ANY, STANDARD)]
    if ANY in kinds:
        kinds.remove(ANY)
    return [ANY] + kinds[:MAX_LANES - 1]


def lanes_for(scale):
    """The lanes that run a search of this scale."""
    return [lane for lane, kind in enumerate(lane_kinds()) if kind == ANY or scale <= 1]


def _lease_id(lane):
    return lane + 1


def _sealed(value):
    """A keyed digest of a session key or an address, so the table never holds the raw value."""
    return salted_hmac('chardata.long_search', value, algorithm='sha256').hexdigest()


def _alive_lanes(now=None):
    now = now or timezone.now()
    ids = LongSearchLease.objects.filter(
        beat__gte=now - timedelta(seconds=DEAD_SECONDS)).values_list('pk', flat=True)
    return {lease_id - 1 for lease_id in ids}


def worker_alive(now=None, scale=None):
    """Whether a lane that runs a search of scale beats; any lane when scale is None."""
    lanes = range(len(lane_kinds())) if scale is None else lanes_for(scale)
    return bool(_alive_lanes(now) & set(lanes))


def visitor_of(request):
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        return 'user:%s' % user.pk
    session = getattr(request, 'session', None)
    key = getattr(session, 'session_key', None)
    return 'session:%s' % _sealed(key) if key else None


def answered_at_once(request, char, scale):
    """Whether a solve of the build's settings now needs no long search: nothing to solve, or remembered as well as scale asks."""
    from chardata.closest_set import current_input
    from chardata.fashion_action import MEMORY, remembered_in_full, settles
    if char.game_version == WAKFU:
        from chardata.wakfu_search import answered
        return answered(char, scale)
    model_input = current_input(request, char)
    if model_input is None:
        return True
    if model_input.aim is None and not settles(MEMORY.get(model_input), scale):
        return False
    return remembered_in_full(request, char, scale)


def queue_open(request, now=None):
    """Whether a search of this visitor can go to the queue: a visitor key and a live lane."""
    return visitor_of(request) is not None and worker_alive(now, 1)


def _open_searches():
    closed = closed_versions()
    searches = LongSearch.objects.all()
    return searches.exclude(char__game_version__in=closed) if closed else searches


def _room_for(char, active, cap, kept=0):
    """Whether one more search of the build's game fits among the active ones under a cap, with kept Wakfu places left free."""
    if active.count() >= cap:
        return False
    return (char.game_version != WAKFU
            or active.filter(char__game_version=WAKFU).count() < cap // WAKFU_PART - kept)


def _long_allowed(char, visitor, address, now):
    """Whether the visitor may start a High or Max search of the build now."""
    longs = _open_searches().filter(scale__gt=1)
    if longs.filter(visitor=visitor, state__in=ACTIVE).exists():
        return False
    if not _room_for(char, longs.filter(state__in=ACTIVE), QUEUE_CAP):
        return False
    day = now - timedelta(days=1)
    if longs.filter(visitor=visitor, created__gte=day).count() >= DAILY_PER_VISITOR:
        return False
    return not (address and longs.filter(address=address, created__gte=day).count()
                >= DAILY_PER_ADDRESS)


def _note_client(ceilings):
    from chardata.rate_limit import note_hit
    from chardata.solver_slots import CLIENT_WINDOW
    for key, _ceiling in ceilings:
        note_hit(key, CLIENT_WINDOW)


def active_search(char):
    return LongSearch.objects.filter(char_id=char.id, state__in=ACTIVE).order_by('id').first()


def queue(request, char, level, scale, kind=SOLVE, args=None):
    """(job, None) with the build's active search or a new one; (None, why) when none is queued.

    A High or Max search the visitor may not start now runs as Standard, and
    its args say shorter."""
    from chardata.fashionista_build_view import _caller
    from chardata.middleware import looks_like_a_robot
    from chardata.search_effort import DEFAULT_EFFORT
    from chardata.solver_slots import BUSY, TOO_MANY, over_solve_limit, solve_ceilings
    visitor = visitor_of(request)
    now = timezone.now()
    expire(now)
    if char.game_version in closed_versions():
        return None, CLOSED
    if visitor is None or not worker_alive(now, 1):
        same = active_search(char)
        if same is not None:
            touch(same, now)
            return same, None
        return None, CLOSED
    address = _caller(request)
    address = '' if address == 'unknown' else _sealed(address)
    args = dict(args or {}, extend=not looks_like_a_robot(request))
    with transaction.atomic():
        LongSearchLease.objects.select_for_update().filter(pk=LEASE_ID).first()
        current = Char.objects.select_for_update().filter(pk=char.pk).first()
        if current is None or current.deleted:
            raise Http404
        same = active_search(char)
        if same is not None:
            LongSearch.objects.filter(pk=same.pk).update(seen=now)
            return same, None
        if scale > 1 and not (worker_alive(now, scale)
                              and _long_allowed(char, visitor, address, now)):
            level, scale = DEFAULT_EFFORT, 1
            args['shorter'] = True
        if (_open_searches().filter(visitor=visitor, state__in=ACTIVE).count()
                >= ACTIVE_PER_VISITOR):
            return None, BUSY
        if scale <= 1:
            ceilings = solve_ceilings(request, char)
            if over_solve_limit(ceilings):
                return None, TOO_MANY
            if not _room_for(char, _open_searches().filter(state__in=ACTIVE, scale__lte=1),
                             STANDARD_QUEUE_CAP, 0 if kind == CHANGE else CHANGE_PLACES):
                return None, BUSY
        job = LongSearch.objects.create(char=char, level=level, scale=scale, visitor=visitor,
                                        address=address, created=now, seen=now, kind=kind,
                                        args=json.dumps(args, sort_keys=True))
    if scale <= 1:
        _note_client(ceilings)
    return job, None


def job_args(job):
    try:
        args = json.loads(job.args) if job.args else {}
    except ValueError:
        args = {}
    return args if isinstance(args, dict) else {}


def latest(char):
    return LongSearch.objects.filter(char=char).order_by('-id').first()


def touch(job, now=None):
    """Notes that a page still waits for an active search, so it does not expire as unseen."""
    now = now or timezone.now()
    if job.state in ACTIVE and now - job.seen > timedelta(seconds=BEAT_SECONDS):
        LongSearch.objects.filter(pk=job.pk).update(seen=now)


#: MySQL deadlock and lock wait timeout: every poll and the worker run the same sweep, the next one ends it
SWEEP_LOCK_ERRORS = (1213, 1205)
#: Times the set and the end of a search are written before such an error stops them
FINISH_TRIES = 3


def _swept(update):
    """Runs one sweep update, skipped when another sweep holds the rows."""
    try:
        with transaction.atomic():
            update()
    except OperationalError as error:
        if not error.args or error.args[0] not in SWEEP_LOCK_ERRORS:
            raise
        logger.info('long search sweep skipped: %s', error.args[0])


def _fail(searches, now):
    _swept(lambda: searches.update(state=LongSearch.FAILED, finished=now))


def _stopped(running, now):
    """Ends running searches whose worker stopped: found at their last beat when their set is on the build, else failed."""
    stored = Q(args__contains=STORED)
    running.update(
        state=Case(When(stored, then=Value(LongSearch.FOUND)), default=Value(LongSearch.FAILED)),
        finished=Case(When(stored, then=F('beat')), default=Value(now)))


def _retry_or_fail(running, now, holder=None, lane=0):
    """Puts running searches whose worker died back in the queue at their place, failing those past MAX_TRIES runs; none when holder lost the lane."""
    if not running.exists():
        return

    def update():
        if not _holds(holder, lane):
            return
        running.filter(tries__lt=MAX_TRIES).exclude(args__contains=STORED).update(
            state=LongSearch.QUEUED, lane=None, started=None, beat=None, seen=now, extended=False)
        _stopped(running, now)
    _swept(update)


def expire(now=None):
    """Retries searches whose worker stopped beating, and fails queued ones nobody waits for or no worker will run."""
    now = now or timezone.now()
    _retry_or_fail(LongSearch.objects.filter(state=LongSearch.RUNNING, beat__lt=now - timedelta(
        seconds=DEAD_SECONDS)), now)
    # The worker that replaces a dead one takes its lane only once the old lease is over
    alive = _alive_lanes(now - timedelta(seconds=DEAD_SECONDS))
    gone = Q(seen__lt=now - timedelta(seconds=UNSEEN_SECONDS))
    if not alive & set(lanes_for(1)):
        gone = Q()
    elif not alive & set(lanes_for(2)):
        gone |= Q(scale__gt=1)
    _fail(LongSearch.objects.filter(gone, state=LongSearch.QUEUED), now)


def _queued_before(job, grace=0):
    """The searches queued before this one, or up to grace seconds after it."""
    until = job.created + timedelta(seconds=grace)
    return Q(created__lt=until) | Q(created=until, id__lt=job.id)


_Row = collections.namedtuple('_Row', 'pk created scale kind state lane started visitor owner game')


def _one_player(row, other):
    return row.visitor == other.visitor or row.owner is not None and row.owner == other.owner


def _kept_apart(row, other):
    """Whether two Wakfu searches never run at once: two full ones, two piece changes, two of one player."""
    return (row.kind == CHANGE) == (other.kind == CHANGE) or _one_player(row, other)


def _row_before(row, other, grace=0):
    return (row.created, row.pk) < (other.created + timedelta(seconds=grace), other.pk)


def _next_row(lane, queued, running, now, ran_wakfu=None, ran_change=None):
    """The queued row the lane starts now by the rules of startable() and _start(); None when there is none."""
    fitting = [row for row in queued if row.scale <= 1 or lane_kinds()[lane] == ANY]
    others = [row for row in fitting if row.game != WAKFU]
    beside = [row for row in running if row.game == WAKFU]
    fulls = [row for row in queued if row.game == WAKFU and row.kind != CHANGE]
    held_for = beside + [row for row in fulls[:1]
                         if now - row.created >= timedelta(seconds=PASS_SECONDS)]
    changes = [row for row in queued if row.game == WAKFU and row.kind == CHANGE
               and not any(_one_player(row, other) for other in held_for)]
    turns = [sort[0] for sort in (changes, fulls) if sort and sort[0] in fitting
             and not any(_kept_apart(sort[0], other) for other in beside)]
    if len(turns) > 1 and (_ran_change_last(lane) if ran_change is None else ran_change):
        turns.reverse()
    place = len(others)
    if turns and others and not (_ran_wakfu_last(lane) if ran_wakfu is None else ran_wakfu):
        first = min(turns, key=lambda row: (row.created, row.pk))
        place = sum(_row_before(row, first, PASS_SECONDS if beside else 0) for row in others)
    for row in others[:place] + turns + others[place:]:
        if row.game != WAKFU or not beside or not any(
                _row_before(other, row, PASS_SECONDS) for other in others):
            return row
    return None


def _in_starting_order(rows, lanes, now):
    """The queued rows in the order the lanes start them, when none joins them and each lasts its usual time."""
    def usual(row):
        return USUAL_CHANGE_SECONDS if row.kind == CHANGE else USUAL_SECONDS * row.scale

    queued = [row for row in rows if row.state == LongSearch.QUEUED]
    running = {row.lane or 0: row for row in rows if row.state == LongSearch.RUNNING}
    ends = {lane: max(0, usual(row) - (now - row.started).total_seconds())
            for lane, row in running.items()}
    free = [lane for lane in sorted(lanes) if lane not in running]
    clock, ran_wakfu, ran_change = 0, {}, {}
    while queued:
        for lane in list(free):
            row = _next_row(lane, queued, running.values(), now + timedelta(seconds=clock),
                            ran_wakfu.get(lane), ran_change.get(lane))
            if row is not None:
                yield row
                queued.remove(row)
                free.remove(lane)
                running[lane], ends[lane] = row, clock + usual(row)
        if not ends:
            return
        clock = min(ends.values())
        for lane in sorted((lane for lane in ends if ends[lane] == clock), reverse=True):
            row = running.pop(lane)
            del ends[lane]
            ran_wakfu[lane] = row.game == WAKFU
            if ran_wakfu[lane]:
                ran_change[lane] = row.kind == CHANGE
            if lane in lanes:
                free.insert(0, lane)


def ahead_of(job):
    """Searches this one waits for on a queue nothing joins: the running ones when none of its lanes is free, and those that start before it. None only for the next one of a free lane."""
    if job.state != LongSearch.QUEUED:
        return 0
    now = timezone.now()
    rows = [_Row(*row) for row in _open_searches().filter(state__in=ACTIVE).order_by(
        'created', 'id').values_list('pk', 'created', 'scale', 'kind', 'state', 'lane', 'started',
                                     'visitor', 'char__owner', 'char__game_version')]
    mine = next((row for row in rows if row.pk == job.pk), None)
    running = [row for row in rows if row.state == LongSearch.RUNNING]
    if mine is None or mine in running:
        return 0
    kinds = lane_kinds()
    lanes = {lane for lane in _alive_lanes(now) if lane < len(kinds)}
    fitting = lanes_for(mine.scale)
    free = lanes & set(fitting) - {row.lane or 0 for row in running}
    queued = [row for row in rows if row not in running]
    if any(_next_row(lane, queued, running, now) == mine for lane in free):
        return 0
    wakfu = mine.game == WAKFU
    beside_full = wakfu and mine.kind != CHANGE and any(
        row.game == WAKFU and row.kind != CHANGE for row in running)
    ahead = sum(wakfu and row.game == WAKFU and _kept_apart(row, mine)
                or not free and (row.lane or 0) in fitting
                and not (beside_full and row.kind == CHANGE) for row in running)
    for row in _in_starting_order(rows, lanes, now):
        if row == mine:
            break
        if wakfu and row.game == WAKFU:
            ahead += (row.kind == CHANGE) == (mine.kind == CHANGE)
        else:
            ahead += row.scale <= 1 or mine.scale > 1 or STANDARD not in kinds
    return max(ahead, 1 if free else 0)


def wakfu_wait(job, now):
    """About how many seconds a full Wakfu search still waits, at the pace of the last ones; None when nothing tells."""
    if WAKFU in closed_versions():
        return None
    fulls = LongSearch.objects.filter(char__game_version=WAKFU).exclude(kind=CHANGE)
    if job.state != LongSearch.QUEUED or not fulls.filter(pk=job.pk).exists():
        return None
    ended = fulls.filter(state__in=DONE).order_by('-finished').values_list(
        'started', 'finished', 'scale')[:PACE_SEARCHES]
    if len(ended) < PACE_LEAST:
        return None
    pace = (sum((finished - started).total_seconds() for started, finished, _scale in ended)
            / sum(scale for _started, _finished, scale in ended))
    left = [pace * scale for scale in fulls.filter(_queued_before(job), state=LongSearch.QUEUED)
            .values_list('scale', flat=True)]
    left += [max(0, pace * scale - (now - started).total_seconds()) for started, scale in
             fulls.filter(state=LongSearch.RUNNING).values_list('started', 'scale')]
    return round(sum(left))


def state_of(job, budget):
    """What the waiting page polls: nothing but the search's progress."""
    from chardata.search_extension import EXTENSION_SECONDS
    now = timezone.now()
    expire(now)
    job.refresh_from_db()
    touch(job, now)
    if job.state in DONE:
        state = 'done'
    else:
        state = job.state
    if job.extended:
        budget += EXTENSION_SECONDS
    facts = {'state': state, 'ahead': ahead_of(job), 'budget': budget, 'elapsed': 0}
    if job.state == LongSearch.RUNNING and job.started is not None:
        facts['elapsed'] = max(0, int((now - job.started).total_seconds()))
    wait = wakfu_wait(job, now)
    if wait is not None:
        facts['wait'] = wait
    return facts


def hold_lease(holder, lane=0):
    """Takes or keeps the lane's lease; False while another worker holds it and beats."""
    now = timezone.now()
    taken = (LongSearchLease.objects.filter(pk=_lease_id(lane))
             .filter(Q(holder=holder) | Q(holder='')
                     | Q(beat__lt=now - timedelta(seconds=DEAD_SECONDS)))
             .update(holder=holder, beat=now))
    if taken:
        return True
    try:
        with transaction.atomic():
            LongSearchLease.objects.create(pk=_lease_id(lane), holder=holder, beat=now)
        return True
    except IntegrityError:
        return False


def _holds(holder, lane):
    """Whether the worker still has the lane, its lease then locked until the transaction ends; True without a holder."""
    return holder is None or LongSearchLease.objects.select_for_update().filter(
        pk=_lease_id(lane), holder=holder).first() is not None


def _wakfu_running():
    return LongSearch.objects.filter(state=LongSearch.RUNNING, char__game_version=WAKFU)


def _same_sort(job):
    """Piece changes for a piece change, full searches for a full one."""
    return Q(kind=CHANGE) if job.kind == CHANGE else ~Q(kind=CHANGE)


def _of_the_players(searches):
    """The searches of the players of these ones, whether queued before or after they signed in."""
    players = list(searches.values_list('visitor', 'char__owner'))
    return (Q(visitor__in=[visitor for visitor, _owner in players])
            | Q(char__owner__in=[owner for _visitor, owner in players if owner is not None]))


def _wakfu_in_the_way(job):
    """The running Wakfu searches this one waits for: one full search and one piece change run at once, of two players."""
    return _wakfu_running().filter(
        _same_sort(job) | _of_the_players(LongSearch.objects.filter(pk=job.pk)))


def _ran_last(lane):
    return _open_searches().filter(lane=lane).exclude(state__in=ACTIVE).order_by('-started')


def _ran_wakfu_last(lane):
    return _ran_last(lane).values_list('char__game_version', flat=True).first() == WAKFU


def _ran_change_last(lane):
    """Whether the lane's last Wakfu search was a piece change."""
    return _ran_last(lane).filter(char__game_version=WAKFU).values_list(
        'kind', flat=True).first() == CHANGE


def _wakfu_in_turn(waiting, lane):
    """The Wakfu searches the lane may start: a piece change, then a full search, the other way round after a change.

    Full searches start in the order they came whatever their level: the Standard lane would
    otherwise run them one after the other while a High or Max one waits. The piece changes of a
    player whose full search is next and waited PASS_SECONDS wait for it."""
    queued = (LongSearch.objects.filter(state=LongSearch.QUEUED, char__game_version=WAKFU)
              .order_by('created', 'id'))
    full = queued.exclude(kind=CHANGE).first()
    changes = queued.filter(kind=CHANGE).exclude(_of_the_players(_wakfu_running()))
    if full is not None and timezone.now() - full.created >= timedelta(seconds=PASS_SECONDS):
        changes = changes.exclude(_of_the_players(LongSearch.objects.filter(pk=full.pk)))
    found = [changes.first(), full]
    if _ran_change_last(lane):
        found.reverse()
    return [job for job in found if job is not None and waiting.filter(pk=job.pk).exists()
            and not _wakfu_in_the_way(job).exists()]


def _waiting(lane):
    waiting = _open_searches().filter(state=LongSearch.QUEUED)
    return waiting.filter(scale__lte=1) if lane_kinds()[lane] == STANDARD else waiting


def startable(lane):
    """The queued searches the lane may start now, in order: the other games oldest first, and the Wakfu ones in their turn.

    While a Wakfu search runs, a second one lets those of the other games pass, for PASS_SECONDS."""
    waiting = _waiting(lane)
    turns = list(waiting.exclude(char__game_version=WAKFU).order_by('created', 'id')[:10])
    if WAKFU in closed_versions():
        return turns
    wakfu = _wakfu_in_turn(waiting, lane)
    if not wakfu or _ran_wakfu_last(lane):
        return turns + wakfu
    grace = timedelta(seconds=PASS_SECONDS if _wakfu_running().exists() else 0)
    due = min((job.created + grace, job.id) for job in wakfu)
    place = sum((job.created, job.id) < due for job in turns)
    return turns[:place] + wakfu + turns[place:]


def _start(job, lane, now, holder=None):
    """Whether the queued search is now the lane's, job then holding this run of it; a Wakfu search never starts beside one in its way, nor beside any before the other games had their turn."""
    is_wakfu = Char.objects.filter(pk=job.char_id, game_version=WAKFU).exists()
    taken = {'state': LongSearch.RUNNING, 'lane': lane, 'started': now, 'beat': now,
             'tries': job.tries + 1}
    with transaction.atomic():
        if not _holds(holder, lane):
            return False
        if is_wakfu:
            LongSearchLease.objects.select_for_update().filter(pk=LEASE_ID).first()
            if _wakfu_in_the_way(job).exists() or _wakfu_running().exists() and _waiting(
                    lane).filter(_queued_before(job, PASS_SECONDS)).exclude(
                    char__game_version=WAKFU).exists():
                return False
        if not LongSearch.objects.filter(pk=job.pk, state=LongSearch.QUEUED,
                                         tries=job.tries).update(**taken):
            return False
        later = list(LongSearch.objects.filter(char_id=job.char_id, state=LongSearch.QUEUED,
                                               id__gt=job.id).values_list('pk', flat=True))
        if later:
            LongSearch.objects.filter(pk__in=later, state=LongSearch.QUEUED).delete()
    for name, value in taken.items():
        setattr(job, name, value)
    return True


def claim_next(lane=0, holder=None):
    """The next queued search the lane runs, now running there; None when there is none, or when holder lost the lane."""
    now = timezone.now()
    expire(now)
    left = Q(lane=lane) | Q(lane__isnull=True) if lane == 0 else Q(lane=lane)
    _retry_or_fail(LongSearch.objects.filter(left, state=LongSearch.RUNNING), now, holder, lane)
    for job in startable(lane):
        if LongSearch.objects.filter(char_id=job.char_id, state__in=ACTIVE,
                                     id__lt=job.id).exists():
            continue
        if _start(job, lane, now, holder):
            return job
    return None


def prune(now=None):
    now = now or timezone.now()
    _open_searches().filter(created__lt=now - timedelta(days=KEPT_DAYS)).exclude(
        state__in=ACTIVE).delete()


def release(holder, job_id=None, lane=0, tries=None):
    """Hands the lane to the next worker, failing the search this one leaves unfinished.

    The lease stays fresh with no holder: the queue keeps its searches while the next worker starts,
    and expires them as usual if none comes."""
    now = timezone.now()
    if job_id is not None:
        running = LongSearch.objects.filter(pk=job_id, state=LongSearch.RUNNING)
        if tries is not None:
            running = running.filter(tries=tries)
        _stopped(running, now)
    LongSearchLease.objects.filter(pk=_lease_id(lane), holder=holder).update(holder='', beat=now)


def boot():
    """At container start no worker runs yet: frees the leases, queues again what was running and drops old rows."""
    now = timezone.now()
    _retry_or_fail(LongSearch.objects.filter(state=LongSearch.RUNNING), now)
    closed = LongSearch.objects.filter(char__game_version__in=closed_versions())
    closed.filter(state=LongSearch.QUEUED).update(state=LongSearch.CHANGED, finished=now)
    LongSearchLease.objects.update(holder='', beat=now)
    prune(now)


class _Session(dict):
    modified = False
    session_key = None


def _stand_in(char):
    """A request for the worker's solve: the build's owner, no cookie, no address."""
    request = HttpRequest()
    request.game_version = char.game_version
    request.session = _Session()
    if char.owner_id:
        request.user = char.owner
    else:
        from chardata.anon_projects import SESSION_KEY
        request.user = AnonymousUser()
        request.session[SESSION_KEY] = {char.game_version: char.pk}
    return request


def this_run(job):
    """The job's row while the run this worker started lasts, nothing once another worker has it."""
    return LongSearch.objects.filter(pk=job.pk, state=LongSearch.RUNNING, tries=job.tries)


def mark_stored(job):
    """Whether this run of the search still lasts, then marked in the transaction that writes its set."""
    return this_run(job).update(args=json.dumps(dict(job_args(job), stored=True), sort_keys=True))


def _written(write):
    """What a short write answers, tried again when MySQL ends it on a deadlock or a lock wait."""
    for left in range(FINISH_TRIES - 1, -1, -1):
        try:
            return write()
        except OperationalError as error:
            if not left or not error.args or error.args[0] not in SWEEP_LOCK_ERRORS:
                raise


def _finish(job, state, failure=''):
    _written(lambda: this_run(job).update(state=state, finished=timezone.now(), failure=failure,
                                          args=job.args))


def _with_note(args, answer):
    """The args of a search, with what the redirect that ends it says after the address."""
    note = (getattr(answer, 'url', None) or '').partition('?')[2]
    return json.dumps(dict(args, note=note) if note else args, sort_keys=True)


def _input_key(char):
    from chardata.closest_set import current_input
    from chardata.fashion_action import search_turn
    from chardata.presets import guard_plan
    if char.game_version == WAKFU:
        from chardata.wakfu_search import key_now
        return key_now(char)
    model_input = current_input(_stand_in(char), char)
    return None if model_input is None else (
        model_input.cache_key(), search_turn(char), guard_plan(char), char.weapon_forge)


def _unchanged(job, char, key, current):
    """Whether the build is still the one the job started on: there, same owner, same solve input, best turn, safeguard and forge, job still in this run."""
    if current is None or current.deleted or current.owner_id != char.owner_id:
        return False
    if not this_run(job).exists():
        return False
    return key is not None and _input_key(current) == key


def _scale_now(job, char):
    """The scale the job's solve runs at: less than Standard for a Wakfu one others wait behind."""
    if (char.game_version == WAKFU and job.scale <= 1 and LongSearch.objects.filter(
            state=LongSearch.QUEUED, char__game_version=WAKFU).exclude(kind=CHANGE).exists()):
        return SHARED_SCALE
    return job.scale


def _solve(job, request, char, args, store, fresh):
    """The job's solve, by kind, answered like the request that ran it before: a redirect."""
    from chardata import fashion_action
    from chardata.closest_set import current_input, input_mark
    if char.game_version == WAKFU and job.kind != SOLVE:
        from chardata.wakfu_solution_view import run_queued
        return run_queued(job.kind, char, args, store)
    if job.kind == CONTINUE:
        saved = fashion_action.continue_stored_search(
            request, char, fashion_action.deadline_in(fashion_action.GUARD_BUDGET_SECONDS),
            lambda: mark_stored(job))
        if saved:
            return fashion_action._to_the_set(request, char)
        if saved is False or not fashion_action.starts_afresh(
                char, read_char_blob(char.minimal_solution, None, 'minimal_solution', char)):
            return LongSearch.CHANGED
    if job.kind == CLOSEST:
        model_input = current_input(request, char)
        if model_input is None:
            return None
        if args.get('input') == input_mark(char, model_input):
            return fashion_action.closest_search(
                request, char, model_input, args,
                fashion_action.deadline_in(fashion_action.GUARD_BUDGET_SECONDS), store=store)
    with fashion_action.longer_search(_scale_now(job, char)):
        return fashion_action._fashion(request, char.id, char, bool(args.get('spells')),
                                       args.get('seed'), store=store, fresh=fresh,
                                       level=job.level, worker=getattr(job, 'worker_beat', None))


def _failures_key(char):
    """The session entry the failure page of the build's game reads."""
    if char.game_version == WAKFU:
        from chardata.wakfu_solution_view import FAILURES
        return FAILURES
    from chardata.closest_set import SESSION_KEY
    return SESSION_KEY


def free_other_versions(version):
    """Drops the pooled models and item structures of every version but this one and the default."""
    from fashionistapulp.game_versions import DEFAULT_VERSION
    from fashionistapulp.model_pool import drop_models_except
    from fashionistapulp.structure import drop_structures_except
    kept = {DEFAULT_VERSION, version}
    drop_models_except(kept)
    if not drop_structures_except(kept):
        return
    encyclopedia = sys.modules.get('chardata.encyclopedia_view')
    if encyclopedia is not None:
        # Those caches are keyed on id(structure), which a new structure can reuse
        encyclopedia.forget_structure_caches()
    gc.collect()
    _give_back_freed_memory()


def _give_back_freed_memory():
    try:
        ctypes.CDLL('libc.so.6').malloc_trim(0)
    except (OSError, AttributeError):
        pass


def run(job, free_versions=False):
    """Solves the job's build with its scale, then stores the outcome on the job, unless the build changed meanwhile."""
    from chardata.fashion_action import _store_set
    from chardata.search_extension import extend
    from chardata.util import version_reverse
    from fashionistapulp.structure import set_current_game_version
    if not this_run(job).exists():
        return
    char = Char.objects.filter(pk=job.char_id).select_related('owner').first()
    if char is None or char.deleted or char.game_version in closed_versions():
        _finish(job, LongSearch.CHANGED)
        return
    request = _stand_in(char)
    set_current_game_version(char.game_version)
    if free_versions:
        free_other_versions(char.game_version)
    args = job_args(job)
    dropped = []
    stored = []
    fresh = []

    def store(_stale, stats, result, replacing=None, answer=None):
        marked = _with_note(dict(args, stored=True), answer)

        def write_set():
            with transaction.atomic():
                current = Char.objects.select_for_update().filter(pk=char.pk).first()
                if (not _unchanged(job, char, key, current)
                        or replacing is not None and bytes(current.minimal_solution) != replacing
                        or not this_run(job).update(args=marked)):
                    return False
                if char.game_version == WAKFU:
                    from chardata.wakfu_search import write
                    write(current, result)
                else:
                    _store_set(current, stats, result)
                return True

        if not _written(write_set):
            dropped.append(char.pk)
            return False
        job.args = marked
        stored.append(result)
        return True

    try:
        key = _input_key(char)
        response = _solve(job, request, char, args, store, fresh)
    except Exception:
        logger.exception('the long search of char %s failed', char.id)
        _written(lambda: _stopped(this_run(job), timezone.now()))
        return
    target = (getattr(response, 'url', None) or '').partition('?')[0]
    job.args = _with_note(job_args(job), response)
    if dropped or response == LongSearch.CHANGED:
        logger.info('the build of char %s changed during its long search, which is dropped',
                    char.id)
        _finish(job, LongSearch.CHANGED)
    elif target in (version_reverse(request, 'solution_2', char.id),
                    version_reverse(request, 'spells', char.id)):
        if (job.kind == SOLVE and job.scale <= 1 and args.get('extend')
                and stored and any(stored[-1] is result for result in fresh)):
            try:
                extend(job, request, char)
            except Exception:
                logger.exception('the extra search of char %s failed; the stored set stays',
                                 char.id)
        _finish(job, LongSearch.FOUND)
    elif target == version_reverse(request, 'infeasible', char.id):
        current = Char.objects.filter(pk=char.pk).first()
        if not _unchanged(job, char, key, current):
            _finish(job, LongSearch.CHANGED)
            return
        entry = (request.session.get(_failures_key(char)) or {}).get(str(char.id))
        try:
            failure = json.dumps(entry) if entry else ''
        except (TypeError, ValueError):
            failure = ''
        _finish(job, LongSearch.NO_SET, failure)
    else:
        _finish(job, LongSearch.FAILED)


def without_set(char):
    """The build's last search when it gave no set; one for the closest set decides nothing."""
    job = LongSearch.objects.filter(char=char).exclude(kind=CLOSEST).order_by('-id').first()
    return job if job is not None and job.state == LongSearch.NO_SET else None


def hand_failure_to(request, char, job):
    """Puts the job's failure on this visitor's session, where the failure page reads it."""
    from chardata.closest_set import KEPT_SECONDS
    try:
        entry = json.loads(job.failure) if job.failure else None
    except ValueError:
        entry = None
    session = getattr(request, 'session', None)
    if not isinstance(entry, dict) or session is None:
        return
    entry['expires'] = time.time() + KEPT_SECONDS
    failures_key = _failures_key(char)
    failures = dict(session.get(failures_key) or {})
    failures[str(char.id)] = entry
    session[failures_key] = failures


def cap_seconds(job):
    from chardata.fashion_action import CLOSEST_RESERVE_SECONDS, GUARD_BUDGET_SECONDS
    from chardata.search_extension import EXTENSION_SECONDS
    extra = 0
    if job.kind == SOLVE:
        extra = EXTENSION_SECONDS if job.scale <= 1 else CLOSEST_RESERVE_SECONDS
    return job.scale * GUARD_BUDGET_SECONDS + CAP_MARGIN_SECONDS + extra


def _solver_children():
    """This process's children, the solver runs under way; Linux only, empty elsewhere."""
    me = str(os.getpid())
    try:
        names = os.listdir('/proc')
    except OSError:
        return []
    found = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open('/proc/%s/stat' % name) as handle:
                fields = handle.read().rsplit(')', 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(fields) > 1 and fields[1] == me:
            found.append(int(name))
    return found


def stop_solver():
    for pid in _solver_children():
        try:
            os.kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
        except OSError:
            pass


class _Beat(threading.Thread):
    """Keeps the job and the lease alive while the search runs, and ends a search that overruns its cap."""

    def __init__(self, holder, job, clock=time.monotonic):
        super().__init__(daemon=True)
        self.holder = holder
        self.job_id = job.pk
        self.tries = job.tries
        self.lane = job.lane or 0
        self.clock = clock
        self.ends = clock() + cap_seconds(job)
        self.done = threading.Event()
        self.cancelled = threading.Event()

    def run(self):
        try:
            while not self.done.wait(BEAT_SECONDS):
                if not self.tick():
                    return
        finally:
            connection.close()

    def tick(self):
        """One beat; False once the search overran its cap, which fails it, stops the solver and ends the process."""
        if self.clock() > self.ends:
            self.overrun()
            return False
        try:
            now = timezone.now()
            mine = LongSearch.objects.filter(pk=self.job_id, tries=self.tries,
                                             state=LongSearch.RUNNING)
            if not mine.update(beat=now) and not mine.exists():
                # Deleted with its account, queued or run again: the other lanes no longer see it run
                self.cancelled.set()
                stop_solver()
            LongSearchLease.objects.filter(pk=_lease_id(self.lane),
                                           holder=self.holder).update(beat=now)
        except Exception:
            logger.warning('the long search beat failed', exc_info=True)
            connection.close()
        return True

    def overrun(self):
        logger.error('the long search %s overran its cap, the worker stops', self.job_id)
        try:
            release(self.holder, self.job_id, self.lane, self.tries)
        except Exception:
            logger.warning('the overrun long search could not be failed', exc_info=True)
        stop_solver()
        os._exit(EXIT_OVERRUN)


def _record_threads(job, granted):
    """Stores on job the most CBC threads one of its solves was given."""
    if not granted:
        return
    try:
        LongSearch.objects.filter(pk=job.pk, tries=job.tries).update(threads=max(granted))
    except Exception:
        logger.warning('the threads of a long search could not be stored', exc_info=True)


class PlannedStop(SystemExit):
    """The supervisor asked the lane to stop."""


def work_once(holder, lane=0, free_versions=False):
    """Runs the lane's next queued search if this worker holds the lane's lease; True when one ran."""
    close_old_connections()
    if lane >= len(lane_kinds()) or not hold_lease(holder, lane):
        return False
    job = claim_next(lane, holder)
    if job is None:
        prune()
        return False
    from chardata import solver_threads
    from chardata.search_effort import threads_of
    from fashionistapulp import lpproblem
    beat = _Beat(holder, job)
    job.worker_beat = beat
    beat.start()
    ended = stopping = False
    try:
        with lpproblem.threads_for(threads_of(job.level), solver_threads.take) as granted:
            run(job, free_versions)
        ended = True
        _record_threads(job, granted)
    except PlannedStop:
        stopping = True
        raise
    finally:
        beat.done.set()
        beat.join()
        if not ended:
            stop_solver()
            if stopping:
                _retry_or_fail(this_run(job), timezone.now(), holder, lane)
                release(holder, lane=lane)
            else:
                release(holder, job.pk, lane, job.tries)
        close_old_connections()
    return True
