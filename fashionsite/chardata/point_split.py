# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Among the ways to spread the characteristic points that weigh the same, the one with the best turn."""

import copy
import logging
import time
from collections import defaultdict, namedtuple
from itertools import permutations

from chardata.base_stats_view import solver_point_caps
from chardata.closest_set import maximum_rows, minimum_rows
from chardata.fight_value import read_aim
from chardata.own_value import _solution_of, below, objective_of, weights_input
from chardata.presets import (_panel_turn, counts_damage, shown_effective_hp, short_of_floors,
                              solved_aspects, stored_choices)
from chardata.smart_build import get_char_aspects
from chardata.solution_scores import project_build_score
from fashionistapulp.dofus_constants import (STATS_NAMES, get_soft_caps_for, scrolls_push_cost_curve,
                                             tier_widths_after_scroll)

logger = logging.getLogger(__name__)

CPU_SECONDS = 1.0
SECONDS = 3.0

ELEMENTS = ('str', 'int', 'cha', 'agi')
TIER_COSTS = (0.5, 1, 2, 3, 4, 5)
#: box: the characteristic it lives on without the turn showing it
BOX_STATS = {'heal': 'int', 'pp': 'cha', 'pods': 'str'}

Reading = namedtuple('Reading', 'solution weights hp ap mp short')


def _tiers(char, result):
    """{element: [(cost of a point, points)]} up to the most the points may give."""
    version = char.game_version
    soft_caps, most = get_soft_caps_for(version, char.char_class), solver_point_caps(char)
    scrolls = result.input['base_stats_by_attr'] if scrolls_push_cost_curve(version) else {}
    tiers = {}
    for name, key in STATS_NAMES:
        left, tiers[key] = most.get(key, float('inf')), []
        for cost, width in zip(TIER_COSTS, tier_widths_after_scroll(soft_caps[key], scrolls.get(name, 0))):
            given = left if width is None else min(width, left)
            tiers[key].append((cost, given))
            left -= given
            if width is None:
                break
    return tiers


def _cost(tiers, value):
    cost = 0
    for price, width in tiers:
        taken = min(value, width)
        cost += price * taken
        value -= taken
        if value <= 0:
            return cost
    return float('inf')


def _spent(tiers, points):
    return sum(_cost(tiers[key], points.get(key, 0)) for key in tiers)


def _budget(char):
    return 5 * (char.level - 1)


def _affordable(tiers, fixed, total, budget):
    """The cheapest {element: points} of total with the fixed ones kept, None when it costs more than budget."""
    split = dict(dict.fromkeys(tiers, 0), **fixed)
    left = total - sum(fixed.values())
    for _price, width, key in sorted((price, width, key) for key in tiers if key not in fixed
                                     for price, width in tiers[key]):
        taken = min(left, width)
        split[key] += taken
        left -= taken
    if left or _spent(tiers, split) > budget:
        return None
    return split


def _corners(tiers, total, budget):
    """The splits of total within budget that give the most to one element, then to the next, in every order."""
    corners = []
    for order in permutations(tiers):
        fixed, split = {}, _affordable(tiers, {}, total, budget)
        if split is None:
            return []
        for key in order:
            low, high = split[key], total - sum(fixed.values())
            while low < high:
                middle = (low + high + 1) // 2
                more = _affordable(tiers, dict(fixed, **{key: middle}), total, budget)
                if more is None:
                    high = middle - 1
                else:
                    low, split = middle, more
            fixed[key] = low
        if fixed not in corners:
            corners.append(fixed)
    return corners


