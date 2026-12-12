# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""High and Max searches: queued in the database, run one at a time by the long_search_worker command."""
import json
import logging
import os
import signal
import threading
import time
from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.db import (IntegrityError, OperationalError, close_old_connections, connection,
                       transaction)
from django.db.models import Q
from django.http import HttpRequest
from django.utils import timezone
from django.utils.crypto import salted_hmac

from chardata.models import Char, LongSearch, LongSearchLease

logger = logging.getLogger(__name__)

BEAT_SECONDS = 10
#: A running search or a worker lease without a beat for this long is dead
DEAD_SECONDS = 90
#: A queued search no page asked about for this long is dropped
UNSEEN_SECONDS = 600
KEPT_DAYS = 2
#: Searches one visitor and one address may start per day; one queued or running at a time
DAILY_PER_VISITOR = 40
DAILY_PER_ADDRESS = 150
#: With this many searches waiting or running, a new one solves in the request like Standard
QUEUE_CAP = 10
#: Seconds a search may run past its budget before the worker fails it and exits
CAP_MARGIN_SECONDS = 60
EXIT_OVERRUN = 3

ACTIVE = (LongSearch.QUEUED, LongSearch.RUNNING)
DONE = (LongSearch.FOUND, LongSearch.NO_SET)
ENDED = (LongSearch.FAILED, LongSearch.CHANGED)
LEASE_ID = 1


def _sealed(value):
    """A keyed digest of a session key or an address, so the table never holds the raw value."""
    return salted_hmac('chardata.long_search', value, algorithm='sha256').hexdigest()


def worker_alive(now=None):
    now = now or timezone.now()
    return LongSearchLease.objects.filter(
        pk=LEASE_ID, beat__gte=now - timedelta(seconds=DEAD_SECONDS)).exists()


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
    from chardata.fashion_action import MEMORY, settles
    model_input = current_input(request, char)
    if model_input is None:
        return True
    return settles(MEMORY.get(model_input), scale)


def enqueue(request, char, level, scale):
    """The build's queued or running search, a new one, or None when the visitor may not start one now."""
    from chardata.fashionista_build_view import _caller
    visitor = visitor_of(request)
    if scale <= 1 or visitor is None:
        return None
    now = timezone.now()
    expire(now)
    if not worker_alive(now):
        return None
    with transaction.atomic():
        LongSearchLease.objects.select_for_update().filter(pk=LEASE_ID).first()
        Char.objects.select_for_update().filter(pk=char.pk).first()
        same = LongSearch.objects.filter(char=char, state__in=ACTIVE).order_by('id').first()
        if same is not None:
            LongSearch.objects.filter(pk=same.pk).update(seen=now)
            return same
        if LongSearch.objects.filter(visitor=visitor, state__in=ACTIVE).exists():
            return None
        if LongSearch.objects.filter(state__in=ACTIVE).count() >= QUEUE_CAP:
            return None
        day = now - timedelta(days=1)
        if (LongSearch.objects.filter(visitor=visitor, created__gte=day).count()
                >= DAILY_PER_VISITOR):
            return None
        address = _caller(request)
        address = '' if address == 'unknown' else _sealed(address)
        if address and (LongSearch.objects.filter(address=address, created__gte=day).count()
                        >= DAILY_PER_ADDRESS):
            return None
        return LongSearch.objects.create(char=char, level=level, scale=scale, visitor=visitor,
                                         address=address, created=now, seen=now)


def latest(char):
    return LongSearch.objects.filter(char=char).order_by('-id').first()


def touch(job, now=None):
    """Notes that a page still waits for an active search, so it does not expire as unseen."""
    now = now or timezone.now()
    if job.state in ACTIVE and now - job.seen > timedelta(seconds=BEAT_SECONDS):
        LongSearch.objects.filter(pk=job.pk).update(seen=now)


#: MySQL deadlock and lock wait timeout: every poll and the worker run the same sweep, the next one ends it
SWEEP_LOCK_ERRORS = (1213, 1205)


def _fail(searches, now):
    try:
        with transaction.atomic():
            searches.update(state=LongSearch.FAILED, finished=now)
    except OperationalError as error:
        if not error.args or error.args[0] not in SWEEP_LOCK_ERRORS:
            raise
        logger.info('long search sweep skipped: %s', error.args[0])


