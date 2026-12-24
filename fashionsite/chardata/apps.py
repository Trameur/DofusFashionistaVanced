# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Closes Wakfu at start when its generated files cannot serve it, so Dofus never waits on them."""

import sys

from django.apps import AppConfig, apps
from django.conf import settings


def close_wakfu_without_its_data():
    """What was wrong, once the WAKFU flag is off for it; empty when nothing had to close."""
    if not settings.EXPERIMENTS.get('WAKFU'):
        return []
    from fashionistapulp.wakfu_data import problems
    found = problems()
    if found:
        settings.EXPERIMENTS = dict(settings.EXPERIMENTS, WAKFU=False)
        sys.stderr.write('Wakfu stays closed: %s\n' % '; '.join(found[:5]))
    return found


def leave_out_closed_wakfu_pictures():
    """collectstatic skips the folders named wakfu until a start with the flag on, which collects them."""
    if not settings.EXPERIMENTS.get('WAKFU'):
        staticfiles = apps.get_app_config('staticfiles')
        staticfiles.ignore_patterns = [*staticfiles.ignore_patterns, 'wakfu']


class ChardataConfig(AppConfig):
    name = 'chardata'

    def ready(self):
        close_wakfu_without_its_data()
        leave_out_closed_wakfu_pictures()