def _between(start, end, share, steps):
    """The whole split share / steps of the way from start to end, with the same total."""
    split = {key: start[key] + (end[key] - start[key]) * share // steps for key in start}
    missing = sum(start.values()) - sum(split.values())
    for key in sorted(split, key=lambda one: split[one] - end[one])[:missing]:
        split[key] += 1
    return split


def _with(result, split):
    found = copy.copy(result)
    found.stats = dict(result.stats, **split)
    return found


def _breaks_a_rule(char, solution):
    return (any(solution.get_violations_on_item(item) for item in solution.item_list if item.item_added)
            or not all(row['met'] for row in minimum_rows(char, solution) + maximum_rows(char, solution)))


def _read(char, result, model_input=None):
    """(the Reading of a set or None when it breaks a rule, the input its weights are read with)."""
    solution = _solution_of(char, result)
    model_input = model_input or weights_input(char, solution)
    if _breaks_a_rule(char, solution):
        return None, model_input
    totals = solution.get_stats_total()
    floors = (getattr(result, 'guard', None) or {}).get('floors') or {}
    return Reading(solution, objective_of(solution, model_input), shown_effective_hp(totals),
                   totals['ap'], totals['mp'], set(short_of_floors(floors, totals))), model_input


def _holds(before, after):
    return (after is not None and not below(after.weights, before.weights) and after.hp >= before.hp
            and after.ap >= before.ap and after.mp >= before.mp and after.short <= before.short)


def _farthest(char, result, corner, tiers, before, model_input, in_time):
    """(set, Reading) of the last split towards corner that holds against before, None when none does."""
    points = {key: result.stats.get(key, 0) for key in corner}
    steps = max(abs(corner[key] - points[key]) for key in corner)
    held, low, high, share = None, 0, steps, steps
    while low < high and in_time():
        found = _with(result, _between(points, corner, share, steps))
        after = None
        if _spent(tiers, found.stats) <= _budget(char):
            after, _input = _read(char, found, model_input)
        if _holds(before, after):
            held, low = (found, after), share
        else:
            high = share - 1
        share = (low + high + 1) // 2
    return held


def _tied(weights, stats):
    """The groups of elements with one weight and points to move."""
    groups = defaultdict(list)
    for key in ELEMENTS:
        if weights.get(key, 0) > 0:
            groups[weights[key]].append(key)
    return [keys for keys in groups.values() if len(keys) > 1 and any(stats.get(key) for key in keys)]


def _in_time():
    cpu, clock = time.thread_time(), time.monotonic()
    return lambda: time.thread_time() - cpu < CPU_SECONDS and time.monotonic() - clock < SECONDS


def _offers(char, tiers, points, groups):
    """[[corner, ...]] by group, without the split of points nor those that lower what a box of the build lives on."""
    held_up = {BOX_STATS[box] for box in solved_aspects(get_char_aspects(char), stored_choices(char)[0])
               if box in BOX_STATS}
    offers = []
    for keys in groups:
        others = _spent({key: tiers[key] for key in tiers if key not in keys}, points)
        corners = _corners({key: tiers[key] for key in keys}, sum(points.get(key, 0) for key in keys),
                           _budget(char) - others)
        offers.append([corner for corner in corners
                       if any(corner[key] != points.get(key, 0) for key in keys)
                       and not any(corner[key] < points.get(key, 0) for key in held_up.intersection(keys))])
    return offers


def _best(char, result):
    before, model_input = _read(char, result)
    if before is None:
        return result
    tiers = _tiers(char, result)
    offers = _offers(char, tiers, result.stats, _tied(model_input.objective_values, result.stats))
    if not any(offers):
        return result
    best_turn = _panel_turn(char, before.solution, count_reach=True)
    if not best_turn:
        return result
    in_time = _in_time()
    score = project_build_score(char, before.solution)
    best = result
    for corners in offers:
        start = best
        for corner in corners:
            held = _farthest(char, start, corner, tiers, before, model_input, in_time)
            if held is None or not in_time():
                continue
            found, after = held
            turn = _panel_turn(char, after.solution, count_reach=True)
            if turn and turn > best_turn and _scores_as_much(char, score, after.solution):
                best, best_turn = found, turn
    return best


def _scores_as_much(char, before, solution):
    """Whether the page would show no less than the score before, the hits of the weapon included."""
    after = project_build_score(char, solution)
    return before is not None and after is not None and not below(after.total, before.total)


def best_split(char, stats, result):
    """(points, set) with the tied points where the best turn is highest, the same objects when nothing gains."""
    try:
        if (not char.allow_points_distribution or not getattr(result, 'item_per_slot', None)
                or not getattr(result, 'stats', None) or not counts_damage(char)
                or read_aim(char)[0] is not None):
            return stats, result
        found = _best(char, result)
    except Exception:
        logger.exception('could not split the points of char %s', getattr(char, 'id', '?'))
        return stats, result
    return (stats, result) if found is result else (found.stats, found)
