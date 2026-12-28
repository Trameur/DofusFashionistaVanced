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

import copy
import json
import logging
import math
import threading
import time
import zlib
from contextlib import contextmanager

from django.utils.translation import gettext_lazy
from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.http import Http404, HttpResponseRedirect
from django.utils import timezone
from django.views.decorators.http import require_POST
import pickle
from chardata.char_blobs import read_char_blob
from chardata.crit_curve import SCOPE_LEVEL as CRIT_SCOPE_LEVEL, VERSIONS as CRIT_VERSIONS, crit_hinges
from chardata.data_versions import current_data_version

from chardata.dracorune_locks import KEY as LOCKS_KEY, valid_locks
from chardata import piece_additions
from chardata.fight_value import ROUNDS, aimed_input, best_fight, read_aim
from chardata.lock_forbid import (get_inclusions_dict, get_all_exclusions_ids,
                                  get_empty_slots, repeats_ring, set_item_included)
from chardata.inventory_solver import (get_inventory_solver_settings,
    apply_inventory_restriction, get_effective_stat_overrides, rings_by_copies)
from chardata.min_stats import get_min_stats_digested, solver_maximums
from chardata.own_value import (beats, below, counted_beyond_the_weights, own_values, priced_input,
                                same_set, weights_value, without_prices)
from chardata.base_stats_view import solver_point_caps
from chardata.build_saves import locks_the_build
from chardata.proof import settings_key
from chardata.required_passives import known_required_passives
from chardata.resource_ban import items_the_ban_forbids
from chardata.models import Char, CharBaseStats, SolutionMemory
from chardata.presets import (WEIGHTS_ONLY_OPTION, balanced_weights, counts_damage,
                              cross_reading, guard_minimums, guard_plan, guard_reading,
                              guarded_stats, plays_an_element, short_of_floors, stat_floors,
                              weights_only)
from chardata.smart_build import get_char_aspects
from chardata.solver_rules import (rules_are_current, rules_of, rules_widened,
                                   set_may_be_refused)
from chardata.solver_slots import SolverRefused, refused_response, solver_turn
from chardata.solution import set_minimal_solution
from chardata.solution_history import keep_worn_set, record_solution_generation
from chardata.solution_memory import DatabaseSolutionMemory, _beats, memory_hash
from chardata.solution_scores import store_weapon_hits
from chardata.spell_modifier_values import (modifier_values, pays_at_the_true_turn,
                                            turn_changers)
from chardata.stats_weights import get_stats_weights
from chardata.range_hinges import range_hinges
from chardata.turn_reach import MIN_DISTANCE, MIXED, turn_distance, turn_reach
from chardata.util import get_char_or_raise, get_base_stats_by_attr, base_stats_by_attr_for, \
    remove_cache_for_char, version_reverse, build_section_url
from chardata.util_views import error
from chardata.weapon_terms import VERSIONS as WEAPON_HIT_VERSIONS, weapon_hit_terms
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION, exos_global
from fashionistapulp import lpproblem, temporix
from fashionistapulp.model import (MAXIMUM_ABSOLUTE, Model, ModelInput,
                                    REQUIRED_PASSIVES_OPTION, SOLVER_RULES_REVISION,
                                    TRANSCENDENCE_OPTION,
                                    dracorune_count,
                                    readable_runes, readable_transcendence_runes,
                                    transcendence_count)
from fashionistapulp.transcendence_terms import transcendence_slot_count
from fashionistapulp.game_versions import is_dofus
from fashionistapulp.model_pool import create_model, borrow_model, return_model
from fashionistapulp.structure import get_current_game_version, get_structure


if not settings.DEBUG and is_dofus(get_current_game_version()):
    create_model()

logger = logging.getLogger(__name__)

MEMORY = DatabaseSolutionMemory()

#: Wall clock of all the solves of one guarded request; gunicorn and nginx cut a request at 120 s
GUARD_BUDGET_SECONDS = 95
BALANCED_SECONDS = 30
MIN_SOLVE_SECONDS = 10
#: Limits of the two solves looking for the set closest to the minimums, MIN_SOLVE_SECONDS kept for the second
CLOSEST_SECONDS = 50
CLOSEST_TIE_BREAK_SECONDS = 30
#: What a search still without a set leaves to the closest one
CLOSEST_RESERVE_SECONDS = 40
#: Seconds a fresh model took to build and set up, per game version; FIRST_BUILD_SECONDS before the first
_BUILD_SECONDS = {}
FIRST_BUILD_SECONDS = 20
#: Times the usual solver limit and request budget, above 1 inside longer_search only
_SCALE = 1
_LOCAL = threading.local()


class SearchNeeded(Exception):
    """Raised inside memory_only where a solve would start the solver."""


@contextmanager
def memory_only(scale=1):
    """Solves in the block answer from the solution memory alone, as well as a search of scale asks, raising SearchNeeded otherwise."""
    _LOCAL.memory_only = scale
    try:
        yield
    finally:
        _LOCAL.memory_only = False


def _no_solver_here():
    if getattr(_LOCAL, 'memory_only', False):
        raise SearchNeeded()


def deadline_in(seconds):
    return time.monotonic() + seconds


def _warn_if_unproven(char, solved_status, proven):
    """Log when the solver stopped on time instead of proving the optimum; fresh solves only."""
    if solved_status != 'Optimal' or proven:
        return
    logger.warning(
        'solver stopped on time for char %s (%s): showing the best set it '
        'found, which is not a proven optimum',
        getattr(char, 'id', '?'), getattr(char, 'game_version', '?'))

@contextmanager
def longer_search(scale):
    """Solves in the block run with scale times the usual solver limit and budget; one per process."""
    global _SCALE
    previous = lpproblem.SOLVER.timeLimit
    _SCALE = scale
    lpproblem.SOLVER.timeLimit = lpproblem.TIME_LIMIT_SECONDS * scale
    try:
        yield
    finally:
        _SCALE = 1
        lpproblem.SOLVER.timeLimit = previous


def _budget_seconds():
    return GUARD_BUDGET_SECONDS * max(1, _SCALE)


def searched_seconds(result):
    """The longest solver limit behind a remembered set: its own, its continued searches, or a longer search it withstood."""
    search = getattr(result, 'search', None) or {}
    return max(getattr(result, 'time_limit', None) or lpproblem.TIME_LIMIT_SECONDS,
               search.get('limit') or 0, getattr(result, 'unbeaten_seconds', None) or 0)


def remembered_in_full(request, char, scale):
    """Whether every solve of an aimed search is remembered as well as scale asks; nothing is stored on the build."""
    from chardata.search_effort import scale_of
    level = 'max' if scale == scale_of('max') else None
    try:
        with memory_only(scale):
            _fashion(request, char.id, char, False, None, store=lambda *_found: None, level=level)
    except SearchNeeded:
        return False
    return True


def settles(remembered, scale=1):
    """Whether a remembered solve answers a search of scale times the usual limit: a proof, or a set searched that long."""
    if remembered is None:
        return False
    status, _stats, result = remembered
    if result is None:
        return status == 'Infeasible'
    return (scale <= 1 or bool(getattr(result, 'proven', None))
            or searched_seconds(result) >= lpproblem.TIME_LIMIT_SECONDS * scale)


def _keep_longer(model_input, remembered, found):
    """Keeps the better of two sets; a remembered set the longer search did not beat now stands for that search."""
    MEMORY.keep_better(model_input, found, False)
    if found[2] is None or _beats(found, remembered):
        return
    longer = searched_seconds(found[2])
    if longer > searched_seconds(remembered[2]):
        remembered[2].unbeaten_seconds = longer
        _overwrite_memory(model_input, remembered)


