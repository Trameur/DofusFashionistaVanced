# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Single replacements on the final set of a Max search."""

import copy
import hashlib
import logging
import time
from collections import defaultdict, namedtuple

from chardata.char_blobs import read_char_blob
from chardata.closest_set import maximum_rows, minimum_rows
from chardata.crit_curve import crit_hinges
from chardata.dracorune_locks import KEY as DRACORUNE_LOCKS
from chardata.min_stats import get_min_stats_digested_by_key
from chardata.own_value import (_solution_of, beats, own_values, priced_input, swap_values,
                                weights_input)
from chardata.point_split import best_split
from chardata.range_hinges import range_hinges
from chardata.solution_scores import project_build_score
from chardata.weapon_terms import weapon_hit_terms
from chardata.wear_conditions import reasons_the_build_cannot_wear
from chardata.turn_reach import MIXED, turn_reach
from chardata.weight_tuning import credited_parts, effective_hp, worn_effect_points
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
from fashionistapulp.item_effects import load_effect_table
from fashionistapulp.model import EXO_LOCKS, TRANSCENDENCE_LOCKS, Model
from fashionistapulp.model_pool import borrow_model, return_model
from fashionistapulp.structure import get_structure

logger = logging.getLogger(__name__)

SECONDS = 60
HANDOFF_SECONDS = 10
SOLVE_SECONDS = 4
TRIED = 40
CONFIRMATIONS = 4
STEPS = 3

Levels = namedtuple('Levels', 'turn hp ap mp')
# shown is what the page prints, the rest counts the effects of the worn items the page leaves out
Reading = namedtuple('Reading', 'score turn hp ap mp shown')


class _Expired(Exception):
    """The time of the pass is over, or its search was stopped."""


def _time_left(deadline, worker):
    end = min(deadline, time.monotonic() + SECONDS)
    if worker is not None:
        end = min(end, worker.ends - HANDOFF_SECONDS)

    def left():
        seconds = end - time.monotonic()
        if seconds <= 0 or (worker is not None and worker.cancelled.is_set()):
            raise _Expired()
        return seconds

    return left


def _read(char, solution, left, floor=None):
    """The Reading of a set with its item effects counted, None when it has no turn or does not hold against floor."""
    effects = load_effect_table(char.game_version)
    totals = solution.get_stats_total()
    ap, mp = (totals[stat] + worn_effect_points(char, solution, effects, stat) for stat in ('ap', 'mp'))
    shown = Levels(None, effective_hp(totals), totals['ap'], totals['mp'])
    if floor is not None and (shown.ap < floor.shown.ap or shown.mp < floor.shown.mp):
        return None
    left()
    credit = credited_parts(char, solution, effects)
    left()
    if credit is None:
        return None
    if floor is not None and not _held(floor, Levels(credit.turn, credit.ehp, ap, mp)):
        return None
    turn = _shown_turn(char, solution)
    left()
    if not turn:
        return None
    reading = Reading(None, credit.turn, credit.ehp, ap, mp, shown._replace(turn=turn))
    if floor is not None and not _holds(floor, reading):
        return None
    score = project_build_score(char, solution)
    left()
    if score is None or score.weapon_hits is None:
        raise ValueError('incomplete reading of the worn set')
    return reading._replace(score=score.total)


def _shown_turn(char, solution):
    from chardata.presets import _panel_turn
    return _panel_turn(char, solution, count_reach=turn_reach(char) != MIXED)


def _better(before, after):
    return after is not None and after.score > before.score and _holds(before, after)


def _holds(before, after):
    return _held(before, after) and _held(before.shown, after.shown)


def _held(before, after):
    if not (after.turn >= before.turn and after.ap >= before.ap and after.mp >= before.mp):
        return False
    if after.hp >= before.hp:
        return True
    return (before.turn > 0 and before.hp > 0
            and (before.hp - after.hp) * before.turn
            <= 3 * (after.turn - before.turn) * before.hp)


