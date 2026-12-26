# Copyright (C) 2026 The Dofus Fashionista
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

"""Read the TemporiX flag on Touch builds and saved solutions."""
from datetime import date

from chardata.char_blobs import read_char_blob
from fashionistapulp import temporix

TEMPORIX_START = date(2026, 9, 15)
TEMPORIX_END = date(2026, 10, 13)


def temporix_window():
    return {'temporix_start': TEMPORIX_START, 'temporix_end': TEMPORIX_END}


def char_uses_temporix(char):
    if char is None or not getattr(char, 'options', None):
        return False
    options = read_char_blob(char.options, {}, 'options', char)
    return temporix.is_on(options, getattr(char, 'game_version', 'dofus3'))


def solution_uses_temporix(solution, game_version):
    """Read the flag saved with the solve."""
    options = (getattr(solution, 'input', None) or {}).get('options')
    return temporix.is_on(options, game_version)