@contextmanager
def _solver_time_limit(deadline, longest=None):
    """CBC's limit cut to what is left before deadline and to longest seconds, yielded; None keeps the usual one."""
    limits = [] if deadline is None else [int(deadline - time.monotonic())]
    if longest is not None:
        limits.append(longest)
    limit = max(min(limits), MIN_SOLVE_SECONDS) if limits else None
    if limit is None or limit >= lpproblem.TIME_LIMIT_SECONDS * _SCALE:
        yield None
        return
    # One solver object per process; gunicorn's sync workers serve one request at a time
    previous = lpproblem.SOLVER.timeLimit
    lpproblem.SOLVER.timeLimit = limit
    try:
        yield limit
    finally:
        lpproblem.SOLVER.timeLimit = previous

def get_options(request, char_id):
    return _options_for(get_char_or_raise(request, char_id))


def _options_for(char):
    options = read_char_blob(char.options, {}, 'options', char)
    model_options = {'ap_exo': options.get('ap_exo', False),
                     'range_exo': options.get('range_exo', False),
                     'mp_exo': options.get('mp_exo', False),
                     'dofus': options.get('dofus', True),
                     'dragoturkey': options.get('dragoturkey', True),
                     'seemyool': options.get('seemyool', True),
                     'rhineetle': options.get('rhineetle', True),
                     'prysmaradite': options.get('prysmaradite', False),
                     'shields': options.get('shields', True),
                     'trophies': options.get('trophies', True)}
    model_options.update(temporix_model_option(options, char.game_version))
    locks = (valid_locks(options[LOCKS_KEY], get_inclusions_dict(char), char.game_version)
             if LOCKS_KEY in options else {})
    model_options.update(dracorune_model_option(options, char.game_version, locks))
    additions = piece_additions.model_options(options, get_inclusions_dict(char), char.game_version)
    if piece_additions.exos_placed(char.game_version) and exos_global(options):
        model_options[EXO_PLACEMENT_OPTION] = EXO_GLOBAL
        additions.pop(piece_additions.EXO_LOCKS, None)
    model_options.update(transcendence_model_option(
        options, char.game_version, additions.get(piece_additions.TRANSCENDENCE_LOCKS)))
    model_options.update(additions)
    model_options.update(required_passives_model_option(options, char.level))
    return model_options


def required_passives_model_option(options, level=None):
    """The passives the build requires, only when it requires some this version can give."""
    required = known_required_passives(options, level=level)
    return {REQUIRED_PASSIVES_OPTION: required} if required else {}


def transcendence_model_option(options, game_version, locks=None):
    """The transcendence runes a build allows, only when it allows some and the version offers them and can read its runes file; the runes of locked pieces count in them."""
    count = max(transcendence_count(options), len(locks or {}))
    if (not count or not transcendence_slot_count(game_version)
            or not readable_transcendence_runes(game_version)):
        return {}
    return {TRANSCENDENCE_OPTION: count}


def dracorune_model_option(options, game_version, locks=None):
    """The runes a build allows, only when it allows some and the version has a runes file; the runes of locked pieces count in them."""
    count = max(dracorune_count(options), len(locks or {}))
    if not count or readable_runes(game_version) is None:
        return {}
    if locks:
        return {'dracorunes': count, LOCKS_KEY: dict(locks)}
    return {'dracorunes': count}


def temporix_model_option(options, game_version):
    """TemporiX flag for the cache key: Touch only, carrying the rule version."""
    if not temporix.version_has_temporix(game_version):
        return {}
    return {'temporix': (temporix.RULE_VERSION
                         if temporix.is_on(options, game_version) else False)}


def _model_input(request, char, weights, base_rows=None):
    """The solver input of the build's current settings."""
    min_stats = get_min_stats_digested(char)
    model_options = get_options(request, char.id) if base_rows is None else _options_for(char)

    inclusions_dic = get_inclusions_dict(char)
    if repeats_ring(char, 'ring2', inclusions_dic.get('ring2'), inclusions_dic):
        del inclusions_dic['ring2']
    exclusions = get_all_exclusions_ids(char)
    inv_mode, inv_folder = get_inventory_solver_settings(char)
    single_copies = None
    if inv_mode == 'only':
        exclusions = apply_inventory_restriction(char, exclusions, inv_folder)
        single_copies, _twice = rings_by_copies(char, inv_folder)
    exclusions = set(exclusions) | items_the_ban_forbids(
        char, get_structure(), set(inclusions_dic.values()))
    # Manual per-project overrides win over the inventory rolls.
    stat_overrides = get_effective_stat_overrides(char)

    # An owned item's exo rides on the item, see Model._apply_stat_overrides

    base_stats_by_attr = (get_base_stats_by_attr(request, char.id) if base_rows is None
                          else base_stats_by_attr_for(char, base_rows))

    if char.allow_points_distribution:
        stat_points_to_distribute = 5 * (char.level -1)
    else:
        stat_points_to_distribute = 0

    # TODO: Sanity check input.
    return ModelInput(char.level,
                      base_stats_by_attr,
                      min_stats,
                      inclusions_dic,
                      set(exclusions),
                      weights,
                      model_options,
                      char.char_class,
                      stat_points_to_distribute,
                      [slot for slot in get_empty_slots(char) if not inclusions_dic.get(slot)],
                      stat_overrides,
                      gender=char.gender or 0,
                      char_name=get_structure().name_a_piece_asks_for(
                          char.char_name or ''),
                      maximum_stats=solver_maximums(char),
                      point_caps=solver_point_caps(char),
                      aim=read_aim(char)[0],
                      single_copies=single_copies)


def prices_spell_modifiers():
    return bool(getattr(settings, 'PRICE_SPELL_MODIFIERS', False))


def _solution_of(char, result):
    from chardata.solution import get_solution_from_minimal
    return get_solution_from_minimal(char, pickle.loads(pickle.dumps(result)),
                                     refresh_base_stats=False)


def _priced_input(char, solve_input, reference):
    """solve_input with its spell-modifier pieces priced on reference, a solution of the build, None when none pays."""
    game_version = get_current_game_version()
    if reference is None or not turn_changers(game_version, solve_input.char_class,
                                              solve_input.char_level):
        return None
    from chardata.spells_view import _weapon_castable
    reach, distance = turn_reach(char), turn_distance(char)
    values, overlaps = modifier_values(game_version, solve_input.char_class,
                                       solve_input.char_level, solve_input.objective_values,
                                       dict(reference.get_stats_total()),
                                       temporix=bool(solve_input.options.get('temporix')),
                                       weapon=_weapon_castable(reference, reach, distance),
                                       reach=reach, distance=distance)
    if not values:
        return None
    priced = copy.copy(solve_input)
    priced.modifier_values = values
    priced.modifier_overlaps = overlaps
    return priced


_CRASHED = ('Crashed', None, None)


def _solve_or_crashed(solve, *arguments):
    """What the solve gives, _CRASHED after a crash; for a caller that already holds a set."""
    try:
        return solve(*arguments)
    except lpproblem.pulp.PulpSolverError:
        logger.warning('the solver crashed after a set was found, which is kept', exc_info=True)
        return _CRASHED


def _priced_solve(char, solve_input, unpriced, solve, deadline):
    """unpriced, a solve of solve_input, or the solve with its spell-modifier pieces priced on that set when the build counts them, both are proven and the pieces pay at the true turn."""
    if (not prices_spell_modifiers() or not counts_damage(char) or unpriced[2] is None
            or not getattr(unpriced[2], 'proven', False)):
        return unpriced
    try:
        reference = _solution_of(char, unpriced[2])
        priced_input = _priced_input(char, solve_input, reference)
    except Exception:
        logger.exception('could not price the spell modifiers of char %s', getattr(char, 'id', '?'))
        return unpriced
    if priced_input is None or deadline - time.monotonic() < MIN_SOLVE_SECONDS:
        return unpriced
    priced = _solve_or_crashed(solve, priced_input, deadline)
    if priced[2] is None or not getattr(priced[2], 'proven', False):
        return unpriced
    try:
        pays = pays_at_the_true_turn(char, priced_input, _solution_of(char, priced[2]), reference)
    except Exception:
        logger.exception('could not check the priced set of char %s', getattr(char, 'id', '?'))
        return unpriced
    return priced if pays else unpriced


