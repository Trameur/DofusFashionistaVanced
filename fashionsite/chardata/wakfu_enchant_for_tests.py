# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A solved Wakfu build for the tests of the enchantment workshop."""

import copy
import functools

from chardata import wakfu_enchant
from chardata.models import Char
from fashionistapulp import wakfu_runes, wakfu_solve, wakfu_sublimations
from fashionistapulp.structure import get_structure

LEVEL = 60
CRA = 8


@functools.lru_cache(maxsize=1)
def solved():
    return wakfu_solve.solve_build(get_structure('wakfu'), level=LEVEL, elements=('fire',),
                                   reach='distance', class_id=CRA, seconds=60, rounds=1)


def snapshot():
    return copy.deepcopy(_snapshot())


@functools.lru_cache(maxsize=1)
def _snapshot():
    return wakfu_enchant.snapshot(solved(), LEVEL, class_id=CRA)


def wakfu_char(**fields):
    values = dict(name='Edited', char_name='Edited', char_class='Cra', char_build='build',
                  level=LEVEL, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
                  options=b'', inclusions=b'', exclusions=b'', minimal_solution=b'',
                  link_shared=True, game_version='wakfu')
    values.update(fields)
    char = Char(**values)
    wakfu_enchant.store_result(char, snapshot())
    char.save()
    return char


def three_colour_sublimation():
    """(item id, its three colours) of a sublimation whose colours are all different."""
    for ident, (_state, _level, kind, pattern) in sorted(
            wakfu_sublimations.load().SUBLIMATIONS.items()):
        if (kind == wakfu_sublimations.KIND_NORMAL and wakfu_runes.WHITE not in pattern
                and len(set(pattern)) == 3):
            return ident, tuple(pattern)


def four_socket_position(snap):
    worn = wakfu_enchant.worn_items(get_structure('wakfu'), snap)
    return next(position for position, item in sorted(worn.items())
                if wakfu_runes.sockets_of(item) == 4)


def payload(snap, choices):
    """The JSON body the page posts for these choices."""
    return {'result': wakfu_enchant.fingerprint(snap),
            'runes': {position: [list(one) for one in sockets]
                      for position, sockets in choices.runes.items()},
            'sublimations': dict(choices.sublimations), 'specials': dict(choices.specials),
            'aptitudes': {str(ident): points for ident, points in choices.aptitudes.items()}}
