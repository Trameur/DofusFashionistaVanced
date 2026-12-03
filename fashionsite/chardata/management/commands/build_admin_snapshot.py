# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Stores the admin dashboard sections once a day, so the staff page reads them instead of computing them."""
import time

from django.core.management.base import BaseCommand

from chardata import admin_stats, admin_tools_view


class Command(BaseCommand):
    help = ('Store each admin dashboard section that has no snapshot since the last midnight '
            '(Europe/Paris). Safe to run every hour: a fresh snapshot is skipped.')

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true',
                            help='compute every section again, fresh or not')

    def handle(self, *args, **options):
        started = time.monotonic()
        stored, skipped = admin_stats.build_snapshots(force=options['force'])
        admin_tools_view._preview_cache(refresh=options['force'])
        self.stdout.write('admin snapshot: %d stored, %d already fresh, %.1f s'
                          % (stored, skipped, time.monotonic() - started))