def _aimed_solve(char, solve_input, solved, solve, deadline, aim):
    """solved, or the set that fights the monster of aim best among it and the solves aimed at that monster, each weighed on the set before it."""
    if aim is None or solved[2] is None:
        return solved
    tried, finished = [solved], False
    while deadline - time.monotonic() >= MIN_SOLVE_SECONDS:
        try:
            aimed = aimed_input(char, solve_input, tried[-1][2], aim)
            if deadline - time.monotonic() < MIN_SOLVE_SECONDS:
                break
            found = solve(aimed, deadline)
        except SearchNeeded:
            raise
        except Exception:
            logger.exception('could not aim the search of char %s', getattr(char, 'id', '?'))
            break
        if found[2] is None:
            break
        seen = any(same_set(found[2], one[2]) for one in tried)
        if not seen:
            tried.append(found)
        if seen or len(tried) > ROUNDS:
            finished = bool(getattr(found[2], 'proven', None))
            break
    try:
        return best_fight(char, solve_input.objective_values, tried, aim, finished)
    except Exception:
        logger.exception('could not compare the aimed sets of char %s', getattr(char, 'id', '?'))
        return solved


def _finished_solve(char, solve_input, unpriced, solve, deadline, aim=None):
    priced = _priced_solve(char, solve_input, unpriced, solve, deadline)
    return _aimed_solve(char, solve_input, priced, solve, deadline, aim)


def fashion(request, char_id, spells=False, seed=None):
    from chardata.long_search_view import search_for
    char = get_char_or_raise(request, char_id)
    return search_for(request, char, spells, seed)


def solve_now(request, char_id, char, spells=False, seed=None, level=None):
    try:
        with solver_turn(request, char):
            return _fashion(request, char_id, char, spells, seed, level=level)
    except SolverRefused as refused:
        return refused_response(request, char, refused.reason)


def _fashion(request, char_id, char, spells, seed, store=None, fresh=None, level=None, worker=None):
    """Solves the build and lands on its set or its failure; fresh collects the results the solver found now."""
    from chardata.closest_set import read_failure
    started = time.monotonic()
    remove_cache_for_char(char_id)

    if char.game_version == 'wakfu':
        from chardata import wakfu_solution_view
        return wakfu_solution_view.solve(request, char, started + _budget_seconds(),
                                         fresh=seed is not None, scale=_SCALE, store=store)

    if char.stats_weight:
        weights = get_stats_weights(char, persist=False)
        load_error = True
        for _, value in weights.items():
            if value != 0:
                load_error = False
                break
    else: 
        load_error = True
    if load_error:
        return error(request,
                     gettext_lazy('Characteristics Weights'),
                     build_section_url(request, char_id, 'weights'),
                     char_id,
                     char)

    model_input = _model_input(request, char, weights)
    asked = model_input.cache_key()
    model_options = model_input.options
    stat_overrides = model_input.stat_overrides
    plan = guard_plan(char)
    solves = solves_per_search(char)
    aim = model_input.aim
    settings = settings_key(char)
    plain_input = model_input
    if aim is not None:
        plain_input = copy.copy(model_input)
        plain_input.aim = None

    starts = []
    deadline = started + _budget_seconds()
    set_in_hand = False
    searched_in_vain = None

    def first_set_moment():
        """When a search without a set leaves the rest to the closest one, None when no closest search would follow."""
        if (_SCALE > 1 or not (_asks_a_minimum(model_input.minimum_stats) or _asks_a_maximum(model_input))
                or _settled(read_failure(request, char, model_input))):
            return None
        return deadline - CLOSEST_RESERVE_SECONDS

    def run(model, model_input, remembered):
        choices = {} if seed is None else {'seed': seed}
        if starts and model_input.minimum_stats != plain_input.minimum_stats:
            choices['warm_start'] = _unpack_start(starts[-1])
        in_hand = set_in_hand or remembered is not None and remembered[2] is not None
        try:
            with lpproblem.first_set_by(None if in_hand else first_set_moment()):
                model.run(2, **choices)
        except lpproblem.pulp.PulpSolverError:
            if remembered is None or remembered[2] is None:
                raise
            logger.warning('the solver crashed for char %s, its remembered set is kept', char_id)

    def solve_once(model_input, deadline=None, longest=None):
        nonlocal set_in_hand, searched_in_vain
        solved_status = None
        stats = None
        result = None

        memoized_result = MEMORY.get(model_input)
        # Only 'Infeasible' is a proof; a stored search that ran out of time is solved again
        scale = getattr(_LOCAL, 'memory_only', False) or _SCALE
        stale = memoized_result is not None and not settles(memoized_result, scale)
        if memoized_result is not None and not stale:
            solved_status, stats, result = memoized_result
        elif (searched_in_vain and not set_in_hand and memoized_result is None
                and first_set_moment() is not None):
            solved_status = searched_in_vain
        else:
            _no_solver_here()
            # Wall clock of the solve alone
            started = time.monotonic()
            # A TemporiX model never comes from or goes back to the shared pool
            is_temporix = bool(model_options.get('temporix'))
            if stat_overrides or is_temporix:
                model = Model(stat_overrides=stat_overrides, temporix=is_temporix)
                model.setup(model_input)
                with _solver_time_limit(deadline, longest) as time_limit:
                    run(model, model_input, memoized_result)
                solved_status = model.get_solved_status()
                proven = model.solution_is_proven()
                pool = model.get_candidate_pool()
                state = _search_state(model)
                if solved_status == 'Optimal':
                    stats = model.get_stats()
                    result = model.get_result_minimal()
            else:
                model = borrow_model()
                model.setup(model_input)
                with _solver_time_limit(deadline, longest) as time_limit:
                    run(model, model_input, memoized_result)
                solved_status = model.get_solved_status()
                # Read before return_model, like solved_status
                proven = model.solution_is_proven()
                pool = model.get_candidate_pool()
                state = _search_state(model)
                if solved_status == 'Optimal':
                    stats = model.get_stats()
                    result = model.get_result_minimal()
                return_model(model)
            # solved_status, not model.get_solved_status(): the model is back in the shared queue
            _warn_if_unproven(char, solved_status, proven)
            if result is not None:
                # Carried on the pickled result, so no migration; older solutions lack them
                result.proven = proven
                result.solve_seconds = time.monotonic() - started
                result.candidate_pool = pool
                result.data_version = current_data_version(char.game_version)
                if fresh is not None:
                    fresh.append(result)
                if time_limit is not None:
                    result.time_limit = time_limit
                elif _SCALE != 1:
                    result.time_limit = lpproblem.SOLVER.timeLimit
                if (state or {}).get('values'):
                    result.start = _pack_start(state['values'])
                search = None if proven else _new_search(
                    state, model_input, time_limit or lpproblem.SOLVER.timeLimit)
                if search is not None:
                    result.search = search
            if (result is None and solved_status != 'Infeasible'
                    and (state or {}).get('likely_tried')):
                searched_in_vain = solved_status
            kept_runeless = (state or {}).get('kept_runeless', False)
            # The memory key has no time limit, so a solve the shortened limit cut is not stored
            if (not kept_runeless
                    and (time_limit is None or proven or solved_status == 'Infeasible')
                    and (result is not None or solved_status == 'Infeasible')):
                if stale and memoized_result[2] is not None:
                    _keep_longer(model_input, memoized_result, (solved_status, stats, result))
                elif stale and result is None:
                    _overwrite_memory(model_input, (solved_status, stats, result))
                elif stale:
                    MEMORY.keep_better(model_input, (solved_status, stats, result), False)
                else:
                    MEMORY.put(model_input, (solved_status, stats, result))
            if (stale and memoized_result[2] is not None and solved_status != 'Infeasible'
                    and not _beats((solved_status, stats, result), memoized_result)):
                solved_status, stats, result = memoized_result
        if result is not None:
            set_in_hand = True
            if getattr(result, 'start', None):
                starts.append(result.start)
        return solved_status, stats, result

    def solve(model_input, deadline=None, longest=None):
        solved = solve_with_weapon_hits(char, solve_once, model_input, deadline, longest)
        if getattr(solved[2], 'start', None):
            starts.append(solved[2].start)
        return solved

    def finish(stats, result):
        if (char.game_version != 'dofus3' or plan is not None
                or aim is not None or not getattr(result, 'item_per_slot', None)
                or not counts_damage(char)):
            return stats, result
        from chardata.last_swaps import STEPS, improve
        steps = STEPS if level == 'max' else 0
        if steps:
            _no_solver_here()
        return improve(char, model_input, stats, result, deadline, worker, settings, steps)

    if plan is None:
        solved = solve(plain_input, deadline if solves > 1 else None)
        solved_status, stats, result = _finished_solve(char, plain_input, solved, solve, deadline, aim)
    else:
        solved_status, stats, result = _guarded_solve(char, plain_input, plan, solve, aim)

    if result is None:
        return _without_a_set(request, char, model_input,
                              'proof' if solved_status == 'Infeasible' else 'time',
                              int(round(time.monotonic() - started)), seed,
                              deadline, spells, store=store, finish=finish)

    stats, result = finish(stats, result)
    vars(result).pop('start', None)
    _bind_search(result, model_input, plan, search_turn(char))
    result.settings_key = settings
    result.rules = SOLVER_RULES_REVISION
    store_weapon_hits(char, result)
    return _land_on(request, char, asked, stats, result, store, spells)