def expire(now=None):
    """Marks searches whose worker stopped beating, and queued ones nobody waits for or no worker will run, as failed."""
    now = now or timezone.now()
    _fail(LongSearch.objects.filter(state=LongSearch.RUNNING, beat__lt=now - timedelta(
        seconds=DEAD_SECONDS)), now)
    queued = LongSearch.objects.filter(state=LongSearch.QUEUED)
    if worker_alive(now):
        queued = queued.filter(seen__lt=now - timedelta(seconds=UNSEEN_SECONDS))
    _fail(queued, now)


def ahead_of(job):
    """Searches that run before this one: the running one and those queued earlier."""
    if job.state != LongSearch.QUEUED:
        return 0
    return LongSearch.objects.filter(
        Q(state=LongSearch.RUNNING)
        | Q(state=LongSearch.QUEUED, created__lt=job.created)
        | Q(state=LongSearch.QUEUED, created=job.created, id__lt=job.id)).count()


def state_of(job, budget):
    """What the waiting page polls: nothing but the search's progress."""
    now = timezone.now()
    expire(now)
    job.refresh_from_db()
    touch(job, now)
    if job.state in DONE:
        state = 'done'
    else:
        state = job.state
    facts = {'state': state, 'ahead': ahead_of(job), 'budget': budget, 'elapsed': 0}
    if job.state == LongSearch.RUNNING and job.started is not None:
        facts['elapsed'] = max(0, int((now - job.started).total_seconds()))
    return facts


def hold_lease(holder):
    """Takes or keeps the worker lease; False while another worker holds it and beats."""
    now = timezone.now()
    taken = (LongSearchLease.objects.filter(pk=LEASE_ID)
             .filter(Q(holder=holder) | Q(holder='')
                     | Q(beat__lt=now - timedelta(seconds=DEAD_SECONDS)))
             .update(holder=holder, beat=now))
    if taken:
        return True
    try:
        with transaction.atomic():
            LongSearchLease.objects.create(pk=LEASE_ID, holder=holder, beat=now)
        return True
    except IntegrityError:
        return False


def claim_next():
    """The oldest queued search, now running; None when the queue is empty. Only the lease holder calls it."""
    now = timezone.now()
    expire(now)
    LongSearch.objects.filter(state=LongSearch.RUNNING).update(state=LongSearch.FAILED,
                                                               finished=now)
    for job in LongSearch.objects.filter(state=LongSearch.QUEUED).order_by('created', 'id')[:5]:
        if LongSearch.objects.filter(char_id=job.char_id, state__in=ACTIVE,
                                     id__lt=job.id).exists():
            continue
        if LongSearch.objects.filter(pk=job.pk, state=LongSearch.QUEUED).update(
                state=LongSearch.RUNNING, started=now, beat=now):
            LongSearch.objects.filter(char_id=job.char_id, state=LongSearch.QUEUED,
                                      id__gt=job.id).delete()
            job.refresh_from_db()
            return job
    return None


def prune(now=None):
    now = now or timezone.now()
    LongSearch.objects.filter(created__lt=now - timedelta(days=KEPT_DAYS)).exclude(
        state__in=ACTIVE).delete()


def release(holder, job_id=None):
    """Hands the queue to the next worker, failing the search this one leaves unfinished.

    The lease stays fresh with no holder: the queue keeps its searches while the next worker starts,
    and expires them as usual if none comes."""
    now = timezone.now()
    if job_id is not None:
        LongSearch.objects.filter(pk=job_id, state=LongSearch.RUNNING).update(
            state=LongSearch.FAILED, finished=now)
    LongSearchLease.objects.filter(pk=LEASE_ID, holder=holder).update(holder='', beat=now)


def boot():
    """At container start no worker runs yet: frees the lease, fails what was running and drops old rows."""
    now = timezone.now()
    LongSearch.objects.filter(state=LongSearch.RUNNING).update(state=LongSearch.FAILED,
                                                               finished=now)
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
    LongSearch.objects.filter(pk=job.pk, state=LongSearch.RUNNING).update(
        state=state, finished=timezone.now(), failure=failure)


def _input_key(char):
    from chardata.closest_set import current_input
    model_input = current_input(_stand_in(char), char)
    return None if model_input is None else model_input.cache_key()


