# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a set is worth on its own readings: the weights, and the weapon hits, crit and range read on that very set, the turns of compared sets at one price."""

import copy
import pickle
import weakref
from collections import namedtuple

from chardata.crit_curve import _set_view, crit_hinges
from chardata.min_stats import solver_maximums
from chardata.range_hinges import range_hinges
from chardata.spell_modifier_values import credited
from chardata.stats_weights import get_stats_weights
from chardata.util import character_own_stats
from chardata.weapon_terms import VERSIONS, turn_per_point, weapon_hit_terms
from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS, STATS_NAMES, get_stat_maximum
from fashionistapulp.item_effects import effect_term, load_effect_table, played_characteristics
from fashionistapulp.model import (EFFECT_WEIGHT_KEYS, MAXIMUM_TRUNCATE, ModelInput, _minimum_bound,
                                   effect_terms_without_a_table)
from fashionistapulp.passives import passives_in_lines
from fashionistapulp.structure import get_current_game_version, get_structure

TOLERANCE = 1e-6
HITS, CRIT, RANGE = 'hits', 'crit', 'range'

#: weights is the solver's objective for the weights alone; hits, crit and range are what each adds to it; turn is the best turn of the set, 0 when compared sets have none to read
OwnValue = namedtuple('OwnValue', 'weights hits crit range turn', defaults=(0,))


def priced_input(model_input, terms=None, reading=None, reach_hinges=()):
    """model_input with the weapon terms, the crit reading and the range hinges a solve adds to the weights."""
    priced = copy.copy(model_input)
    if terms:
        priced.item_terms = terms
    if reading is not None:
        objective = dict(model_input.objective_values)
        if reading.ch is not None:
            objective['ch'] = reading.ch
            priced.crit_hinges = reading.hinges
        if reading.cridam is not None:
            objective['cridam'] = reading.cridam
        priced.objective_values = objective
    if reach_hinges:
        priced.range_hinges = reach_hinges
    return priced


def without_prices(solve_input, weights):
    """solve_input back to weights alone, without what priced_input added."""
    plain = copy.copy(solve_input)
    plain.objective_values = weights
    plain.item_terms, plain.crit_hinges, plain.range_hinges = {}, (), ()
    return plain


def weights_input(char, solution):
    """The weights, maximums and level of char now, with the points, scrolls and options kept on the set of solution: what objective_of reads, without a request or a write."""
    kept = solution.input
    base = {name: kept['base_stats_by_attr'].get(name, 0) for name, _key in STATS_NAMES}
    base.update(character_own_stats(char.level, char.char_class, get_current_game_version()))
    return ModelInput(char.level, base, {}, {}, set(), get_stats_weights(char, persist=False),
                      kept.get('options') or {}, char.char_class, 0, maximum_stats=solver_maximums(char))


def solver_stats(solution, model_input):
    """{stat key: value} as the solver counts each stat: base, points and gear within the caps, no stat derived from another."""
    structure = get_structure()
    version = get_current_game_version()
    gear, points = solution.get_stats_gear(), solution.get_stats() or {}
    caps = get_stat_maximum(version, temporix=bool(model_input.options.get('temporix')))
    stats = {}
    for stat in structure.get_stats_list():
        value = gear.get(stat.key, 0) + points.get(stat.key, 0)
        stats[stat.key] = value + model_input.base_stats_by_attr.get(stat.name, 0)
        if stat.name in caps:
            stats[stat.key] = min(stats[stat.key], caps[stat.name])
    pieces = [item for item in solution.item_list if item.item_added]
    for wearing in list(solution.sets) + pieces:
        for key, name, cap in wearing.get_max_caps():
            if name in caps:
                stats[key] = min(stats[key], cap)
    return stats


def _scored(stats, model_input):
    """stats with each one cut at the maximum above which the build stops scoring it."""
    structure = get_structure()
    scored = dict(stats)
    for name, (value, mode) in (getattr(model_input, 'maximum_stats', None) or {}).items():
        stat = structure.get_stat_by_name(name)
        if stat is not None and mode == MAXIMUM_TRUNCATE and model_input.objective_values.get(stat.key, 0) > 0:
            bound = _minimum_bound(get_current_game_version(), name, value, model_input.char_level)
            scored[stat.key] = min(scored[stat.key], bound)
    return scored


def _given_passives(worn, sets):
    """The spell ids of the passives the worn item ids and the sets give."""
    pieces = {one.id: one.number_of_items for one in sets}
    return {spell_id for spell_id, passive in get_structure().passive_sources.items()
            if worn & set(passive.items)
            or any(pieces.get(set_id, 0) >= fewest for set_id, fewest in passive.sets)}


_effect_rows = weakref.WeakKeyDictionary()


def _rows_of(structure, table):
    """[(item id, entry, the one passive its lines name or None)] of the effect table, read once per structure."""
    read = _effect_rows.get(structure)
    if read is None or read[0] is not table:
        rows = []
        for key, entry in table['items'].items():
            if key.startswith('site:'):
                item = structure.get_item_by_id(int(key[len('site:'):]))
            else:
                item = structure.get_item_by_ankama_id(int(key))
            if item is not None:
                passives = set(passives_in_lines(item.localized_extras))
                rows.append((item.id, entry, next(iter(passives)) if len(passives) == 1 else None))
        read = _effect_rows[structure] = (table, rows)
    return read[1]


