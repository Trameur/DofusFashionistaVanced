# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Game versions enabled on the site."""

from django.conf import settings

from fashionistapulp.game_versions import DEFAULT_VERSION, GAME_VERSIONS, version_keys


def enabled_experimental_versions():
    experiments = getattr(settings, 'EXPERIMENTS', {})
    return [key for key in version_keys(include_experimental=True)
            if GAME_VERSIONS[key].experimental and experiments.get(key.upper())]


def served_versions():
    enabled = enabled_experimental_versions()
    return [key for key in version_keys(include_experimental=True)
            if not GAME_VERSIONS[key].experimental or key in enabled]


def is_served(game_version):
    """An empty version uses the site default."""
    return (game_version or DEFAULT_VERSION) in served_versions()


def closed_versions():
    return [key for key in version_keys(include_experimental=True) if not is_served(key)]


def version_by_prefix():
    """Return {URL prefix: version key} for enabled versions with a prefix."""
    return {GAME_VERSIONS[key].prefix: key for key in served_versions()
            if GAME_VERSIONS[key].prefix}
