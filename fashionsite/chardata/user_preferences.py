# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Account settings stored on the UserAlias row."""
import json

from django.utils import translation

from chardata.models import UserAlias
from fashionistapulp.game_versions import GAME_VERSIONS

MAX_BYTES = 16 * 1024
SWAP_DRACORUNES = 'swap_dracorunes'
SWAP_SET_BONUSES = 'swap_set_bonuses'
PUBLISH_NEW_BUILDS = 'publish_new_builds'
NEW_BUILDS = 'new_builds'
EMAIL_LANGUAGE = 'email_language'
EMAIL_LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
FLAGS = {SWAP_DRACORUNES: False, SWAP_SET_BONUSES: True, PUBLISH_NEW_BUILDS: True}
DEFAULT_GROUPS = ('exos', 'dracorunes', 'transcendence', 'mounts', 'dofus', 'passives', 'scrolls',
                  'points')
MAX_NAME = 64
MAX_VALUE = 32


class TooLarge(ValueError):
    """The settings exceed the row size limit."""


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
    if not isinstance(preferences, dict):
        return {}
    cleaned = {key: preferences[key] for key in FLAGS
               if isinstance(preferences.get(key), bool)}
    if preferences.get(EMAIL_LANGUAGE) in EMAIL_LANGUAGES:
        cleaned[EMAIL_LANGUAGE] = preferences[EMAIL_LANGUAGE]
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
    alias = _alias(user)
    return clean(alias.preferences) if alias is not None else {}


def write(user, preferences):
    """Raise TooLarge before writing settings that exceed the cap."""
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
    return read(user).get(key, FLAGS[key])


def set_flag(user, key, on):
    preferences = read(user)
    preferences[key] = bool(on)
    return write(user, preferences)


def email_language(user):
    """The language the account picked for its emails, '' to follow the site's."""
    return read(user).get(EMAIL_LANGUAGE, '')


def in_email_language(user):
    """Writes a mail in the language the account picked, else in the one of the page."""
    return translation.override(email_language(user) or translation.get_language())


def set_email_language(user, language):
    return write(user, {**read(user), EMAIL_LANGUAGE: language})


def set_swap_dracorunes(user, on):
    return set_flag(user, SWAP_DRACORUNES, on)


SWAP_FLAGS = (SWAP_DRACORUNES, SWAP_SET_BONUSES)


def swap_flags(user):
    """Return {swap setting: bool}, or None for a visitor."""
    if user is None or not user.is_authenticated:
        return None
    preferences = read(user)
    return {key: preferences.get(key, FLAGS[key]) for key in SWAP_FLAGS}


def new_build_defaults(user, game_version):
    """Return {'groups', 'fields'} for new builds of this version, or None for site defaults."""
    return read(user).get(NEW_BUILDS, {}).get(game_version)


def set_new_build_defaults(user, game_version, entry):
    preferences = read(user)
    builds = dict(preferences.get(NEW_BUILDS, {}))
    entry = _clean_entry(entry)
    if entry is None:
        builds.pop(game_version, None)
    else:
        builds[game_version] = entry
    preferences[NEW_BUILDS] = builds
    return write(user, preferences)