def _prices(char, current, model_input, left):
    hinges = range_hinges(char, current, model_input)
    left()
    reach = max((value for value, _price in hinges), default=None)
    terms = weapon_hit_terms(char, current, model_input, range_total=reach)
    left()
    reading = crit_hinges(char, current, model_input, terms)
    left()
    return priced_input(weights_input(char, _solution_of(char, current)), terms, reading, hinges)


def _ranked(char, current, model_input, model, left):
    worn = current.item_per_slot
    prices = _prices(char, current, model_input, left)
    excluded = set(worn.values()).union(model_input.forbidden_equips or ())
    choices = defaultdict(list)
    for item in model.structure.get_available_items_list():
        left()
        if item.id not in excluded and not item.removed and model._could_be_worn(item):
            choices[model.structure.get_type_name_by_id(item.type)].append(item)
    rows = []
    for slot, old in worn.items():
        if not old or (model_input.locked_equips or {}).get(slot):
            continue
        left()
        value = swap_values(_solution_of(char, current), slot, prices, model_input.stat_overrides)
        for item in choices[SLOT_NAME_TO_TYPE[slot]]:
            left()
            rows.append((value(item), slot, item.id))
    left()
    return sorted(rows, reverse=True)


def _legal(char, minimal, item, minimums):
    solution = _solution_of(char, minimal)
    if solution.get_all_project_violations(item.type, minimums):
        return None
    if all(row['met'] for row in minimum_rows(char, solution) + maximum_rows(char, solution)):
        return solution
    return None


def _replace(current, slot, item_id):
    trial = copy.copy(current)
    trial.item_per_slot = dict(current.item_per_slot, **{slot: item_id})
    for field in ('dracorunes', 'transcendences', 'placed_exos'):
        placed = getattr(current, field, None)
        if placed and slot in placed:
            setattr(trial, field, {key: value for key, value in placed.items() if key != slot})
    return trial


def _shortlist(char, current, before, model_input, model, minimums, left):
    better = []
    tried = 0
    kept_to_confirm = left() / 2.0
    for _value, slot, item_id in _ranked(char, current, model_input, model, left):
        if left() < kept_to_confirm:
            break
        item = model.structure.get_item_by_id(item_id)
        trial = _replace(current, slot, item_id)
        if reasons_the_build_cannot_wear(char, item, trial.item_per_slot.values()):
            continue
        left()
        solution = _legal(char, trial, item, minimums)
        if solution is None:
            continue
        reading = _read(char, solution, left, before)
        if _better(before, reading):
            better.append((reading.score, item, trial.item_per_slot))
        tried += 1
        if tried == TRIED:
            break
    return sorted(better, key=lambda row: -row[0])[:CONFIRMATIONS]


def _locks_hold(found, options):
    for key, field in ((DRACORUNE_LOCKS, 'dracorunes'), (TRANSCENDENCE_LOCKS, 'transcendences'),
                       (EXO_LOCKS, 'placed_exos')):
        placed = getattr(found, field, None) or {}
        for slot, value in (options.get(key) or {}).items():
            if placed.get(slot) != (found.item_per_slot.get(slot), value):
                return False
    return True


def _confirm(model, slots, left):
    # Setting up with temporary locks would allow otherwise incompatible pieces together.
    worn = {slot: item for slot, item in slots.items() if item}
    original = model.input
    if any(item and worn.get(slot) != item for slot, item in original['locked_equips'].items()):
        return None
    model.modify_locked_equip_constraints(worn)
    limit = min(SOLVE_SECONDS, int(left()) - 1)
    if limit < 1:
        raise _Expired()
    model.problem.run(time_limit=limit)
    left()
    if model.get_solved_status() != 'Optimal' or not model._solution_holds(()):
        return None
    if left() > model._FEWEST_RUNES_SECONDS:
        model._spend_fewest_runes()
        left()
    try:
        model.input = dict(original, locked_equips=worn)
        found = model.get_result_minimal()
    finally:
        model.input = original
    if found.item_per_slot == worn and _locks_hold(found, original['options']):
        return found
    return None