def _land_on(request, char, asked, stats, result, store, spells):
    """Stores the set and goes to it; a solve in the request says so instead when the build changed during it."""
    if store is not None:
        store(char, stats, result)
    elif not _store_unless_changed(request, char, asked, stats, result):
        from chardata.long_search_view import changed_page
        return changed_page(request, char)
    return _to_the_set(request, char, spells)


def _store_unless_changed(request, char, asked, stats, result):
    """Whether the build still asks for the same search, its set then stored."""
    from chardata.closest_set import current_input
    with transaction.atomic():
        current = Char.objects.select_for_update().filter(pk=char.pk).first()
        if current is None or current.deleted:
            raise Http404
        asks_now = current_input(request, current)
        if (asks_now is None or asks_now.cache_key() != asked
                or search_turn(current) != search_turn(char)
                or guard_plan(current) != guard_plan(char)
                or current.weapon_forge != char.weapon_forge):
            return False
        _store_set(current, stats, result)
    return True


def _to_the_set(request, char, spells=False):
    if spells:
        return HttpResponseRedirect(version_reverse(request, 'spells', char.id))

    return HttpResponseRedirect(version_reverse(request, 'solution_2', char.id))


def _store_set(char, stats, result):
    try:
        with transaction.atomic():
            # The set worn now, not the one worn when the search began
            current = (Char.objects.select_for_update().filter(pk=char.pk)
                       .only('minimal_solution', 'allow_points_distribution').first())
            if current is None:
                raise Http404
            char.minimal_solution = current.minimal_solution
            keep_worn_set(char)
            if char.allow_points_distribution and current.allow_points_distribution:
                set_stats(char, stats)
            char.solved_version = (getattr(result, 'data_version', '')
                                   or current_data_version(char.game_version))
            char.solved_time = timezone.now()
            set_minimal_solution(char, result, ('solved_version', 'solved_time'))
            record_solution_generation(char, result)
    except DatabaseError:
        # A MySQL deadlock also ends the caller's transaction, which then answers no query
        if connection.needs_rollback or Char.objects.filter(pk=char.pk).exists():
            raise
        raise Http404


def solves_per_search(char):
    """How many solves one search of the build runs at most: the main one, then the weapon hits and crit prices one where the build adds damage and the version has them."""
    if not counts_damage(char):
        return 1
    version = getattr(char, 'game_version', None)
    second = version in WEAPON_HIT_VERSIONS or (
        version in CRIT_VERSIONS and (char.level or 0) >= CRIT_SCOPE_LEVEL)
    return 2 if second else 1


def solve_budget_seconds(char):
    """The longest a /fashion/ request of the build may take, what the waiting screen counts towards."""
    budget = GUARD_BUDGET_SECONDS
    options = read_char_blob(char.options, {}, 'options', char)
    if get_effective_stat_overrides(char) or temporix.is_on(options, char.game_version):
        budget = max(budget, lpproblem.TIME_LIMIT_SECONDS
                     + _BUILD_SECONDS.get(char.game_version, FIRST_BUILD_SECONDS))
    return int(math.ceil(budget))


def _asks_a_minimum(minimum_stats):
    values = [value for name, value in minimum_stats.items() if name != 'adv_mins']
    values += list((minimum_stats.get('adv_mins') or {}).values())
    return any(isinstance(value, (int, float)) and not isinstance(value, bool)
               for value in values)


def may_look_for_the_closest_set(char):
    """Whether a Dofus search of the build that ends with no set looks for the closest one."""
    return (_asks_a_minimum(get_min_stats_digested(char))
            or any(mode == MAXIMUM_ABSOLUTE for _value, mode in solver_maximums(char).values()))


def _asks_a_maximum(model_input):
    return any(entry[1] == MAXIMUM_ABSOLUTE
               for entry in (getattr(model_input, 'maximum_stats', None) or {}).values())


def _without_a_set(request, char, model_input, cause, seconds, attempt, deadline, spells=False,
                   reuse=True, store=None, finish=None):
    """Looks for the set closest to the minimums, then shows the failure page, or the set when it meets them all."""
    from chardata.closest_set import read_failure, remember_failure
    key = model_input.cache_key()
    known = read_failure(request, char, model_input) if reuse else None
    if _settled(known):
        closest = known
        if known.get('cause') == 'proof':
            cause = 'proof'
    else:
        closest = _closest_solve(char, model_input, cause, _closest_deadline(deadline))
    if closest['state'] == 'locks':
        cause = 'proof'
    elif (closest['state'] == 'found' and cause == 'time' and closest['meets_all']
          and closest.get('tie_break')):
        answer = _answer_of(char, model_input, closest)
        stats = closest['stats']
        if finish is not None:
            stats, answer = finish(stats, answer)
        store_weapon_hits(char, answer)
        return _land_on(request, char, key, stats, answer, store, spells)
    remember_failure(request, char, key, dict(closest, cause=cause, seconds=seconds,
                                              attempt=attempt or 0))
    return HttpResponseRedirect(version_reverse(request, 'infeasible', char.id))


def _closest_deadline(deadline):
    """deadline, or later when a search longer than the usual one leaves the closest set less than its reserve."""
    return deadline if _SCALE <= 1 else max(deadline, deadline_in(CLOSEST_RESERVE_SECONDS))


def _settled(entry):
    """Whether a remembered closest solve already answers the same settings: locks, or a set short of the minimums."""
    if entry is None:
        return False
    return (entry.get('state') == 'locks'
            or (entry.get('state') == 'found' and not entry.get('meets_all')))


def _answer_of(char, model_input, closest):
    """The closest set meeting every minimum after a stop on time, as a solve's result of model_input."""
    tie_break = closest['tie_break']
    result = closest['minimal']
    result.proven = tie_break['proven']
    result.solve_seconds = closest['solve_seconds']
    result.candidate_pool = closest['pool']
    result.data_version = current_data_version(char.game_version)
    result.settings_key = settings_key(char)
    result.rules = SOLVER_RULES_REVISION
    if tie_break['limit'] is not None:
        result.time_limit = tie_break['limit']
    if not tie_break['proven']:
        search = _new_search(tie_break['state'], model_input,
                             tie_break['limit'] or lpproblem.SOLVER.timeLimit)
        if search is not None:
            if dracorune_count(model_input.options):
                search['for_minimums'] = True
            result.search = search
            _bind_search(result, model_input, guard_plan(char), search_turn(char))
    return result


