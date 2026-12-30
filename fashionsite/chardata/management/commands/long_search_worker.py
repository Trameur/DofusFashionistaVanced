# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runs the queued searches of one lane, one at a time; docker-entrypoint.sh starts one per lane beside gunicorn."""
import logging
import os
import signal
import socket
import time
import uuid

from django.core.management.base import BaseCommand

from chardata.long_search import PlannedStop, boot, lane_kinds, release, work_once
from chardata.site_stats import refresh_from_worker

logger = logging.getLogger(__name__)

OOM_SCORE_PATH = '/proc/self/oom_score_adj'
OOM_SCORE = 500


def _stop(signum, frame):
    raise PlannedStop(0)


def _go_first_when_memory_runs_out():
    """The kernel then ends the lane or the solver it starts, which inherits the score, before the site."""
    try:
        with open(OOM_SCORE_PATH, 'w') as handle:
            handle.write(str(OOM_SCORE))
    except OSError:
        logger.debug('the OOM score could not be set', exc_info=True)


class Command(BaseCommand):
    help = 'Run the queued searches of one lane, one at a time, until stopped or after --jobs searches.'

    def add_arguments(self, parser):
        parser.add_argument('--idle', type=float, default=2.0,
                            help='Seconds between two looks at an empty queue.')
        parser.add_argument('--once', action='store_true',
                            help='Run at most one search, then stop.')
        parser.add_argument('--jobs', type=int, default=25,
                            help='Stop after this many searches, so a fresh process takes over.')
        parser.add_argument('--lane', type=int, default=0,
                            help='The lane to run, from 0; SEARCH_LANES says what each runs.')
        parser.add_argument('--lane-count', action='store_true',
                            help='Print how many lanes SEARCH_LANES asks for, then stop.')
        parser.add_argument('--boot', action='store_true',
                            help='At container start: free the lease, recover interrupted searches, '
                                 'drop old rows, then stop.')

    def handle(self, *args, **options):
        if options['lane_count']:
            self.stdout.write(str(len(lane_kinds())))
            return
        if options['boot']:
            boot()
            return
        lane = options['lane']
        if not 0 <= lane < len(lane_kinds()):
            self.stderr.write('no lane %s in SEARCH_LANES' % lane)
            return
        holder = '%s:%s:%s' % (socket.gethostname()[:30], os.getpid(), uuid.uuid4().hex[:8])
        signal.signal(signal.SIGTERM, _stop)
        _go_first_when_memory_runs_out()
        self.stdout.write('long search worker %s started on lane %s' % (holder, lane))
        ran_jobs = 0
        try:
            while ran_jobs < options['jobs']:
                try:
                    ran = work_once(holder, lane, free_versions=True)
                except Exception:
                    logger.exception('the long search worker could not run the queue')
                    ran = False
                ran_jobs += 1 if ran else 0
                if options['once']:
                    return
                if not ran:
                    refresh_from_worker()
                    time.sleep(options['idle'])
        finally:
            try:
                release(holder, lane=lane)
            except Exception:
                logger.warning('the long search lease could not be released', exc_info=True)
