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

from collections import defaultdict
from queue import Empty, Queue

from .model import Model
from .structure import get_current_game_version

# A Model caches its version's structure (items / sets / stats) at construction and
# setup() never rebuilds it, so models must be pooled per game version.
_model_queues = defaultdict(Queue)


def create_model():
    _model_queues[get_current_game_version()].put(Model())


def borrow_model():
    version = get_current_game_version()
    try:
        return _model_queues[version].get_nowait()
    except Empty:
        return Model()


def return_model(borrowed_model):
    _model_queues[borrowed_model.structure.game_version].put(borrowed_model)


def drop_models_except(versions):
    for version in [key for key in _model_queues if key not in versions]:
        del _model_queues[version]