def _solved_from(model, values):
    """Whether a solve started from these values ends on a set, None when the solver crashed."""
    try:
        model.run(2, warm_start=values)
    except lpproblem.pulp.PulpSolverError:
        logger.warning('the solver crashed on a set already found, which is kept')
        return None
    return model.get_solved_status() == 'Optimal'


def _closest_solve(char, model_input, cause, deadline):
    """The set nearest the build's minimums with every other rule kept, on a model of its own, by deadline."""
    if not _asks_a_minimum(model_input.minimum_stats) and not _asks_a_maximum(model_input):
        return {'state': 'locks' if cause == 'proof' else 'skipped'}
    version = get_current_game_version()
    solve_input = copy.copy(model_input)
    solve_input.objective_values = dict(model_input.objective_values)

    def left():
        return deadline - time.monotonic()

    if left() < MIN_SOLVE_SECONDS + _BUILD_SECONDS.get(version, FIRST_BUILD_SECONDS):
        return {'state': 'no_time'}
    _no_solver_here()
    try:
        started = time.monotonic()
        model = Model(stat_overrides=solve_input.stat_overrides,
                      temporix=bool(solve_input.options.get('temporix')))
        model.setup(solve_input)
        shortfalls = model.add_elastic_minimums(solve_input.minimum_stats,
                                                solve_input.char_level)
        excesses = model.add_elastic_maximums() if _asks_a_maximum(solve_input) else []
        shortfalls += excesses
        _BUILD_SECONDS[version] = time.monotonic() - started
        if not shortfalls:
            return {'state': 'locks' if cause == 'proof' else 'skipped'}
        if left() < MIN_SOLVE_SECONDS:
            return {'state': 'no_time'}
        model.minimise_shortfall(shortfalls)
        seconds = min(left() - lpproblem.MIN_RERUN_SECONDS, CLOSEST_SECONDS + MIN_SOLVE_SECONDS)
        end = time.monotonic() + seconds
        with _solver_time_limit(end, max(int(seconds) - MIN_SOLVE_SECONDS, 2 * MIN_SOLVE_SECONDS)) as limit:
            model.run(2)
        status = model.get_solved_status()
        if status == 'Infeasible':
            return {'state': 'locks'}
        if status != 'Optimal':
            return {'state': 'stopped'}
        rounded = model.whole_excesses(excesses) if excesses else False
        closeness = {'closest_proven': model.solution_is_proven() and not rounded,
                     'closest_seconds': limit or lpproblem.SOLVER.timeLimit}
        found = dict(_closest_found(model, shortfalls), **closeness)
        if rounded and left() >= MIN_SOLVE_SECONDS:
            with _solver_time_limit(deadline, CLOSEST_SECONDS):
                solved = _solved_from(model, found['values'])
            if solved:
                closeness['closest_proven'] = model.solution_is_proven()
                found = dict(_closest_found(model, shortfalls), **closeness)
        if found['meets_all'] or left() >= MIN_SOLVE_SECONDS:
            worth = model.hold_shortfall(shortfalls, found['shortfall'])
        if found['meets_all']:
            found = dict(_closest_found(model, shortfalls), **closeness)
        if left() >= MIN_SOLVE_SECONDS:
            with _solver_time_limit(end, CLOSEST_TIE_BREAK_SECONDS) as tie_limit:
                solved = _solved_from(model, found['values'])
            if (solved
                    and not (excesses and model.whole_excesses(excesses))):
                found = dict(_closest_found(model, shortfalls), **closeness)
                found['tie_break'] = {'proven': model.solution_is_proven(), 'limit': tie_limit,
                                      'state': model.get_search_state()}
            elif not solved and found['meets_all']:
                found['tie_break'] = _unbroken_tie(
                    found, model.get_search_state().get('start_objective'), tie_limit)
        elif found['meets_all']:
            found['tie_break'] = _unbroken_tie(found, worth, limit)
        found.pop('values', None)
        found['solve_seconds'] = time.monotonic() - started
        return found
    except Exception:
        logger.exception('could not look for the closest set of char %s', getattr(char, 'id', '?'))
        return {'state': 'error'}


def _unbroken_tie(found, worth, limit):
    """The tie-break of a set meeting every minimum that no solve looked past, for its search to go on from."""
    return {'proven': False, 'limit': limit,
            'state': {'objective': worth, 'bound': None, 'values': found['values']}}


def _placement_rows(placed):
    """[[item id, key, slot]] of a {slot: (item id, key)} placement, as JSON keeps it."""
    if placed is None:
        return None
    return [[item_id, key, slot] for slot, (item_id, key) in sorted(placed.items())]


def _closest_found(model, shortfalls):
    minimal = model.get_result_minimal()
    shortfall = model.get_shortfall(shortfalls)
    return {'state': 'found', 'minimal': minimal,
            'placed_exos': _placement_rows(getattr(minimal, 'placed_exos', None)),
            'dracorunes': _placement_rows(getattr(minimal, 'dracorunes', None)),
            'transcendences': _placement_rows(getattr(minimal, 'transcendences', None)),
            'exo_assumed': getattr(minimal, 'exo_assumed', None),
            'items': [item_id for item_id in minimal.item_per_slot.values()
                      if item_id is not None],
            'stats': dict(model.get_stats()), 'shortfall': shortfall,
            'meets_all': shortfall <= 1e-6, 'pool': model.get_candidate_pool(),
            'values': model.get_search_state()['values']}

def solve_with_weapon_hits(char, solve_once, model_input, deadline=None, longest=None):
    """The first solve, or the second one with the weapons' hits, the crit prices and the range hinges read on the first set when the build adds damage and the version has them, whichever set is worth more on its own readings."""
    solved = solve_once(model_input, deadline, longest)
    if not counts_damage(char) or getattr(model_input, 'aim', None) is not None:
        return solved
    if deadline is not None and deadline - time.monotonic() < MIN_SOLVE_SECONDS:
        return solved
    try:
        reach_hinges = range_hinges(char, solved[2], model_input)
    except Exception:
        logger.exception('could not read the range hinges of char %s', getattr(char, 'id', '?'))
        reach_hinges = ()
    if reach_hinges:
        terms = weapon_hit_terms(char, solved[2], model_input,
                                 range_total=max(total for total, _value in reach_hinges))
    else:
        terms = weapon_hit_terms(char, solved[2], model_input)
    try:
        reading = crit_hinges(char, solved[2], model_input, terms)
    except Exception:
        logger.exception('could not read the crit curve of char %s', getattr(char, 'id', '?'))
        reading = None
    if not terms and reading is None and not reach_hinges:
        return solved
    if deadline is not None and deadline - time.monotonic() < MIN_SOLVE_SECONDS:
        return solved
    weighed = _solve_or_crashed(solve_once, priced_input(model_input, terms, reading, reach_hinges),
                                deadline, longest)
    return _worth_more(char, solved, weighed, model_input) if weighed[2] is not None else solved


def _worth_more(char, solved, weighed, model_input):
    """solved when its set is worth more on its own readings than the set of weighed, else weighed with what it counted beyond the weights."""
    first, second = solved[2], weighed[2]
    try:
        second.beyond_weights = None
        if same_set(first, second):
            return weighed
        one, other = own_values(char, (first, second), model_input)
        if beats(one, other):
            return solved
        second.beyond_weights = counted_beyond_the_weights(other, one)
    except Exception:
        logger.exception('could not value the two sets of char %s', getattr(char, 'id', '?'))
    return weighed


def _beyond_weights_after_search(char, minimal, solve_input, found):
    """What the stored set counted beyond the weights, None once the set a continued search found scores as high on the weights alone."""
    beyond = getattr(minimal, 'beyond_weights', None)
    if not beyond:
        return None
    try:
        weights_input = without_prices(solve_input, get_stats_weights(char, persist=False))
        score = weights_value(char, found, weights_input)
    except Exception:
        logger.exception('could not value the set the search of char %s found', getattr(char, 'id', '?'))
        return None
    return beyond if below(score, beyond['weights']) else None


