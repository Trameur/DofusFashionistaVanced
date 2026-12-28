# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The most a set can score when an exo the build asks for has only a piece removing its stat to go on.

An exo may be left out, and moving it to a worn piece without a line of its stat changes no total. Placing
exos on maluses therefore only adds the sets where, for some of the exos asked for, each needed below the cap of
its stat, fewer worn pieces lack a line of one of those stats than there are exos."""
import weakref
from collections import namedtuple
from itertools import combinations

from chardata.piece_additions import EXO_KEYS, _lines, fitting_exos
from chardata.roxx_norm import TIER_PRICES
from fashionistapulp.dofus_constants import (NON_STAT_WEIGHT_KEYS, TYPE_NAME_TO_SLOT_NUMBER,
                                             get_soft_caps_for, get_stat_maximum, tier_widths_after_scroll)
from fashionistapulp.item_effects import effect_term, load_effect_table

NONE = float('-inf')

#: without holds the exo stats the piece may take and has no line of, malus those it may take and removes
Piece = namedtuple('Piece', 'id level type set prysmaradite lines without malus')

_pieces = weakref.WeakKeyDictionary()


def pieces_of(structure):
    """Each piece of the version as a Piece, read once per structure."""
    if structure not in _pieces:
        found = []
        for item in structure.get_available_items_list():
            lines, fitting = _lines(structure, item), fitting_exos(structure.game_version, item)
            found.append(Piece(item.id, item.level, structure.get_type_name_by_id(item.type), item.set,
                               bool(item.weird_conditions.get('prysmaradite')), lines,
                               frozenset(key for key in fitting if not lines.get(key)),
                               frozenset(key for key in fitting if lines.get(key, 0) < 0)))
        _pieces[structure] = found
    return _pieces[structure]


def most_on_a_malus(structure, model_input, asked):
    """An upper bound of the weights' objective on those sets, for exos of the asked stats and pieces without a rune or a changed roll; None when a negative weight on a capped stat leaves it unknown."""
    version = structure.game_version
    weights = {key: value for key, value in model_input.objective_values.items()
               if key not in NON_STAT_WEIGHT_KEYS and value}
    caps = {structure.get_stat_by_name(name).key: cap for name, cap in get_stat_maximum(version).items()}
    if any(weights.get(key, 0) < 0 for key in caps):
        return None
    base = {stat.key: model_input.base_stats_by_attr.get(stat.name, 0) for stat in structure.get_stats_list()}

    def worth(lines):
        return sum(weights.get(key, 0) * value for key, value in lines if key not in EXO_KEYS)

    effects = _effects(structure, model_input)
    start = (worth(base.items()) + sum(weights.get(key, 0) * caps[key] for key in EXO_KEYS)
             + _points_worth(version, model_input, weights)
             + sum(max((effects.get(item_id, 0) for item_id in passive.items), default=0)
                   for passive in structure.passive_sources.values() if passive.sets))
    shares, lowest = {}, dict(base)
    for item_set in structure.sets_list:
        bonuses = {}
        for count, stat_id, value in item_set.bonus:
            bonuses.setdefault(count, []).append((structure.get_stat_by_id(stat_id).key, value))
        shares[item_set.id] = max([0] + [worth(lines) / count for count, lines in bonuses.items()])
        for key in EXO_KEYS:
            lowest[key] += min([0] + [value for lines in bonuses.values() for one, value in lines if one == key])
    types = {}
    for piece in pieces_of(structure):
        if piece.level <= model_input.char_level and piece.id not in model_input.forbidden_equips:
            types.setdefault(piece.type, []).append(
                (piece, worth(piece.lines.items()) + effects.get(piece.id, 0) + shares.get(piece.set, 0)))
    return start + max(min(_most(types, group, key, caps[key] - lowest[key]) for key in group)
                       for size in range(1, len(asked) + 1) for group in combinations(asked, size))


def _most(types, group, key, room):
    """The most the pieces add with fewer of them free for the exos of group than it has, one removing a stat of it, and lines of key adding up to less than room."""
    best = {(0, False, 0): 0}
    for type_name, pieces in types.items():
        choices = {}
        for piece, worth in pieces:
            kind = (not piece.without.isdisjoint(group), not piece.malus.isdisjoint(group),
                    piece.lines.get(key, 0))
            choices.setdefault((piece.prysmaradite, kind), []).append(worth)
        best = _filled(best, choices, TYPE_NAME_TO_SLOT_NUMBER.get(type_name, 0), type_name == 'Dofus',
                       len(group))
    return max((worth for (_free, malus, total), worth in best.items() if malus and total < room),
               default=NONE)


def _filled(best, choices, slots, distinct, limit):
    """best, the most by (free pieces, malus worn, total), once the slots of one type are filled or left empty, with one prysmaradite at most."""
    layers = [best] + [{} for _slot in range(slots)]

    def put(layer, state, kind, worth):
        (free, malus, total), before = state
        after = (free + kind[0], malus or kind[1], total + kind[2])
        if after[0] < limit and before + worth > layer.get(after, NONE):
            layer[after] = before + worth

    for (prysmaradite, kind), worths in choices.items():
        if not prysmaradite:
            for worth in sorted(worths, reverse=True)[:slots] if distinct else [max(worths)] * slots:
                for count in reversed(range(slots)):
                    for state in layers[count].items():
                        put(layers[count + 1], state, kind, worth)
    filled = {}
    for count, layer in enumerate(layers):
        for state in layer.items():
            put(filled, state, (0, False, 0), 0)
            for (prysmaradite, kind), worths in choices.items() if count < slots else ():
                if prysmaradite:
                    put(filled, state, kind, max(worths))
    return filled


def _effects(structure, model_input):
    """{item id: what the solver adds to the objective for its effect}, 0 when it takes away."""
    found = {}
    for key, entry in (load_effect_table(structure.game_version) or {'items': {}})['items'].items():
        item = (structure.get_item_by_id(int(key[len('site:'):])) if key.startswith('site:')
                else structure.get_item_by_ankama_id(int(key)))
        if item is not None:
            found[item.id] = max(0, effect_term(entry, model_input.objective_values, model_input.char_level))
    return found


def _points_worth(version, model_input, weights):
    """The most the characteristic points add, each on the tier that pays best."""
    left, worth = model_input.stat_points_to_distribute, 0
    tiers = [(max(weights.get(key, 0), 0) / price, price, width)
             for key, caps in get_soft_caps_for(version, model_input.char_class).items()
             for price, width in zip(TIER_PRICES, tier_widths_after_scroll(caps, 0))]
    for rate, price, width in sorted(tiers, key=lambda tier: -tier[0]):
        spent = left if width is None else min(left, width * price)
        worth += spent * rate
        left -= spent
    return worth
