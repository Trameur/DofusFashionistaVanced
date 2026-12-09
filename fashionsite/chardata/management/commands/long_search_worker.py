# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runs the queued High and Max searches one at a time; docker-entrypoint.sh starts it beside gunicorn."""
import logging
import os
import signal
import socket
import time
import uuid

from django.core.management.base import BaseCommand

from chardata.long_search import boot, release, work_once

logger = logging.getLogger(__name__)


def _stop(signum, frame):
    raise SystemExit(0)


class Command(BaseCommand):
    help = 'Run the queued long searches, one at a time, until stopped or after --jobs searches.'

    def add_arguments(self, parser):
        parser.add_argument('--idle', type=float, default=2.0,
                            help='Seconds between two looks at an empty queue.')
        parser.add_argument('--once', action='store_true',
                            help='Run at most one search, then stop.')
        parser.add_argument('--jobs', type=int, default=25,
                            help='Stop after this many searches, so a fresh process takes over.')
        parser.add_argument('--boot', action='store_true',
                            help='At container start: free the lease, fail what was running, '
                                 'drop old rows, then stop.')

    def handle(self, *args, **options):
        if options['boot']:
            boot()
            return
        holder = '%s:%s:%s' % (socket.gethostname()[:30], os.getpid(), uuid.uuid4().hex[:8])
        signal.signal(signal.SIGTERM, _stop)
        self.stdout.write('long search worker %s started' % holder)
        ran_jobs = 0
        try:
            while ran_jobs < options['jobs']:
                try:
                    ran = work_once(holder)
                except Exception:
                    logger.exception('the long search worker could not run the queue')
                    ran = False
                ran_jobs += 1 if ran else 0
                if options['once']:
                    return
                if not ran:
                    time.sleep(options['idle'])
        finally:
            try:
                release(holder)
            except Exception:
                logger.warning('the long search lease could not be released', exc_info=True)