def _stored_set_stays(char, minimal, solve_input, found):
    """Whether the stored set is worth more than the one its continued search found, each on its own readings: the prices of that search were read on neither."""
    if not any(minimal.search.get(field) for field in ('objective_values', 'item_terms', 'crit_hinges',
                                                       'range_hinges')):
        return False
    try:
        weights = get_stats_weights(char, persist=False)
        if not _counted_damage(minimal.search, char, weights):
            return False
        stored, other = own_values(char, (minimal, found), without_prices(solve_input, weights))
        return beats(stored, other)
    except Exception:
        logger.exception('could not value the two sets of char %s', getattr(char, 'id', '?'))
        return False


def _guard_facts(plan):
    kind, percent = plan
    return {'kind': kind, 'percent': percent, 'balanced': None, 'kept': None,
            'fallback': False, 'no_reference': False, 'balanced_out_of_time': False,
            'guarded_out_of_time': False,
            'no_turn': False, 'out_of_time': False, 'other_seconds': 0.0, 'time_limit': None,
            'floors': {}, 'short': []}


def _guarded_solve(char, model_input, plan, solve, aim=None):
    """The priority solve under floors taken from the balanced solve, then aimed when the build has an aim, all within GUARD_BUDGET_SECONDS."""
    kind, percent = plan
    started = time.monotonic()
    budget_end = started + _budget_seconds()
    balanced_input = copy.copy(model_input)
    balanced_input.objective_values = balanced_weights(char, model_input.objective_values)
    if balanced_input.objective_values == model_input.objective_values:
        solved = solve(model_input, budget_end if solves_per_search(char) > 1 else None)
        return _finished_solve(char, model_input, solved, solve, budget_end, aim)
    facts = _guard_facts(plan)
    calls = []

    def timed_solve(solve_input, deadline, longest=None):
        call_started = time.monotonic()
        try:
            solved = solve(solve_input, deadline, longest)
        except lpproblem.pulp.PulpSolverError:
            calls.append((_CRASHED, time.monotonic() - call_started))
            raise
        calls.append((solved, getattr(solved[2], 'solve_seconds', None)
                      or time.monotonic() - call_started))
        return solved

    def has_time():
        return budget_end - time.monotonic() >= MIN_SOLVE_SECONDS

    balanced = timed_solve(balanced_input, budget_end - MIN_SOLVE_SECONDS,
                           BALANCED_SECONDS * _SCALE)
    reading = None
    solved = None
    if balanced[2] is None:
        facts.update(fallback=True, no_reference=True,
                     balanced_out_of_time=balanced[0] != 'Infeasible')
        solved = _finished_solve(char, model_input, timed_solve(model_input, budget_end),
                                 timed_solve, budget_end, aim)
    else:
        reading = guard_reading(char, balanced[2], kind)
        if reading['value'] and reading['value'] > 0:
            facts['balanced'] = reading['value']
        else:
            facts['no_turn'] = True
        if has_time():
            facts['floors'] = stat_floors(kind, percent, reading['totals'],
                                          guarded_stats(char, balanced_input.objective_values))
            guarded_input = copy.copy(model_input)
            guarded_input.minimum_stats = guard_minimums(model_input.minimum_stats, kind, percent,
                                                         reading, get_char_aspects(char),
                                                         facts['floors'])
            guarded = _solve_or_crashed(timed_solve, guarded_input, budget_end)
            solved = _finished_solve(char, guarded_input, guarded, timed_solve, budget_end, aim)
            if solved[2] is None:
                logger.warning('the %s safeguard left char %s without a set, solving without it',
                               kind, getattr(char, 'id', '?'))
                facts['fallback'] = True
                facts['guarded_out_of_time'] = solved[0] != 'Infeasible'
                solved = (_finished_solve(
                    char, model_input, _solve_or_crashed(timed_solve, model_input, budget_end),
                    timed_solve, budget_end, aim) if has_time() else None)
                if solved is not None and (solved[2] is None or aim is None and _worth_less(
                        char, solved[2], balanced[2], model_input)):
                    solved = None
        else:
            facts['guarded_out_of_time'] = True
        if solved is None:
            facts.update(fallback=True, out_of_time=True)
            solved = balanced
    result = solved[2]
    if result is None:
        return solved
    facts['other_seconds'] = sum(seconds for call, seconds in calls if call is not solved)
    _settle_guard(char, facts, reading, result)
    return solved


def _worth_less(char, result, other, model_input):
    """Whether a search stopped on time ends on a set worth less than other, each on its own readings of model_input."""
    if getattr(result, 'proven', None):
        return False
    try:
        return beats(*own_values(char, (other, result), model_input))
    except Exception:
        logger.exception('could not value the two sets of char %s', getattr(char, 'id', '?'))
        return False


def _settle_guard(char, facts, reading, result):
    """The safeguard facts finished on the set a guarded request ends with, then carried on it."""
    kind = facts['kind']
    facts['time_limit'] = getattr(result, 'time_limit', None)
    if reading is not None and not facts['out_of_time']:
        kept = guard_reading(char, result, kind)
        facts['kept'] = kept['value']
        if not facts['fallback']:
            facts['short'] = short_of_floors(facts['floors'], kept['totals'])
        if facts['kept'] is not None and facts['balanced'] is not None:
            trails = facts['kept'] < facts['balanced']
            # _guard_after_search reads it on the set a continued search finds
            if trails or getattr(result, 'search', None):
                facts['other_balanced'] = cross_reading(char, reading, kind)
            if trails:
                facts['other_kept'] = cross_reading(char, kept, kind)
    result.guard = facts

def set_stats(char, stats):
    for element_name, abr in STATS_NAMES:
        basestats_list = CharBaseStats.objects.filter(char=char, stat=element_name)
        if len(basestats_list) == 0:
            basestats = CharBaseStats()
        else:
            basestats = basestats_list[0]
        basestats.char = char
        basestats.stat = element_name
        basestats.total_value = stats[abr]
        if basestats.scrolled_value:
            basestats.total_value += basestats.scrolled_value
        assert 0 <= basestats.total_value and basestats.total_value <= 3000
        basestats.save()


def _search_state(model):
    reader = getattr(model, 'get_search_state', None)
    return reader() if reader is not None else None


def _pack_start(values):
    return zlib.compress(json.dumps(values, sort_keys=True).encode('ascii'))


def _unpack_start(packed):
    return json.loads(zlib.decompress(packed).decode('ascii'))


def _new_search(state, solve_input, limit):
    """What continuing a solve stopped on time needs, None when the model gave nothing to start from."""
    if not state or state.get('objective') is None:
        return None
    search = {'objective': state['objective'], 'bound': state['bound'],
              'start': _pack_start(state['values']), 'limit': limit,
              'minimum_stats': solve_input.minimum_stats,
              'objective_values': solve_input.objective_values,
              'item_terms': getattr(solve_input, 'item_terms', None) or None,
              'crit_hinges': getattr(solve_input, 'crit_hinges', None) or None}
    range_hinges = getattr(solve_input, 'range_hinges', None)
    if range_hinges:
        search['range_hinges'] = range_hinges
    return search


PLAIN_TURN = (MIXED, MIN_DISTANCE)


def search_turn(char):
    """The build's turn settings outside the linear solve key."""
    turn = turn_reach(char), turn_distance(char)
    if weights_only(char) and plays_an_element(char):
        return turn + (WEIGHTS_ONLY_OPTION,)
    forge = getattr(char, 'weapon_forge', '')
    if forge and char.game_version in WEAPON_HIT_VERSIONS and counts_damage(char):
        return turn + (forge,)
    return turn


