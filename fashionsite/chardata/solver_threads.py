# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The CPU cores CBC may use at once, shared by every solve of the host.

    with take(3) as threads:
        ... solve on threads threads ...

take never blocks: it takes up to the asked number of free cores, gives what it got and at
least one, and frees them at the end of the block. A core is a lock file, so every process of
the host shares the pool and the operating system frees a core when its holder dies. More than
one thread is given only while the host has memory to spare for the second CBC thread.
"""
import contextlib
import logging
import math
import os

from django.conf import settings

from chardata.solver_slots import _release_slot, _slot_directory, _try_lock

logger = logging.getLogger(__name__)

CGROUP_DIRECTORY = '/sys/fs/cgroup'
MEMINFO_PATH = '/proc/meminfo'
DEFAULT_HEADROOM_MB = 1400


def _setting(name):
    value = getattr(settings, name, None)
    return os.environ.get(name) if value in (None, '') else value


def _read(path):
    try:
        with open(path) as handle:
            return handle.read()
    except OSError:
        return None


def usable_cpus():
    """The CPUs this process may run on: its affinity, cut to the cgroup quota when there is one."""
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count() or 1
    fields = (_read(os.path.join(CGROUP_DIRECTORY, 'cpu.max')) or '').split()
    if len(fields) == 2 and fields[0] != 'max':
        try:
            quota, period = int(fields[0]), int(fields[1])
        except ValueError:
            return max(1, cpus)
        if quota > 0 and period > 0:
            cpus = min(cpus, int(math.ceil(float(quota) / period)))
    return max(1, cpus)


def core_count():
    """The cores in the pool: SOLVER_CORES, else the usable CPUs less one for the site; at least one."""
    value = _setting('SOLVER_CORES')
    try:
        if value not in (None, ''):
            return max(1, int(value))
    except (TypeError, ValueError):
        pass
    return max(1, usable_cpus() - 1)


def headroom_floor_mb():
    value = _setting('MULTI_THREAD_HEADROOM_MB')
    try:
        if value not in (None, ''):
            return max(0, int(value))
    except (TypeError, ValueError):
        pass
    return DEFAULT_HEADROOM_MB


def _cgroup_headroom_bytes():
    limit = (_read(os.path.join(CGROUP_DIRECTORY, 'memory.max')) or '').strip()
    current = (_read(os.path.join(CGROUP_DIRECTORY, 'memory.current')) or '').strip()
    if not limit.isdigit() or not current.isdigit():
        return None
    inactive = 0
    for line in (_read(os.path.join(CGROUP_DIRECTORY, 'memory.stat')) or '').splitlines():
        name, _space, number = line.partition(' ')
        if name == 'inactive_file' and number.strip().isdigit():
            inactive = int(number)
    return int(limit) - max(0, int(current) - inactive)


def _meminfo_headroom_bytes():
    for line in (_read(MEMINFO_PATH) or '').splitlines():
        fields = line.split()
        if fields[:1] == ['MemAvailable:'] and len(fields) > 1 and fields[1].isdigit():
            return int(fields[1]) * 1024
    return None


def headroom_mb():
    """Megabytes the host can still give: the cgroup limit less its anonymous use, else MemAvailable; None when neither reads."""
    room = _cgroup_headroom_bytes()
    if room is None:
        room = _meminfo_headroom_bytes()
    return None if room is None else room / (1024.0 * 1024.0)


def _take_cores(wanted, pool, held):
    """Appends to held the descriptors of up to wanted free cores now held."""
    directory = _slot_directory()
    os.makedirs(directory, exist_ok=True)
    for number in range(pool):
        if len(held) >= wanted:
            break
        descriptor = os.open(os.path.join(directory, 'solver-core-%d.lock' % number),
                             os.O_RDWR | os.O_CREAT, 0o600)
        if _try_lock(descriptor):
            held.append(descriptor)
        else:
            os.close(descriptor)


def _release_cores(held):
    for descriptor in held:
        try:
            _release_slot(descriptor)
        except Exception:
            logger.warning('a solver core could not be released', exc_info=True)


@contextlib.contextmanager
def take(wanted):
    """Holds up to wanted free cores for the block and gives the thread count, at least one; never waits, and holds none when the pool fails."""
    held = []
    try:
        pool = core_count()
        wanted = max(1, min(wanted, pool))
        if wanted > 1:
            room = headroom_mb()
            if room is not None and room < headroom_floor_mb():
                wanted = 1
        _take_cores(wanted, pool, held)
    except Exception:
        logger.warning('the solver cores could not be taken, the solve runs on one thread',
                       exc_info=True)
        _release_cores(held)
        held = []
    try:
        yield max(1, len(held))
    finally:
        _release_cores(held)