def _effects_value(worn, sets, weights, level):
    """What the solver adds for the effects of the worn pieces, a passive several sources give counting once."""
    if not any(weights.get(key, 0) for key in EFFECT_WEIGHT_KEYS):
        return 0
    structure = get_structure()
    table = load_effect_table(get_current_game_version())
    if table is None:
        return sum(term for item_id, term in effect_terms_without_a_table(structure, weights, level).items()
                   if item_id in worn)
    given = _given_passives(worn, sets)
    counted = worn.union(*(structure.passive_sources[spell_id].items for spell_id in given))
    value = 0
    for item_id, entry, shared in _rows_of(structure, table):
        if item_id in counted and (item_id in worn or shared in given):
            value += effect_term(entry, weights, level)
    return value


def objective_of(solution, model_input):
    """The solver's objective for model_input at the set of solution, without a solve."""
    weights = model_input.objective_values
    stats = solver_stats(solution, model_input)
    scored = _scored(stats, model_input)
    worn = {item.id for item in solution.item_list if item.item_added}
    value = sum(weight * scored[key] for key, weight in weights.items()
                if key not in NON_STAT_WEIGHT_KEYS and key in scored)
    value += _effects_value(worn, solution.sets, weights, model_input.char_level)
    value += credited(getattr(model_input, 'modifier_values', None),
                      getattr(model_input, 'modifier_overlaps', None), worn, stats['ap'])
    value += sum(term for item_id, term in (getattr(model_input, 'item_terms', None) or {}).items()
                 if item_id in worn)
    value -= sum(drop * max(0, scored['ch'] - crit)
                 for crit, drop in getattr(model_input, 'crit_hinges', None) or ())
    return value + sum(price for reach, price in getattr(model_input, 'range_hinges', None) or ()
                       if stats['range'] >= reach)


def swap_values(solution, slot, model_input, stat_overrides=None, set_bonuses=True):
    """A function giving objective_of at the set of solution with an item, draconized or not, worn in slot; solution keeps the last one on."""
    built = {}

    def value(item, dracorune=None):
        solution.place_item(item, slot, stat_overrides, dracorune)
        solution.stats_gear = None
        if set_bonuses:
            solution.add_all_sets(built)
        return objective_of(solution, model_input)

    return value


def _solution_of(char, result):
    from chardata.solution import get_solution_from_minimal
    return get_solution_from_minimal(char, pickle.loads(pickle.dumps(result)), refresh_base_stats=False)


def weights_value(char, result, model_input):
    """The solver's objective for model_input at the set `result`."""
    return objective_of(_solution_of(char, result), model_input)


def _turns(char, solutions, model_input):
    """(the best turn of each set, the most turn a point of the played characteristics adds on one of them): the lowest price of the turn, so that added damage has to pay for lost weights on either set; zeros when nothing is read."""
    played = played_characteristics(model_input.objective_values)
    if not played or getattr(char, 'game_version', None) not in VERSIONS:
        return [0] * len(solutions), 0
    views = [_set_view(char, solution) for solution in solutions]
    return ([view.reader.full(view.worn) if view is not None else 0 for view in views],
            max(turn_per_point(view.reader, view.worn, played) if view is not None else 0 for view in views))


def _crit_readings(char, results, model_input, per_point):
    """The crit reading of each set, a price one of them lacks left out of all so that they stay comparable."""
    readings = [crit_hinges(char, result, model_input, per_point=per_point) for result in results]
    if any(reading is None for reading in readings):
        return [None] * len(readings)
    if any(reading.ch is None for reading in readings):
        readings = [reading._replace(ch=None, hinges=()) for reading in readings]
    if any(reading.cridam is None for reading in readings):
        readings = [reading._replace(cridam=None) for reading in readings]
    return readings


def own_values(char, results, model_input):
    """The OwnValue of each set of results, its hits, crit and range read on that very set; several sets share one price of the turn."""
    values = []
    solutions = [_solution_of(char, result) for result in results]
    turns, per_point = _turns(char, solutions, model_input) if len(results) > 1 else ([0], None)
    readings = _crit_readings(char, results, model_input, per_point)
    for result, solution, reading, turn in zip(results, solutions, readings, turns):
        weights = objective_of(solution, model_input)
        added = [objective_of(solution, priced_input(model_input, **prices)) - weights
                 for prices in ({'terms': weapon_hit_terms(char, result, model_input, worn_only=True,
                                                           per_point=per_point)},
                                {'reading': reading},
                                {'reach_hinges': range_hinges(char, result, model_input,
                                                              per_point=per_point)})]
        values.append(OwnValue(weights, *added, turn))
    return values


def same_set(one, other):
    return all(getattr(one, field, None) == getattr(other, field, None)
               for field in ('item_per_slot', 'stats', 'dracorunes', 'transcendences', 'placed_exos'))


def below(score, other):
    """Whether score is under other beyond float noise."""
    return score < other - TOLERANCE * max(1.0, abs(other))


def _ahead_twice(value, other):
    return below(other.weights, value.weights) and below(other.turn, value.turn)


def beats(value, other):
    """Whether the OwnValue value is worth more than other; a set lower on both the weights and the best turn never is."""
    if _ahead_twice(value, other) or _ahead_twice(other, value):
        return value.weights > other.weights
    return below(sum(other[:-1]), sum(value[:-1]))


def counted_beyond_the_weights(kept, other):
    """{'counted': what made kept worth more, 'weights': the weights objective of other} when kept scores lower than other on the weights alone, else None."""
    if not below(kept.weights, other.weights):
        return None
    gains = {part: getattr(kept, part) - getattr(other, part) for part in (HITS, CRIT, RANGE)}
    return {'counted': max(gains, key=gains.get), 'weights': other.weights}
