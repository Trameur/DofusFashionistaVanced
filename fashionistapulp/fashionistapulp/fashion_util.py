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

import re

import unidecode

# The (#N) suffix is local and is not part of the game name.
_DISAMBIGUATION = re.compile(r'\s*\(#\d+\)\s*$')


def _comparable_name(name):
    """Normalize names such as Retro's Crystaloball and Dofus 3's Crystal O'Ball."""
    flat = _DISAMBIGUATION.sub('', name or '').casefold()
    return re.sub(r'[^a-z0-9]', '', unidecode.unidecode(flat))


def is_same_item_name(name, other):
    """Compare item names across versions that can reuse the same item ID."""
    if not name or not other:
        return False
    return _comparable_name(name) == _comparable_name(other)


def normalize_name(s):
    if '(' in s and s.endswith(')'):
        return s.split('(')[0].strip()
    else:
        return s


def safe_icon_name(s):
    """Strip characters Windows forbids in file names."""
    return ''.join(c for c in s if c not in '<>:"/\\|?*').strip()


def strip_accents(s):
    return unidecode.unidecode(s)