def _bind_search(result, model_input, plan, turn=PLAIN_TURN):
    """Ties a stopped solve's search to the build settings and the solver rules it answers, keeping only what differs from the settings."""
    search = getattr(result, 'search', None)
    if not search:
        return
    result.rules = SOLVER_RULES_REVISION
    search = dict(search, key=model_input.cache_key(), plan=plan)
    if tuple(turn) != PLAIN_TURN:
        search['turn'] = tuple(turn)
    for field in ('minimum_stats', 'objective_values', 'item_terms', 'crit_hinges'):
        if search.get(field) == getattr(model_input, field, None):
            search[field] = None
    if (search.get('range_hinges')
            and search['range_hinges'] == getattr(model_input, 'range_hinges', None)):
        del search['range_hinges']
    result.search = search


def search_gap(search):
    """How much more the best set can score than this one, as a fraction; None when unknown."""
    objective, bound = (search or {}).get('objective'), (search or {}).get('bound')
    if objective is None or bound is None or objective <= 0:
        return None
    return max(bound - objective, 0.0) / objective


def settings_changed_since_the_set(request, char, base_rows=None):
    """Whether the build's solver input now differs from the one its stored set was searched with, read only; None without a set or when the set kept no key."""
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    search = getattr(minimal, 'search', None)
    if not isinstance(search, dict) or 'key' not in search:
        return None
    try:
        weights = get_stats_weights(char, persist=False)
        if not any(value != 0 for value in weights.values()):
            return True
        key = _key_as_searched(_model_input(request, char, weights, base_rows), minimal)
        return (key != search['key'] or guard_plan(char) != search.get('plan')
                or tuple(search.get('turn', PLAIN_TURN)) != search_turn(char))
    except Exception:
        logger.exception('could not compare the settings of char %s with its set', char.id)
        return None


def _key_as_searched(model_input, minimal):
    """The key of the input under the rules the set was searched with, without the copies owned of each ring before they counted."""
    rules = rules_of(minimal)
    if rules < 1:
        model_input = copy.copy(model_input)
        model_input.single_copies = ()
    return model_input.cache_key(rules)


def _counted_damage(search, char, weights):
    """Whether the stored search scored its sets on more than the build's weights."""
    if any(search.get(field) for field in ('item_terms', 'crit_hinges', 'range_hinges')):
        return True
    scored = search.get('objective_values')
    return scored is not None and scored != balanced_weights(char, weights)


def continuation_input(request, char, minimal, upgrade=False):
    """The input the stored set was solved on, when its search can go on; None otherwise."""
    search = getattr(minimal, 'search', None)
    if (getattr(minimal, 'proven', None) is not False or not isinstance(search, dict)
            or not search.get('start') or 'key' not in search):
        return None
    if getattr(minimal, 'data_version', None) != current_data_version(char.game_version):
        return None
    weights = get_stats_weights(char, persist=False)
    if not any(value != 0 for value in weights.values()):
        return None
    model_input = _model_input(request, char, weights)
    if (_key_as_searched(model_input, minimal) != search['key']
            or guard_plan(char) != search.get('plan')):
        return None
    if not rules_are_current(minimal) and set_may_be_refused(char, minimal):
        return None
    # Its weights were read on a set the search no longer has
    if model_input.aim is not None:
        return None
    if tuple(search.get('turn', PLAIN_TURN)) != search_turn(char):
        return None
    if not counts_damage(char) and _counted_damage(search, char, model_input.objective_values):
        return None
    if upgrade and not rules_are_current(minimal):
        _bring_to_the_rules(char, minimal, model_input)
    solve_input = copy.copy(model_input)
    for field in ('minimum_stats', 'objective_values', 'item_terms', 'crit_hinges',
                  'range_hinges'):
        if search.get(field) is not None:
            setattr(solve_input, field, search[field])
    return solve_input


def starts_afresh(char, minimal):
    """Whether only new solver rules keep a stopped search from going on: its set may break them, so the build is solved again."""
    search = getattr(minimal, 'search', None)
    return (getattr(minimal, 'proven', None) is False and isinstance(search, dict)
            and bool(search.get('start')) and not rules_are_current(minimal)
            and set_may_be_refused(char, minimal))


def continue_stored_search(request, char, deadline, still_mine=None):
    """True for a stored continuation, False for a dropped write, None if it could not start."""
    blob = char.minimal_solution
    minimal = read_char_blob(blob, None, 'minimal_solution', char)
    solve_input = continuation_input(request, char, minimal, upgrade=True)
    if solve_input is None:
        return None
    saved = _continue_search(request, char, blob, minimal, solve_input, deadline, still_mine)
    if saved:
        remove_cache_for_char(char.id)
    return saved


@require_POST
def continue_search(request, char_id):
    """Searches on from the stored set of a solve stopped on time and keeps the better set."""
    from chardata.long_search import CONTINUE
    from chardata.long_search_view import changed_page, queued_or
    char = get_char_or_raise(request, char_id)
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    if continuation_input(request, char, minimal) is None:
        if starts_afresh(char, minimal):
            return fashion(request, char_id)
        return _to_the_set(request, char)

    def in_request():
        deadline = deadline_in(GUARD_BUDGET_SECONDS)
        try:
            with solver_turn(request, char):
                if not continue_stored_search(request, char, deadline):
                    return changed_page(request, char)
        except SolverRefused as refused:
            return refused_response(request, char, refused.reason)
        return _to_the_set(request, char)

    return queued_or(request, char, CONTINUE, None, in_request)


@require_POST
@locks_the_build
def keep_closest_set(request, char_id):
    """Stores the closest set the failure page shows as the build's set."""
    from chardata.closest_set import closest_minimal, current_input, forget_failure, read_failure
    char = get_char_or_raise(request, char_id)
    model_input = current_input(request, char)
    entry = read_failure(request, char, model_input) if model_input is not None else None
    if entry is None or entry.get('state') != 'found':
        return HttpResponseRedirect(version_reverse(request, 'infeasible', char.id) + '?gone=1')
    closest = closest_minimal(entry, model_input)
    store_weapon_hits(char, closest)
    _store_set(char, entry['stats'], closest)
    forget_failure(request, char)
    remove_cache_for_char(char.id)
    return HttpResponseRedirect(version_reverse(request, 'solution_2', char.id))


@locks_the_build
def _unlock(request, char_id, slot):
    from chardata.closest_set import _locked_item
    char = get_char_or_raise(request, char_id)
    locked = get_inclusions_dict(char).get(slot)
    item = _locked_item(get_structure(), locked, slot) if locked else None
    if item is None or request.POST.get('item_id') != str(item.id):
        return False
    set_item_included(char, locked, slot, False)
    return True


@locks_the_build
def _lower_the_minimums(request, char_id):
    from chardata.closest_set import move_limits_to_the_closest_set
    return move_limits_to_the_closest_set(request, get_char_or_raise(request, char_id))


@require_POST
def search_again(request, char_id):
    """Solves the build again: without the lock of the posted slot, else on another search path, with the limits the closest set breaks moved to what it reaches when asked."""
    from chardata.closest_set import read_failure
    slot = request.POST.get('unlock')
    if slot:
        if not _unlock(request, char_id, slot):
            return HttpResponseRedirect(build_section_url(request, char_id, 'locks'))
        return fashion(request, char_id)
    if request.POST.get('lower_minimums'):
        previous = _lower_the_minimums(request, char_id)
        if previous is None:
            return HttpResponseRedirect(version_reverse(request, 'infeasible', char_id) + '?gone=1')
        return fashion(request, char_id, seed=previous.get('attempt', 0) + 1)
    char = get_char_or_raise(request, char_id)
    previous = read_failure(request, char) or {}
    return fashion(request, char_id, seed=previous.get('attempt', 0) + 1)


def closest_search(request, char, model_input, failure, deadline, store=None):
    """The closest set solve of a failure with no time left for it: its cause, seconds and attempt."""
    remove_cache_for_char(char.id)
    return _without_a_set(request, char, model_input, failure.get('cause', 'time'),
                          failure.get('seconds'), failure.get('attempt', 0), deadline,
                          reuse=False, store=store)


