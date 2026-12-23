# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells the worn pieces of a build let it cast: an item by itself, a set by the number of its pieces worn."""
from collections import Counter

from fashionistapulp.given_spells import given_spell_table, given_to
from fashionistapulp.structure import get_structure


def _worn(solution):
    """[(piece, its item)] of the pieces worn."""
    structure = get_structure()
    found = []
    for piece in getattr(solution, 'item_list', None) or ():
        item = structure.get_item_by_id(piece.id) if getattr(piece, 'item_added', False) else None
        if item is not None:
            found.append((piece, item))
    return found


def _pieces_by_set(worn):
    """{client id of a set: (pieces worn, the set)}."""
    structure = get_structure()
    found = {}
    for set_id, pieces in Counter(item.set for _piece, item in worn if item.set).items():
        item_set = structure.get_set_by_id(set_id)
        if item_set is not None and item_set.ankama_id is not None:
            found[item_set.ankama_id] = (pieces, item_set)
    return found


def given_spells(solution, game_version):
    """The Spells the turn of this build can cast through what it wears."""
    if not given_spell_table(game_version):
        return []
    worn = _worn(solution)
    sets = _pieces_by_set(worn)
    return given_to(game_version, [item.ankama_id for _piece, item in worn if item.ankama_id is not None],
                    {set_id: pieces for set_id, (pieces, _set) in sets.items()})[0]


def sources_left_out(solution, game_version, language, unread_only=True):
    """The names of the worn items and sets giving a spell whose rows the turn cannot read; with unread_only False, of all those giving a spell that is no hit, which no turn casts."""
    if not given_spell_table(game_version):
        return []

    def left_out(entries):
        return any(entry['unread'] or not unread_only for entry in entries)

    worn = _worn(solution)
    names = []
    for piece, item in worn:
        if item.ankama_id is not None and left_out(given_to(game_version, [item.ankama_id], {})[1]):
            names.append(piece.localized_name or piece.name)
    for set_id, (pieces, item_set) in _pieces_by_set(worn).items():
        if left_out(given_to(game_version, [], {set_id: pieces})[1]):
            names.append(item_set.localized_names.get(language) or item_set.name)
    return names
