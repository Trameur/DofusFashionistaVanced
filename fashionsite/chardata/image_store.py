# Copyright (C) 2020 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

import os
import re

from django.conf import settings
from django.contrib.staticfiles import finders

from fashionistapulp.fashion_util import normalize_name, safe_icon_name
from fashionistapulp.game_versions import get_game_version, main_of
from fashionistapulp.structure import get_current_game_version


def _static_exists(path):
    if finders.find(path):
        return True
    static_root = getattr(settings, 'STATIC_ROOT', None)
    if static_root:
        root = os.path.normpath(static_root)
        full = os.path.normpath(os.path.join(root, path))
        return full.startswith(root + os.sep) and os.path.exists(full)
    return False


def list_static_dir(path):
    directory = finders.find(path)
    if not directory or not os.path.isdir(directory):
        static_root = getattr(settings, 'STATIC_ROOT', None)
        candidate = None
        if static_root:
            root = os.path.normpath(static_root)
            candidate = os.path.normpath(os.path.join(root, path))
            if not candidate.startswith(root + os.sep):
                candidate = None
        directory = candidate if candidate and os.path.isdir(candidate) else None
    if not directory:
        return []
    return os.listdir(directory)


# Other games also use the Retro placeholder when artwork is missing.
RETRO_PLACEHOLDER = 'chardata/QuestionMark-missing.png'

# Wakfu artwork files use Ankama graphics IDs.
_PICTURE_PATH = 'chardata/items/%s/64/%d.webp'

# Item variants can fall back to their base item's artwork.
_VARIANT_SUFFIX = re.compile(r' (?:\d+|\([^)]*\))$')


def _icon_path(type_dir, name, version_dir=None):
    fname = safe_icon_name(normalize_name(name))
    if version_dir:
        return 'chardata/%s/%s/60x60/%s-60-60.png' % (type_dir, version_dir, fname)
    return 'chardata/%s/60x60/%s-60-60.png' % (type_dir, fname)


def get_image_url(type, name, game_version=None, picture=None):
    """Return the icon path. picture is the Ankama graphics ID where used."""
    if game_version is None:
        game_version = get_current_game_version()
    if not get_game_version(game_version).dofus:
        if picture:
            for owner in dict.fromkeys((game_version, main_of(game_version))):
                path = _PICTURE_PATH % (owner, picture)
                if _static_exists(path):
                    return path
        return RETRO_PLACEHOLDER
    type_dir = 'items' if type != 'Pet' else 'pets'
    base_name = _VARIANT_SUFFIX.sub('', name)
    dofus3_path = _icon_path(type_dir, name)
    if game_version == 'dofus3':
        if base_name != name and not _static_exists(dofus3_path):
            fallback = _icon_path(type_dir, base_name)
            if _static_exists(fallback):
                return fallback
        return dofus3_path
    versioned_path = _icon_path(type_dir, name, game_version)
    if _static_exists(versioned_path):
        return versioned_path
    if base_name != name:
        versioned_base = _icon_path(type_dir, base_name, game_version)
        if _static_exists(versioned_base):
            return versioned_base
    main = main_of(game_version)
    if main not in (game_version, 'dofus3'):
        main_path = _icon_path(type_dir, name, main)
        if _static_exists(main_path):
            return main_path
        if base_name != name:
            main_base = _icon_path(type_dir, base_name, main)
            if _static_exists(main_base):
                return main_base
    if main == 'retro':
        return RETRO_PLACEHOLDER
    if base_name != name and not _static_exists(dofus3_path):
        fallback = _icon_path(type_dir, base_name)
        if _static_exists(fallback):
            return fallback
    return dofus3_path
