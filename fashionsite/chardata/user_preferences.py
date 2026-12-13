# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The account's own settings, kept on its UserAlias row: what the swap list shows and what its new builds start with."""
import json

from chardata.models import UserAlias
from fashionistapulp.game_versions import GAME_VERSIONS

MAX_BYTES = 16 * 1024
SWAP_DRACORUNES = 'swap_dracorunes'
SWAP_SET_BONUSES = 'swap_set_bonuses'
PUBLISH_NEW_BUILDS = 'publish_new_builds'
NEW_BUILDS = 'new_builds'
FLAGS = {SWAP_DRACORUNES: False, SWAP_SET_BONUSES: False, PUBLISH_NEW_BUILDS: True}
DEFAULT_GROUPS = ('exos', 'dracorunes', 'transcendence', 'mounts', 'dofus', 'passives', 'scrolls',
                  'points')
MAX_NAME = 64
MAX_VALUE = 32


class TooLarge(ValueError):
    """The settings would no longer fit the row's cap."""


def _alias(user, create=False):
    if user is None or not user.is_authenticated:
        return None
    alias = UserAlias.objects.filter(user_id=user.pk).first()
    if alias is None and create:
        alias, _created = UserAlias.objects.get_or_create(user_id=user.pk)
    return alias


def _clean_entry(entry):
    if not isinstance(entry, dict):
        return None
    groups = entry.get('groups')
    fields = entry.get('fields')
    if not isinstance(groups, list) or not isinstance(fields, dict):
        return None
    groups = [group for group in DEFAULT_GROUPS if group in groups]
    fields = {name: value for name, value in fields.items()
              if isinstance(name, str) and len(name) <= MAX_NAME
              and (value is None or (isinstance(value, str) and len(value) <= MAX_VALUE))}
    if not groups:
        return None
    return {'groups': groups, 'fields': fields}


def clean(preferences):
    """The settings with every unknown key and malformed value dropped."""
    if not isinstance(preferences, dict):
        return {}
    cleaned = {key: preferences[key] for key in FLAGS
               if isinstance(preferences.get(key), bool)}
    builds = preferences.get(NEW_BUILDS)
    if isinstance(builds, dict):
        kept = {}
        for version, entry in builds.items():
            entry = _clean_entry(entry) if version in GAME_VERSIONS else None
            if entry is not None:
                kept[version] = entry
        if kept:
            cleaned[NEW_BUILDS] = kept
    return cleaned


def read(user):
    """The account's settings, empty for a visitor without an account."""
    alias = _alias(user)
    return clean(alias.preferences) if alias is not None else {}


def write(user, preferences):
    """Stores the settings, cleaned; raises TooLarge past the cap and leaves the row as it was."""
    cleaned = clean(preferences)
    if len(json.dumps(cleaned, separators=(',', ':'))) > MAX_BYTES:
        raise TooLarge()
    alias = _alias(user, create=True)
    if alias is None:
        raise PermissionError('settings belong to an account')
    alias.preferences = cleaned
    alias.save(update_fields=['preferences'])
    return cleaned


def get(user, key):
    """One flag of the account, its site default for a visitor or an account that never set it."""
    return read(user).get(key, FLAGS[key])


def set_flag(user, key, on):
    preferences = read(user)
    preferences[key] = bool(on)
    return write(user, preferences)


def set_swap_dracorunes(user, on):
    return set_flag(user, SWAP_DRACORUNES, on)


SWAP_FLAGS = (SWAP_DRACORUNES, SWAP_SET_BONUSES)


def swap_flags(user):
    """The two swap list boxes of an account, None for a visitor without one."""
    if user is None or not user.is_authenticated:
        return None
    preferences = read(user)
    return {key: preferences.get(key, FLAGS[key]) for key in SWAP_FLAGS}


def new_build_defaults(user, game_version):
    """What the account's new builds of this version start with, as {'groups', 'fields'}; None when it kept the site's."""
    return read(user).get(NEW_BUILDS, {}).get(game_version)


def set_new_build_defaults(user, game_version, entry):
    """Stores what new builds of this version start with; an empty or None entry goes back to the site's."""
    preferences = read(user)
    builds = dict(preferences.get(NEW_BUILDS, {}))
    entry = _clean_entry(entry)
    if entry is None:
        builds.pop(game_version, None)
    else:
        builds[game_version] = entry
    preferences[NEW_BUILDS] = builds
    return write(user, preferences)
