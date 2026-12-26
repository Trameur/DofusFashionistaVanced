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

"""Read pickled character fields."""

import logging
import pickle

logger = logging.getLogger(__name__)


def read_char_blob(blob, default, field, char=None):
    """Return the unpickled field, or the default if it cannot be read."""
    if not blob:
        return default
    try:
        return pickle.loads(blob)
    except Exception:
        logger.warning('char %s has an unreadable %s',
                       getattr(char, 'id', '?'), field, exc_info=True)
        return default
