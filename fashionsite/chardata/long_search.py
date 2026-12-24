# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every solver search: queued in the database, run by the long_search_worker command, one process per lane."""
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
from django.db.models import F, Q
from django.http import HttpRequest
from django.utils import timezone
from django.utils.crypto import salted_hmac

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
#: Searches of one visitor waiting or running at once
ACTIVE_PER_VISITOR = 3
#: Runs a search gets when its worker dies under it, then it fails
MAX_TRIES = 2
#: Seconds a search may run past its budget before the worker fails it and exits
CAP_MARGIN_SECONDS = 60
EXIT_OVERRUN = 3

ACTIVE = (LongSearch.QUEUED, LongSearch.RUNNING)
DONE = (LongSearch.FOUND, LongSearch.NO_SET)
ENDED = (LongSearch.FAILED, LongSearch.CHANGED)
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
    if model_input.aim is not None:
        return remembered_in_full(request, char, scale)
    return settles(MEMORY.get(model_input), scale)


def queue_open(request, now=None):
    """Whether a search of this visitor can go to the queue: a visitor key and a live lane."""
    return visitor_of(request) is not None and worker_alive(now, 1)


def _room_for(char, active, cap):
    """Whether one more search of the build's game fits among the active ones under a cap."""
    if active.count() >= cap:
        return False
    return (char.game_version != WAKFU
            or active.filter(char__game_version=WAKFU).count() < cap // WAKFU_PART)


def _long_allowed(char, visitor, address, now):
    """Whether the visitor may start a High or Max search of the build now."""
    longs = LongSearch.objects.filter(scale__gt=1)
    if longs.filter(visitor=visitor, state__in=ACTIVE).exists():
        return False
    if not _room_for(char, longs.filter(state__in=ACTIVE), QUEUE_CAP):
        return False
    day = now - timedelta(days=1)
    if longs.filter(visitor=visitor, created__gte=day).count() >= DAILY_PER_VISITOR:
        return False
    return not (address and longs.filter(address=address, created__gte=day).count()
                >= DAILY_PER_ADDRESS)


def _over_client_ceilings(request):
    from chardata.rate_limit import hits
    from chardata.solver_slots import CLIENT_WINDOW, _client_ceilings
    return any(hits(key, CLIENT_WINDOW) >= ceiling for key, ceiling in _client_ceilings(request))


def _note_client(request):
    from chardata.rate_limit import note_hit
    from chardata.solver_slots import CLIENT_WINDOW, _client_ceilings
    for key, _ceiling in _client_ceilings(request):
        note_hit(key, CLIENT_WINDOW)


def queue(request, char, level, scale, kind=SOLVE, args=None):
    """(job, None) with the build's active search or a new one; (None, why) when none is queued.

    A High or Max search the visitor may not start now runs as Standard, and
    its args say shorter."""
    from chardata.fashionista_build_view import _caller
    from chardata.middleware import looks_like_a_robot
    from chardata.search_effort import DEFAULT_EFFORT
    from chardata.solver_slots import BUSY, TOO_MANY
    visitor = visitor_of(request)
    now = timezone.now()
    expire(now)
    if visitor is None or not worker_alive(now, 1):
        return None, CLOSED
    address = _caller(request)
    address = '' if address == 'unknown' else _sealed(address)
    args = dict(args or {}, extend=not looks_like_a_robot(request))
    with transaction.atomic():
        LongSearchLease.objects.select_for_update().filter(pk=LEASE_ID).first()
        Char.objects.select_for_update().filter(pk=char.pk).first()
        same = LongSearch.objects.filter(char=char, state__in=ACTIVE).order_by('id').first()
        if same is not None:
            LongSearch.objects.filter(pk=same.pk).update(seen=now)
            return same, None
        if scale > 1 and not (worker_alive(now, scale)
                              and _long_allowed(char, visitor, address, now)):
            level, scale = DEFAULT_EFFORT, 1
            args['shorter'] = True
        if (LongSearch.objects.filter(visitor=visitor, state__in=ACTIVE).count()
                >= ACTIVE_PER_VISITOR):
            return None, BUSY
        if scale <= 1:
            if _over_client_ceilings(request):
                return None, TOO_MANY
            if not _room_for(char, LongSearch.objects.filter(state__in=ACTIVE, scale__lte=1),
                             STANDARD_QUEUE_CAP):
                return None, BUSY
        job = LongSearch.objects.create(char=char, level=level, scale=scale, visitor=visitor,
                                        address=address, created=now, seen=now, kind=kind,
                                        args=json.dumps(args, sort_keys=True))
    if scale <= 1:
        _note_client(request)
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


def _retry_or_fail(running, now):
    """Puts running searches whose worker died back in the queue at their place, failing those past MAX_TRIES runs."""
    def update():
        running.filter(tries__lt=MAX_TRIES).update(
            state=LongSearch.QUEUED, lane=None, started=None, beat=None, seen=now, extended=False)
        running.update(state=LongSearch.FAILED, finished=now)
    _swept(update)


def expire(now=None):
    """Retries searches whose worker stopped beating, and fails queued ones nobody waits for or no worker will run."""
    now = now or timezone.now()
    _retry_or_fail(LongSearch.objects.filter(state=LongSearch.RUNNING, beat__lt=now - timedelta(
        seconds=DEAD_SECONDS)), now)
    alive = _alive_lanes(now)
    gone = Q(seen__lt=now - timedelta(seconds=UNSEEN_SECONDS))
    if not alive & set(lanes_for(1)):
        gone = Q()
    elif not alive & set(lanes_for(2)):
        gone |= Q(scale__gt=1)
    _fail(LongSearch.objects.filter(gone, state=LongSearch.QUEUED), now)


def ahead_of(job):
    """Searches that start before this one: those queued earlier for the same lanes, and the running ones when none of its lanes is free."""
    if job.state != LongSearch.QUEUED:
        return 0
    kinds = lane_kinds()
    mine = lanes_for(job.scale)
    earlier = LongSearch.objects.filter(
        Q(created__lt=job.created) | Q(created=job.created, id__lt=job.id),
        state=LongSearch.QUEUED)
    wakfu = earlier.filter(char__game_version=WAKFU).count()
    others = earlier.exclude(char__game_version=WAKFU)
    if job.scale <= 1 and STANDARD in [kinds[lane] for lane in mine]:
        others = others.filter(scale__lte=1)
    others = others.count()
    wakfu_runs = _wakfu_running().count()
    mine_is_wakfu = Char.objects.filter(pk=job.char_id, game_version=WAKFU).exists()
    if not mine_is_wakfu:
        # One Wakfu search runs at a time and the lane that ended it takes another game next
        wakfu = min(wakfu, others if wakfu_runs else others + 1)
    ahead = wakfu + others
    running = LongSearch.objects.filter(Q(lane__in=mine) | Q(lane__isnull=True),
                                        state=LongSearch.RUNNING)
    busy = set(running.values_list('lane', flat=True))
    alive = _alive_lanes()
    if not [lane for lane in mine if lane in alive and lane not in busy]:
        ahead += running.count()
        if mine_is_wakfu:
            ahead += _wakfu_running().exclude(pk__in=list(running.values_list('pk', flat=True))).count()
    elif mine_is_wakfu:
        ahead += wakfu_runs
    return ahead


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


def _wakfu_running():
    return LongSearch.objects.filter(state=LongSearch.RUNNING, char__game_version=WAKFU)


def _ran_wakfu_last(lane):
    last = (LongSearch.objects.filter(lane=lane).exclude(state__in=ACTIVE)
            .order_by('-started').values_list('char__game_version', flat=True).first())
    return last == WAKFU


def _in_turn(waiting, lane):
    """The searches the lane may start, in order: the other games oldest first, and the oldest Wakfu one while none runs.

    Wakfu searches start in the order they came whatever their level: the Standard lane would
    otherwise run them one after the other while a High or Max one waits."""
    turns = list(waiting.exclude(char__game_version=WAKFU).order_by('created', 'id')[:10])
    wakfu = (LongSearch.objects.filter(state=LongSearch.QUEUED, char__game_version=WAKFU)
             .order_by('created', 'id').first())
    if wakfu is None or _wakfu_running().exists() or not waiting.filter(pk=wakfu.pk).exists():
        return turns
    turns.append(wakfu)
    if not _ran_wakfu_last(lane):
        turns.sort(key=lambda job: (job.created, job.id))
    return turns


def _start(job, lane, now):
    """Whether the queued search is now the lane's; a second Wakfu search never starts beside a running one."""
    is_wakfu = Char.objects.filter(pk=job.char_id, game_version=WAKFU).exists()
    with transaction.atomic():
        if is_wakfu:
            LongSearchLease.objects.select_for_update().filter(pk=LEASE_ID).first()
            if _wakfu_running().exists():
                return False
        return bool(LongSearch.objects.filter(pk=job.pk, state=LongSearch.QUEUED).update(
            state=LongSearch.RUNNING, lane=lane, started=now, beat=now, tries=F('tries') + 1))


def claim_next(lane=0):
    """The next queued search the lane runs, now running there; None when there is none. Only the lane's lease holder calls it."""
    now = timezone.now()
    expire(now)
    left = Q(lane=lane) | Q(lane__isnull=True) if lane == 0 else Q(lane=lane)
    _retry_or_fail(LongSearch.objects.filter(left, state=LongSearch.RUNNING), now)
    waiting = LongSearch.objects.filter(state=LongSearch.QUEUED)
    if lane_kinds()[lane] == STANDARD:
        waiting = waiting.filter(scale__lte=1)
    for job in _in_turn(waiting, lane):
        if LongSearch.objects.filter(char_id=job.char_id, state__in=ACTIVE,
                                     id__lt=job.id).exists():
            continue
        if _start(job, lane, now):
            LongSearch.objects.filter(char_id=job.char_id, state=LongSearch.QUEUED,
                                      id__gt=job.id).delete()
            job.refresh_from_db()
            return job
    return None


def prune(now=None):
    now = now or timezone.now()
    LongSearch.objects.filter(created__lt=now - timedelta(days=KEPT_DAYS)).exclude(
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
        running.update(state=LongSearch.FAILED, finished=now)
    LongSearchLease.objects.filter(pk=_lease_id(lane), holder=holder).update(holder='', beat=now)


def boot():
    """At container start no worker runs yet: frees the leases, queues again what was running and drops old rows."""
    now = timezone.now()
    _retry_or_fail(LongSearch.objects.filter(state=LongSearch.RUNNING), now)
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


def _finish(job, state, failure=''):
    LongSearch.objects.filter(pk=job.pk, state=LongSearch.RUNNING, tries=job.tries).update(
        state=state, finished=timezone.now(), failure=failure)


def _input_key(char):
    from chardata.closest_set import current_input
    from chardata.fashion_action import search_turn
    if char.game_version == WAKFU:
        from chardata.wakfu_search import key_now
        return key_now(char)
    model_input = current_input(_stand_in(char), char)
    return None if model_input is None else (model_input.cache_key(), search_turn(char))


def _unchanged(job, char, key, current):
    """Whether the build is still the one the job started on: there, same owner, same solve input and best turn, job still in this run."""
    if current is None or current.deleted or current.owner_id != char.owner_id:
        return False
    if not LongSearch.objects.filter(pk=job.pk, state=LongSearch.RUNNING,
                                     tries=job.tries).exists():
        return False
    return key is not None and _input_key(current) == key


def _solve(job, request, char, args, store, fresh):
    """The job's solve, by kind, answered like the request that ran it before: a redirect."""
    from chardata import fashion_action
    from chardata.closest_set import current_input
    if char.game_version == WAKFU and job.kind != SOLVE:
        from chardata.wakfu_solution_view import run_queued
        return run_queued(job.kind, char, args, store)
    if job.kind == CONTINUE:
        fashion_action.continue_stored_search(
            request, char, fashion_action.deadline_in(fashion_action.GUARD_BUDGET_SECONDS))
        return fashion_action._to_the_set(request, char)
    if job.kind == CLOSEST:
        model_input = current_input(request, char)
        if model_input is None:
            return None
        return fashion_action.closest_search(
            request, char, model_input, args,
            fashion_action.deadline_in(fashion_action.GUARD_BUDGET_SECONDS), store=store)
    with fashion_action.longer_search(job.scale):
        return fashion_action._fashion(request, char.id, char, bool(args.get('spells')),
                                       args.get('seed'), store=store, fresh=fresh)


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
    claimed = LongSearch.objects.filter(pk=job.pk).values_list('tries', flat=True).first()
    if claimed is None:
        return
    job.tries = claimed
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

    def store(_stale, stats, result, replacing=None):
        with transaction.atomic():
            current = Char.objects.select_for_update().filter(pk=char.pk).first()
            if (not _unchanged(job, char, key, current)
                    or replacing is not None and bytes(current.minimal_solution) != replacing):
                dropped.append(char.pk)
                return False
            if char.game_version == WAKFU:
                from chardata.wakfu_search import write
                write(current, result)
            else:
                _store_set(current, stats, result)
            stored.append(result)
            return True

    try:
        key = _input_key(char)
        response = _solve(job, request, char, args, store, fresh)
    except Exception:
        logger.exception('the long search of char %s failed', char.id)
        _finish(job, LongSearch.FAILED)
        return
    target, _, note = (getattr(response, 'url', None) or '').partition('?')
    if note:
        LongSearch.objects.filter(pk=job.pk).update(
            args=json.dumps(dict(args, note=note), sort_keys=True))
    if dropped:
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
    from chardata.fashion_action import GUARD_BUDGET_SECONDS
    from chardata.search_extension import EXTENSION_SECONDS
    extra = EXTENSION_SECONDS if job.scale <= 1 and job.kind == SOLVE else 0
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
            beats = LongSearch.objects.filter(pk=self.job_id, state=LongSearch.RUNNING).update(
                beat=now)
            if not beats and not LongSearch.objects.filter(pk=self.job_id).exists():
                # Deleted with its account: the other lanes no longer see it run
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
        LongSearch.objects.filter(pk=job.pk).update(threads=max(granted))
    except Exception:
        logger.warning('the threads of a long search could not be stored', exc_info=True)


def work_once(holder, lane=0, free_versions=False):
    """Runs the lane's next queued search if this worker holds the lane's lease; True when one ran."""
    close_old_connections()
    if lane >= len(lane_kinds()) or not hold_lease(holder, lane):
        return False
    job = claim_next(lane)
    if job is None:
        prune()
        return False
    from chardata import solver_threads
    from chardata.search_effort import threads_of
    from fashionistapulp import lpproblem
    beat = _Beat(holder, job)
    beat.start()
    ended = False
    try:
        with lpproblem.threads_for(threads_of(job.level), solver_threads.take) as granted:
            run(job, free_versions)
        ended = True
        _record_threads(job, granted)
    finally:
        beat.done.set()
        beat.join()
        if not ended:
            stop_solver()
            release(holder, job.pk, lane, job.tries)
        close_old_connections()
    return True