def _next(char, current, before, model_input, model, minimums, left):
    choices = _shortlist(char, current, before, model_input, model, minimums, left)
    for _score, item, slots in choices:
        left()
        found = _confirm(model, slots, left)
        if found is None:
            continue
        left()
        found = best_split(char, found.stats, found)[1]
        left()
        solution = _legal(char, found, item, minimums)
        if solution is not None:
            reading = _read(char, solution, left, before)
            if _better(before, reading) and _worth_more(char, found, current, model_input, left):
                return found, reading
    return None


def _worth_more(char, found, current, model_input, left):
    """Whether found beats current once one price of the turn values both, the score pricing each at its own."""
    one, other = own_values(char, (found, current), model_input)
    left()
    return beats(one, other)


def _input_key(char, model_input):
    """What the solver was asked, bans and owned items included, and the forge the page reads the weapon with."""
    parts = (model_input.cache_key(), char.weapon_forge or '')
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def _worn_after_swaps(char, first, settings, asked):
    """The worn set when an earlier pass left it on the same settings, rules and game data, else None."""
    from fashionistapulp.model import SOLVER_RULES_REVISION
    worn = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    if not (getattr(worn, 'swapped', False) and settings is not None
            and getattr(worn, 'settings_key', None) == settings
            and getattr(worn, 'swapped_for', None) == asked
            and getattr(worn, 'rules', None) == SOLVER_RULES_REVISION
            and getattr(worn, 'data_version', '') == getattr(first, 'data_version', None)):
        return None
    structure = get_structure(char.game_version)
    items = [structure.get_item_by_id(item_id)
             for item_id in worn.item_per_slot.values() if item_id is not None]
    if any(item is None or item.removed for item in items):
        return None
    item_ids = {item.id for item in items}
    if any(reasons_the_build_cannot_wear(char, item, item_ids) for item in items):
        return None
    return worn


def _kept(first, found, asked):
    found.proven = None
    found.swapped = True
    found.swapped_for = asked
    vars(found).pop('search', None)
    for field in ('data_version', 'settings_key', 'rules', 'candidate_pool', 'solve_seconds'):
        if hasattr(first, field):
            setattr(found, field, getattr(first, field))
    return found.stats, found


def improve(char, model_input, stats, first, deadline, worker=None, settings=None, steps=STEPS):
    """The stats and set to store, an earlier pass's own when it is still the better. Only a fully checked step survives a timeout."""
    started = time.monotonic()
    best = start = stats, first
    model = None
    pooled = not model_input.stat_overrides
    try:
        left = _time_left(deadline, worker)
        asked = _input_key(char, model_input)
        worn = _worn_after_swaps(char, first, settings, asked)
        if worn is None and not steps:
            return best
        left()
        before = _read(char, _solution_of(char, first), left)
        if before is None:
            return best
        if worn is not None:
            worn = best_split(char, worn.stats, worn)[1]
            left()
            reading = _read(char, _solution_of(char, worn), left, before)
            if _better(before, reading) and _worth_more(char, worn, first, model_input, left):
                before = reading
                best = start = worn.stats, worn
        if not steps:
            return best
        minimums = get_min_stats_digested_by_key(char)
        left()
        model = borrow_model() if pooled else Model(stat_overrides=model_input.stat_overrides)
        left()
        model.setup(model_input)
        for _step in range(steps):
            left()
            choice = _next(char, best[1], before, model_input, model, minimums, left)
            if choice is None:
                break
            left()
            found, before = choice
            best = _kept(first, found, asked)
    except _Expired:
        pass
    except Exception:
        logger.warning('could not finish the last swaps of char %s', getattr(char, 'id', '?'),
                       exc_info=True)
        return start
    if pooled and model is not None:
        return_model(model)
    if best is not start and getattr(first, 'solve_seconds', None) is not None:
        best[1].solve_seconds = first.solve_seconds + time.monotonic() - started
    return best
