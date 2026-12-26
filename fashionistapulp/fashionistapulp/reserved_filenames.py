# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Shared file naming rules for Windows device names."""

#: Windows reserves these stems regardless of case or extension.
WINDOWS_DEVICE_NAMES = frozenset(
    ['con', 'prn', 'aux', 'nul']
    + ['com%d' % n for n in range(1, 10)]
    + ['lpt%d' % n for n in range(1, 10)])

ESCAPE = '_'


def safe_asset_stem(stem):
    if not stem:
        return stem
    return stem + ESCAPE if stem.lower() in WINDOWS_DEVICE_NAMES else stem


def is_reserved(stem):
    return bool(stem) and stem.lower() in WINDOWS_DEVICE_NAMES
