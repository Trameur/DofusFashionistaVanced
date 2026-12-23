# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The worn items and sets whose own spell protects their wearer, from item_protections/<version>.json."""
import functools
import json
import os

from fashionistapulp.structure import get_structure

_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'item_protections')


@functools.lru_cache(maxsize=None)
def _stored(game_version):
    path = os.path.normpath(os.path.join(_DIRECTORY, '%s.json' % game_version))
    if not path.startswith(_DIRECTORY + os.sep) or not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def protecting_spells(game_version):
    """{spell id: kinds of protection}, empty for a version without a file."""
    return {int(spell_id): kinds for spell_id, kinds in _stored(game_version).get('spells', {}).items()}


def protection_turns(game_version):
    """{spell id: the amounts the turn number alone decides}."""
    return {int(spell_id): amounts for spell_id, amounts in _stored(game_version).get('turns', {}).items()}


def decided_by_the_fight(game_version):
    """The spells whose amounts, all or some, no turn number tells."""
    return frozenset(_stored(game_version).get('by_fight', ()))


def worn_protection_spells(solution, game_version):
    """{name: ids of its protecting spells} of the worn items that protect their wearer, then of the sets that give what no worn item gives."""
    protecting = protecting_spells(game_version)
    if not protecting:
        return {}
    by_spell = {spell_id: source for spell_id, source in get_structure(game_version).passive_sources.items()
                if spell_id in protecting}
    items = {item_id for source in by_spell.values() for item_id in source.items}
    pieces = [piece for piece in getattr(solution, 'item_list', None) or ()
              if getattr(piece, 'item_added', False) and piece.id in items]
    worn = {piece.id for piece in pieces}
    named = {}
    for piece in pieces:
        named.setdefault(piece.localized_name or piece.name, []).extend(
            spell_id for spell_id, source in by_spell.items() if piece.id in source.items)
    for one in getattr(solution, 'sets', None) or ():
        given = [spell_id for spell_id, source in by_spell.items() if not worn & set(source.items) and any(
            set_id == one.id and one.number_of_items >= count for set_id, count in source.sets)]
        if given:
            named.setdefault(one.localized_name or one.name, []).extend(given)
    return {name: list(dict.fromkeys(spell_ids)) for name, spell_ids in named.items()}


def worn_protections(solution, game_version):
    """The names of the worn items and sets that protect their wearer."""
    return list(worn_protection_spells(solution, game_version))