def _unchanged(job, char, key, current):
    """Whether the build is still the one the job started on: there, same owner, same solve input, job still running."""
    if current is None or current.deleted or current.owner_id != char.owner_id:
        return False
    if not LongSearch.objects.filter(pk=job.pk, state=LongSearch.RUNNING).exists():
        return False
    return key is not None and _input_key(current) == key


def run(job):
    """Solves the job's build with its scale, then stores the outcome on the job, unless the build changed meanwhile."""
    from chardata.closest_set import SESSION_KEY
    from chardata.fashion_action import _fashion, _store_set, longer_search
    from chardata.util import version_reverse
    from fashionistapulp.structure import set_current_game_version
    char = Char.objects.filter(pk=job.char_id).select_related('owner').first()
    if char is None or char.deleted:
        _finish(job, LongSearch.CHANGED)
        return
    request = _stand_in(char)
    set_current_game_version(char.game_version)
    dropped = []

    def store(_stale, stats, result):
        with transaction.atomic():
            current = Char.objects.select_for_update().filter(pk=char.pk).first()
            if not _unchanged(job, char, key, current):
                dropped.append(char.pk)
                return
            _store_set(current, stats, result)

    try:
        key = _input_key(char)
        with longer_search(job.scale):
            response = _fashion(request, char.id, char, False, None, store=store)
    except Exception:
        logger.exception('the long search of char %s failed', char.id)
        _finish(job, LongSearch.FAILED)
        return
    target = getattr(response, 'url', None)
    if dropped:
        logger.info('the build of char %s changed during its long search, which is dropped',
                    char.id)
        _finish(job, LongSearch.CHANGED)
    elif target == version_reverse(request, 'solution_2', char.id):
        _finish(job, LongSearch.FOUND)
    elif target == version_reverse(request, 'infeasible', char.id):
        current = Char.objects.filter(pk=char.pk).first()
        if not _unchanged(job, char, key, current):
            _finish(job, LongSearch.CHANGED)
            return
        entry = (request.session.get(SESSION_KEY) or {}).get(str(char.id))
        try:
            failure = json.dumps(entry) if entry else ''
        except (TypeError, ValueError):
            failure = ''
        _finish(job, LongSearch.NO_SET, failure)
    else:
        _finish(job, LongSearch.FAILED)


def hand_failure_to(request, char, job):
    """Puts the job's failure on this visitor's session, where the failure page reads it."""
    from chardata.closest_set import KEPT_SECONDS, SESSION_KEY
    try:
        entry = json.loads(job.failure) if job.failure else None
    except ValueError:
        entry = None
    session = getattr(request, 'session', None)
    if not isinstance(entry, dict) or session is None:
        return
    entry['expires'] = time.time() + KEPT_SECONDS
    failures = dict(session.get(SESSION_KEY) or {})
    failures[str(char.id)] = entry
    session[SESSION_KEY] = failures


def cap_seconds(job):
    from chardata.fashion_action import GUARD_BUDGET_SECONDS
    return job.scale * GUARD_BUDGET_SECONDS + CAP_MARGIN_SECONDS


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
            LongSearch.objects.filter(pk=self.job_id, state=LongSearch.RUNNING).update(beat=now)
            LongSearchLease.objects.filter(pk=LEASE_ID, holder=self.holder).update(beat=now)
        except Exception:
            logger.warning('the long search beat failed', exc_info=True)
            connection.close()
        return True

    def overrun(self):
        logger.error('the long search %s overran its cap, the worker stops', self.job_id)
        try:
            release(self.holder, self.job_id)
        except Exception:
            logger.warning('the overrun long search could not be failed', exc_info=True)
        stop_solver()
        os._exit(EXIT_OVERRUN)


def work_once(holder):
    """Runs the next queued search if this worker holds the lease; True when one ran."""
    close_old_connections()
    if not hold_lease(holder):
        return False
    job = claim_next()
    if job is None:
        prune()
        return False
    beat = _Beat(holder, job)
    beat.start()
    ended = False
    try:
        run(job)
        ended = True
    finally:
        beat.done.set()
        beat.join()
        if not ended:
            stop_solver()
            release(holder, job.pk)
        close_old_connections()
    return True
