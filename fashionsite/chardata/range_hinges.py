# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What reaching each total range adds to the best turn of a Ranged build, read on the first set of a two-solve run."""

import logging
import math
import pickle

from chardata.turn_reach import MIN_DISTANCE, RANGED, deals_damage, turn_distance, turn_reach
from chardata.weapon_terms import CHARACTERISTIC_STEP, VERSIONS, TurnReader
from fashionistapulp.dofus_constants import TYPE_NAME_TO_SLOT_NUMBER, get_stat_maximum
from fashionistapulp.item_effects import played_characteristics
from fashionistapulp.model import MAXIMUM_ABSOLUTE

logger = logging.getLogger(__name__)

RANGE = 'Range'
DIGITS = 6
TOLERANCE = 1e-9


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def lowest_range(game_version, level=None, forbidden=()):
    """The lowest total range the gear can sum to: the most negative pieces each slot takes and the most negative tier of each set."""
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    stat_id = structure.get_stat_by_key('range').id
    by_type = {}
    for item in structure.get_available_items_list():
        if (level is not None and item.level > level) or item.id in forbidden:
            continue
        value = sum(amount for line_id, amount in item.stats if line_id == stat_id)
        if value < 0:
            type_name = structure.get_type_name_by_id(item.type)
            by_type.setdefault(type_name, []).extend([value] * (2 if type_name == 'Ring' else 1))
    total = sum(sum(sorted(values)[:TYPE_NAME_TO_SLOT_NUMBER.get(type_name, 1)])
                for type_name, values in by_type.items())
    for item_set in structure.get_sets_list():
        total += min([0] + [amount for _count, line_id, amount in item_set.bonus
                            if line_id == stat_id])
    return total


def range_bounds(game_version, model_input, distance=MIN_DISTANCE):
    """(lowest, highest) total range a hinge can ask: above the player's floor, from 1 at 2 cells and from above the gear's lowest range farther, within the cap and the player's maximum."""
    floor = _number((model_input.minimum_stats or {}).get(RANGE))
    if distance <= MIN_DISTANCE:
        lowest = max(1, math.ceil(floor) + 1) if floor is not None else 1
    else:
        lowest = lowest_range(game_version, getattr(model_input, 'char_level', None),
                              set(getattr(model_input, 'forbidden_equips', None) or ())) + 1
        if floor is not None:
            lowest = max(lowest, math.ceil(floor) + 1)
    options = getattr(model_input, 'options', None) or {}
    highest = get_stat_maximum(game_version, temporix=bool(options.get('temporix'))).get(RANGE)
    entry = (getattr(model_input, 'maximum_stats', None) or {}).get(RANGE)
    if entry and entry[1] == MAXIMUM_ABSOLUTE and _number(entry[0]) is not None:
        highest = entry[0] if highest is None else min(highest, entry[0])
    return lowest, highest


def range_thresholds(spells, distance, lowest=1, highest=None):
    """The total ranges, ascending, at which one more damaging spell the range stat lengthens reaches distance."""
    out = set()
    for castable in spells:
        reach = getattr(castable, 'reach', None)
        if reach is None or not getattr(castable, 'modifiable_range', False):
            continue
        if not deals_damage(castable) or (getattr(castable, 'min_reach', 0) or 0) >= distance:
            continue
        needed = distance - reach
        if needed >= lowest and (highest is None or needed <= highest):
            out.add(needed)
    return sorted(out)


def hinges_on(reader_at, worn, stats, weights, thresholds, per_point=None):
    """((total range, objective value), ...) where the turn rises, priced like the weapon terms: at per_point when given, else per point of the played characteristics, read where every threshold is reached."""
    played = played_characteristics(weights)
    if not played or not thresholds:
        return ()
    if not per_point:
        reached = reader_at(max(stats.get('range', 0) or 0, thresholds[-1]))
        with_worn = reached.full(worn)
        raised = reached.full(worn, {key: CHARACTERISTIC_STEP for key in played})
        per_point = (raised - with_worn) / float(CHARACTERISTIC_STEP * len(played))
    if per_point <= 0:
        return ()
    paid = sum(weights.get(key, 0) for key in played) / float(len(played))
    below = reader_at(thresholds[0] - 1).full(worn)
    hinges = []
    for total in thresholds:
        turn = reader_at(total).full(worn)
        if turn > below + TOLERANCE * max(1.0, abs(below)):
            hinges.append((total, round((turn - below) / per_point * paid, DIGITS)))
            below = turn
    return tuple(hinges)


def range_hinges(char, result, model_input, per_point=None, target=None):
    """The range hinges of the second solve, read on the first set `result`, its turn priced at per_point and cast on the target when given; () unless the build plays a Ranged turn its range can lengthen."""
    game_version = getattr(char, 'game_version', None)
    if result is None or game_version not in VERSIONS or turn_reach(char) != RANGED:
        return ()
    weights = model_input.objective_values
    if not played_characteristics(weights):
        return ()
    from chardata.solution import get_solution_from_minimal
    from chardata.spell_combo import castable_spells, combat_ap
    from chardata.spell_modifiers import worn_spell_modifiers
    from chardata.spells_view import _weapon_castable
    from chardata.temporix_mode import solution_uses_temporix
    try:
        solution = get_solution_from_minimal(char, pickle.loads(pickle.dumps(result)),
                                             refresh_base_stats=False)
        stats = dict(solution.get_stats_total())
    except Exception:
        logger.exception('could not read the first set of char %s for range hinges',
                         getattr(char, 'id', '?'))
        return ()
    distance = turn_distance(char)
    ap = combat_ap(stats.get('ap'), game_version,
                   temporix=solution_uses_temporix(solution, game_version))
    spells = castable_spells(char.char_class, char.level, game_version,
                             modifiers=worn_spell_modifiers(solution, game_version))
    if not ap or not spells:
        return ()
    thresholds = range_thresholds(spells, distance,
                                  *range_bounds(game_version, model_input, distance))

    def reader_at(total):
        return TurnReader(dict(stats, range=total), spells, ap, game_version, char.level, RANGED,
                          distance, target)
    return hinges_on(reader_at, _weapon_castable(solution, RANGED, distance), stats, weights,
                     thresholds, per_point)
