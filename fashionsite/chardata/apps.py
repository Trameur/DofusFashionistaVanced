# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Check the Wakfu data at startup."""

import sys

from django.apps import AppConfig, apps
from django.conf import settings


def close_wakfu_without_its_data():
    """Return the list of data issues, or an empty list if Wakfu is off."""
    if not settings.EXPERIMENTS.get('WAKFU'):
        return []
    from fashionistapulp.wakfu_data import problems
    found = problems()
    if found:
        settings.EXPERIMENTS = dict(settings.EXPERIMENTS, WAKFU=False)
        sys.stderr.write('Wakfu stays closed: %s\n' % '; '.join(found[:5]))
    return found


def leave_out_closed_wakfu_pictures():
    """Skip the wakfu folders in collectstatic when the flag is off."""
    if not settings.EXPERIMENTS.get('WAKFU'):
        staticfiles = apps.get_app_config('staticfiles')
        staticfiles.ignore_patterns = [*staticfiles.ignore_patterns, 'wakfu']


class ChardataConfig(AppConfig):
    name = 'chardata'

    def ready(self):
        close_wakfu_without_its_data()
        leave_out_closed_wakfu_pictures()
