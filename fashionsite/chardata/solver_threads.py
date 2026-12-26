# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Host-wide CPU pool for CBC solves."""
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
    """Count usable CPUs from affinity and the cgroup quota."""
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
    """Read SOLVER_CORES or reserve one usable CPU for the site, with a minimum pool of one."""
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
    """Return available memory in MiB, or None if neither source is readable."""
    room = _cgroup_headroom_bytes()
    if room is None:
        room = _meminfo_headroom_bytes()
    return None if room is None else room / (1024.0 * 1024.0)


def _take_cores(wanted, pool, held):
    """Append the file descriptors for up to wanted free cores to held."""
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
    """Hold free cores for the block without waiting and yield a thread count of at least one."""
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