@require_POST
def find_closest_set(request, char_id):
    """Looks for the closest set on a budget of its own, when the failed solve left it no time."""
    from chardata.closest_set import current_input, read_failure
    from chardata.long_search import CLOSEST
    from chardata.long_search_view import queued_or
    char = get_char_or_raise(request, char_id)
    model_input = current_input(request, char)
    previous = read_failure(request, char, model_input) if model_input is not None else None
    if previous is None:
        return fashion(request, char_id)
    failure = {'cause': previous.get('cause', 'time'), 'seconds': previous.get('seconds'),
               'attempt': previous.get('attempt', 0),
               'input': [previous.get('key'), previous.get('data_version'), previous.get('rules')]}

    def in_request():
        deadline = deadline_in(GUARD_BUDGET_SECONDS)
        try:
            with solver_turn(request, char):
                return closest_search(request, char, model_input, failure, deadline)
        except SolverRefused as refused:
            return refused_response(request, char, refused.reason)

    return queued_or(request, char, CLOSEST, failure, in_request)


def _bring_to_the_rules(char, minimal, model_input):
    """Marks a stored search with today's solver rules, without the bound they may beat."""
    search = dict(minimal.search, key=model_input.cache_key())
    if rules_widened(char, rules_of(minimal), search['bound']):
        search['bound'] = None
    minimal.search = search
    if getattr(minimal, 'settings_key', None) is not None:
        minimal.settings_key = settings_key(char)
    minimal.rules = SOLVER_RULES_REVISION


def _continue_search(request, char, blob, minimal, solve_input, deadline, still_mine=None):
    before_search = copy.copy(minimal)
    search = minimal.search
    rounds = search.get('rounds', 0) + 1
    started = time.monotonic()
    is_temporix = bool(solve_input.options.get('temporix'))
    pooled = not (solve_input.stat_overrides or is_temporix)
    if pooled:
        model = borrow_model()
    else:
        model = Model(stat_overrides=solve_input.stat_overrides, temporix=is_temporix)
    model.setup(solve_input)
    if search.get('for_minimums'):
        model._rebuild_rune_terms(dracorune_count(solve_input.options), solve_input,
                                  for_minimums=True)
    with _solver_time_limit(deadline) as time_limit:
        # CBC is deterministic: the same start and seed replay the same search
        model.run(2, warm_start=_unpack_start(search['start']),
                  seed=rounds if rounds > 1 else None)
    proven = model.solution_is_proven()
    state = model.get_search_state()
    found = stats = None
    if model.get_solved_status() == 'Optimal':
        stats = model.get_stats()
        found = model.get_result_minimal()
    if pooled:
        return_model(model)
    if state.get('start_accepted') is False:
        logger.warning('CBC did not take the stored set of char %s as its start', char.id)

    before = state['start_objective']
    if before is None:
        before = search['objective']
    after = state['objective']
    # Scores reach millions while two sets can differ by one point
    tolerance = max(1e-6, 1e-9 * abs(before))
    if after is None or after < before - tolerance:
        logger.warning('the search continued for char %s reached %s under the stored %s; '
                       'the stored set stays', char.id, after, before)
        minimal.search = dict(search, rounds=rounds)
        return _save_search(request, char, blob, minimal, before_search, still_mine=still_mine)
    bounds = [bound for bound in (search.get('bound'), after if proven else state['bound'])
              if bound is not None]
    bound = min(bounds) if bounds else None
    proven = proven or (bound is not None and bound <= after + tolerance)
    seconds = (getattr(minimal, 'solve_seconds', None) or 0) + time.monotonic() - started
    limit = (search.get('limit') or 0) + (time_limit or lpproblem.SOLVER.timeLimit)

    if after <= before + tolerance:
        minimal.proven = proven
        minimal.solve_seconds = seconds
        if proven:
            minimal.search = None
            _keep_in_memory(solve_input, minimal.stats, minimal, True)
        else:
            minimal.search = dict(search, objective=before, bound=bound, limit=limit,
                                  rounds=rounds)
        return _save_search(request, char, blob, minimal, before_search, still_mine=still_mine)

    if _stored_set_stays(char, minimal, solve_input, found):
        minimal.solve_seconds = seconds
        minimal.search = None if proven else dict(search, bound=bound, limit=limit, rounds=rounds)
        return _save_search(request, char, blob, minimal, before_search, still_mine=still_mine)

    found.proven = proven
    found.solve_seconds = seconds
    found.candidate_pool = getattr(minimal, 'candidate_pool', None)
    found.data_version = minimal.data_version
    if getattr(minimal, 'settings_key', None) is not None:
        found.settings_key = minimal.settings_key
    found.rules = minimal.rules
    if getattr(minimal, 'extended', False):
        found.extended = True
    found.beyond_weights = _beyond_weights_after_search(char, minimal, solve_input, found)
    if not proven:
        found.search = dict(search, objective=after, bound=bound, limit=limit, rounds=rounds,
                            start=_pack_start(state['values']))
    if isinstance(getattr(minimal, 'guard', None), dict):
        found.guard = _guard_after_search(char, minimal.guard, found)
    _keep_in_memory(solve_input, stats, found, proven or time_limit is None)
    store_weapon_hits(char, found)
    return _save_search(request, char, blob, found, before_search, stats, still_mine)


def _save_search(request, char, blob, solution, before_search, stats=None, still_mine=None):
    """Stores what a continued search left, as a new set when stats are given, unless the build changed meanwhile or its worker lost the search."""
    with transaction.atomic():
        current = Char.objects.select_for_update().filter(pk=char.pk).first()
        if (current is None or current.deleted or current.owner_id != char.owner_id
                or bytes(current.minimal_solution) != bytes(blob)
                or current.weapon_forge != char.weapon_forge
                or continuation_input(request, current, before_search) is None
                or still_mine is not None and not still_mine()):
            logger.info('the build of char %s changed during its search, which is dropped',
                        char.id)
            return False
        if stats is None:
            current.minimal_solution = pickle.dumps(solution)
            current.save(update_fields=['minimal_solution'])
            return True
        if current.allow_points_distribution:
            set_stats(current, stats)
        current.solved_time = timezone.now()
        set_minimal_solution(current, solution)
        record_solution_generation(current, solution)
        return True


def _guard_after_search(char, facts, result):
    """The safeguard facts read again on the set a continued search found."""
    facts = dict(facts)
    if facts.get('no_reference') or facts.get('out_of_time') or facts.get('kept') is None:
        return facts
    kept = guard_reading(char, result, facts['kind'])
    facts['kept'] = kept['value']
    if not facts.get('fallback') and facts.get('floors'):
        facts['short'] = short_of_floors(facts['floors'], kept['totals'])
    facts.pop('other_kept', None)
    if (facts.get('other_balanced') is not None and facts['kept'] is not None
            and facts.get('balanced') is not None and facts['kept'] < facts['balanced']):
        facts['other_kept'] = cross_reading(char, kept, facts['kind'])
    return facts


def _keep_in_memory(solve_input, stats, result, create):
    """Offers the solution memory a set found for solve_input, without the build's own facts."""
    shared = copy.copy(result)
    shared.__dict__.pop('guard', None)
    shared.__dict__.pop('beyond_weights', None)
    shared.__dict__.pop('weapon_hits', None)
    shared.__dict__.pop('settings_key', None)
    if getattr(shared, 'search', None):
        shared.search = dict(
            {key: value for key, value in shared.search.items() if key not in ('key', 'plan', 'turn')},
            minimum_stats=solve_input.minimum_stats,
            objective_values=solve_input.objective_values)
    MEMORY.keep_better(solve_input, ('Optimal', stats, shared), create)


def _overwrite_memory(model_input, result_tuple):
    """Writes result_tuple over the remembered one; put never overwrites and keep_better keeps a row without a set."""
    if isinstance(MEMORY, DatabaseSolutionMemory):
        SolutionMemory.objects.filter(input_hash=memory_hash(model_input.cache_key())).update(
            stored=pickle.dumps(result_tuple))
    else:
        MEMORY.put(model_input, result_tuple)
