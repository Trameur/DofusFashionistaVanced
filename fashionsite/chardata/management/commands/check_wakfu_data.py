# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Says whether the Wakfu files in place can serve Wakfu, whatever the flag; exit 1 when they cannot."""

from django.conf import settings
from django.core.management.base import BaseCommand

from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.wakfu_data import problems, read_database


class Command(BaseCommand):
    help = 'Check the generated Wakfu files and say whether Wakfu is open.'

    def handle(self, *args, **options):
        found = problems()
        version, _ = read_database(get_items_db_path('wakfu'))
        self.stdout.write('data version: %s' % (version or 'unknown'))
        self.stdout.write('wakfu is %s' % (
            'open' if settings.EXPERIMENTS.get('WAKFU') else 'closed'))
        for problem in found:
            self.stdout.write('PROBLEM %s' % problem)
        if found:
            raise SystemExit(1)
        self.stdout.write('wakfu data ready')
