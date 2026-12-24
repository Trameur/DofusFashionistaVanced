# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Which item data a build was made with, and which patch that data is."""

import contextlib
import functools
import os
import sqlite3
from datetime import date, datetime, time, timezone
from pathlib import Path

from django.conf import settings

import fashionista_version
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.game_versions import GAME_VERSIONS, main_of


@functools.lru_cache(maxsize=16)
def _read_version(path, modified_ns):
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    try:
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
            row = db.execute('SELECT version FROM data_version').fetchone()
    except sqlite3.Error:
        return ''
    return row[0] if row else ''


def read_data_version(path):
    """The version a database states in its data_version table, '' when it states none."""
    try:
        modified_ns = os.stat(path).st_mtime_ns
    except OSError:
        return ''
    return _read_version(str(path), modified_ns)


def stored_data_version(game_version):
    return read_data_version(get_items_db_path(game_version))


def current_data_version(game_version):
    known = GAME_VERSIONS.get(game_version)
    if known is not None and not known.dofus:
        return stored_data_version(game_version)
    return settings.SITE_VERSIONS.get(game_version, '')


def patch_of(version):
    if not version:
        return None
    return '.'.join(version.split('.')[:2])


def patch_key(patch):
    return tuple(int(part) for part in patch.split('.'))


def _stamp_numbers(stamp):
    """The stamp as numbers without its trailing zeros, so 1.76 and 1.76.0 are equal; None when unreadable."""
    numbers = stamp.split('.')
    if not all(number.isdecimal() for number in numbers):
        return None
    numbers = [int(number) for number in numbers]
    while numbers and not numbers[-1]:
        numbers.pop()
    return tuple(numbers)


def steps_aside(game_version):
    return game_version in GAME_VERSIONS and GAME_VERSIONS[game_version].steps_aside


def _is_ahead(beta):
    """Whether the beta's data is newer than its live game's, None when a stamp cannot be read."""
    beta_stamp = _stamp_numbers(current_data_version(beta))
    live_stamp = _stamp_numbers(current_data_version(main_of(beta)))
    return None if beta_stamp is None or live_stamp is None else beta_stamp > live_stamp


def live_caught_up_with(game_version):
    """The main version of a beta that steps aside and whose data is not newer than the live game's, else None."""
    return main_of(game_version) if steps_aside(game_version) and _is_ahead(game_version) is False else None


def is_listed(game_version):
    """Whether menus and lists name this version: every one but a beta not known to be ahead, unless HIDE_CAUGHT_UP_BETAS is off."""
    return (not getattr(settings, 'HIDE_CAUGHT_UP_BETAS', True) or not steps_aside(game_version)
            or bool(_is_ahead(game_version)))


def listed_versions(keys, current=None):
    """The keys menus and lists name; current, the version of the page itself, always stays."""
    return [key for key in keys if key == current or is_listed(key)]


def indexed_version(game_version):
    """The version search engines are sent to: the live one unless the beta is known to be ahead."""
    return main_of(game_version) if steps_aside(game_version) and not _is_ahead(game_version) else game_version


def indexed_versions(keys):
    return [key for key in keys if indexed_version(key) == key]


def catalogue_versions(keys):
    """The versions whose set, resource and monster pages go in the sitemap: a beta that steps aside leaves them to its live game."""
    return [key for key in keys if not steps_aside(key)]


def patch_timeline(game_version):
    """[(day, patch)] in order, empty for a version without one."""
    return [(date.fromisoformat(day), patch) for day, patch
            in fashionista_version.PATCH_TIMELINE.get(game_version, ())]


def _day_start(day):
    return datetime.combine(day, time.min, timezone.utc)


def _timeline_of_current(game_version):
    timeline = patch_timeline(game_version)
    if not timeline or timeline[-1][1] != patch_of(current_data_version(game_version)):
        return []
    return timeline


def patch_started(game_version):
    timeline = _timeline_of_current(game_version)
    return timeline[-1][0] if timeline else None


def previous_patch_window(game_version):
    """UTC start and end of the patch before the current one, or None."""
    timeline = _timeline_of_current(game_version)
    if len(timeline) < 2:
        return None
    return _day_start(timeline[-2][0]), _day_start(timeline[-1][0])


def patch_in_force(game_version, moment):
    """The patch our data was on at that moment, None before the first entry."""
    if moment is None:
        return None
    day = moment.astimezone(timezone.utc).date()
    found = None
    for started, patch in patch_timeline(game_version):
        if started > day:
            break
        found = patch
    return found


def last_change(char, generation=None):
    """The snapshot's time, else when the stored set last changed."""
    if generation is not None:
        return generation.created_time
    return char.stuff_time


def build_patch_info(char, generation=None, has_solution=None):
    """has_solution says whether a set is stored, read from the char when None."""
    game_version = char.game_version
    current = patch_of(current_data_version(game_version))
    if has_solution is None:
        has_solution = bool(char.minimal_solution)
    patch = None
    if has_solution:
        patch = patch_in_force(game_version, last_change(char, generation))
    return {
        'patch': patch,
        'current_patch': current,
        'older': bool(patch and current and patch_key(patch) < patch_key(current)),
    }
