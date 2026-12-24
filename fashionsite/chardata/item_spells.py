# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The shared damage spells that are an item's effect, shown to its wearers only."""
from chardata.own_value import _given_passives
from fashionistapulp.structure import get_structure


def _givers(structure, name):
    """(ids of the passives, ids of the items) that give the shared spell of this English name."""
    dofus = structure.get_item_by_name(name)
    items = {dofus.id} if dofus is not None and structure.get_type_name_by_id(dofus.type) == 'Dofus' else set()
    return ({spell_id for spell_id, passive in structure.passive_sources.items()
             if passive.name('en') == name or items & set(passive.items)}, items)


def without_unworn_item_spells(spells, solutions):
    """The shared spells, less the effects of items none of the solutions wears."""
    structure = get_structure()
    worn, given = set(), set()
    for solution in solutions:
        ids = {piece.id for piece in getattr(solution, 'item_list', None) or ()
               if getattr(piece, 'item_added', False)}
        worn |= ids
        given |= _given_passives(ids, getattr(solution, 'sets', None) or ())
    kept = []
    for spell in spells:
        passives, items = _givers(structure, spell.name)
        if (passives or items) and not (passives & given or items & worn):
            continue
        kept.append(spell)
    return kept
