# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import hashlib
import logging
import math
import pickle
import threading
from collections import namedtuple

from django.core.cache import caches
from django.db import connection

from chardata.char_blobs import read_char_blob
from chardata.data_versions import current_data_version
from chardata.own_value import objective_of, weights_input
from chardata.presets import counts_damage
from chardata.turn_reach import turn_distance, turn_reach
from chardata.weapon_terms import VERSIONS as WEAPON_HIT_VERSIONS, worn_weapon_hits
from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS
from fashionistapulp.structure import (get_current_game_version, get_structure,
                                       set_current_game_version)

logger = logging.getLogger(__name__)

WEAPON_HITS_REVISION = 1
WEAPON_HITS_CACHE_SECONDS = 6 * 60 * 60

#: total counts weapon_hits, None when they are not known
BuildScore = namedtuple('BuildScore', 'total weapon_hits')

_background_reading = threading.Lock()

# Build-agnostic score for public/shared build cards, on the same scale as the
# item stat weights.
GENERIC_BUILD_WEIGHTS = {
    'ap': 120,
    'mp': 90,
    'range': 55,
    'summon': 30,
    'vit': 0.25,
    'hp': 0.25,
    'wis': 1,
    'str': 1,
    'int': 1,
    'cha': 1,
    'agi': 1,
    'pow': 1,
    'ch': 12,
    'init': 0.02,
    'pp': 0.35,
    'pod': 0.005,
    'lock': 1,
    'dodge': 1,
    'apred': 2,
    'mpred': 2,
    'apres': 2,
    'mpres': 2,
    'dam': 10,
    'neutdam': 9,
    'earthdam': 9,
    'firedam': 9,
    'waterdam': 9,
    'airdam': 9,
    'cridam': 7,
    'pshdam': 7,
    'heals': 8,
    'trapdam': 7,
    'trapdamper': 25,
    'ref': 4,
    'neutres': 2,
    'earthres': 2,
    'fireres': 2,
    'waterres': 2,
    'airres': 2,
    'neutresper': 35,
    'earthresper': 35,
    'fireresper': 35,
    'waterresper': 35,
    'airresper': 35,
    'respermee': 35,
    'resperran': 35,
    'resperwea': 35,
    'pshres': 2,
    'crires': 2,
    'permedam': 35,
    'perrandam': 35,
    'perweadam': 35,
    'perspedam': 35,
    'pvpneutres': 2,
    'pvpearthres': 2,
    'pvpfireres': 2,
    'pvpwaterres': 2,
    'pvpairres': 2,
    'pvpneutresper': 35,
    'pvpearthresper': 35,
    'pvpfireresper': 35,
    'pvpwaterresper': 35,
    'pvpairresper': 35,
}


def calculate_score_from_stats(stats, weights, game_version=None):
    valid_stat_keys = set(
        stat.key for stat in get_structure(game_version).get_stats_list())
    score = 0.0
    has_weight = False
    for stat_key, raw_weight in weights.items():
        if stat_key == 'meleeness' or stat_key not in valid_stat_keys:
            continue
        try:
            weight = float(raw_weight)
        except (TypeError, ValueError):
            continue
        if weight == 0:
            continue
        stat_value = stats.get(stat_key, 0)
        if not isinstance(stat_value, (int, float)):
            continue
        score += stat_value * weight
        has_weight = True

    if not has_weight or not math.isfinite(score):
        return None
    return int(round(score))


def _get_stats_gear_for_version(solution, game_version=None):
    if game_version is None:
        return solution.get_stats_gear()
    previous_game_version = get_current_game_version()
    set_current_game_version(game_version)
    try:
        return solution.get_stats_gear()
    finally:
        set_current_game_version(previous_game_version)


def _weapon_hits_key(char, solution, weights, game_version):
    worn = sorted((piece.slot, piece.id) for piece in solution.item_list if piece.item_added)
    options = (getattr(solution, 'input', None) or {}).get('options') or {}
    parts = (WEAPON_HITS_REVISION, game_version,
             char.char_class, char.level, turn_reach(char), turn_distance(char),
             getattr(char, 'weapon_forge', '') or '', bool(options.get('temporix')),
             sorted(weights.items()), worn, sorted(solution.get_stats_total().items()))
    return 'weapon_hits:' + hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()


def _weapon_hits(char, solution, weights, game_version, cached_only=False, stored_only=False):
    """What the hits of the worn weapon add to the score, in whole points: 0 when the build does not count damage, None when they cannot be read or, with cached_only, were not read yet; stored_only takes the ones the search kept with the set, on any data version, or None."""
    if game_version not in WEAPON_HIT_VERSIONS:
        return 0
    previous_game_version = get_current_game_version()
    set_current_game_version(game_version)
    try:
        if not counts_damage(char):
            return 0
        key = _weapon_hits_key(char, solution, weights, game_version)
        data_version = current_data_version(game_version)
        stored_key, stored_version, stored_hits = getattr(solution, 'weapon_hits', None) or (None,) * 3
        if stored_key == key and (stored_only or stored_version == data_version):
            return stored_hits
        if stored_only:
            return None
        key = '%s:%s' % (key, data_version)
        hits = caches['best_turn'].get(key)
        if hits is None and not cached_only:
            hits = int(round(worn_weapon_hits(char, solution, weights)))
            caches['best_turn'].set(key, hits, WEAPON_HITS_CACHE_SECONDS)
        return hits
    except Exception:
        logger.exception('could not read the weapon hits of char %s', getattr(char, 'id', '?'))
        return None
    finally:
        set_current_game_version(previous_game_version)


def store_weapon_hits(char, minimal):
    """Keeps on the set a search found what its weapon hits add to the score, for the views that never read them."""
    from chardata.solution import get_solution_from_minimal
    game_version = char.game_version
    if game_version not in WEAPON_HIT_VERSIONS:
        return
    try:
        weights = read_char_blob(char.stats_weight, None, 'stats_weight', char)
        if not isinstance(weights, dict) or not counts_damage(char):
            return
        solution = get_solution_from_minimal(char, pickle.loads(pickle.dumps(minimal)),
                                             refresh_base_stats=False)
        hits = _weapon_hits(char, solution, weights, game_version)
        if hits is not None:
            # A plain tuple: the stored set must load in a release that lacks this module's names
            minimal.weapon_hits = (_weapon_hits_key(char, solution, weights, game_version),
                                   current_data_version(game_version), hits)
    except Exception:
        logger.exception('could not keep the weapon hits of char %s', getattr(char, 'id', '?'))


def _weights_objective(char, solution, game_version):
    """What the solver's objective gives the set for the build's weights, in whole points, None when they are all zero."""
    previous_game_version = get_current_game_version()
    set_current_game_version(game_version)
    try:
        model_input = weights_input(char, solution)
        if not any(weight for key, weight in model_input.objective_values.items()
                   if key not in NON_STAT_WEIGHT_KEYS):
            return None
        objective = objective_of(solution, model_input)
        return int(round(objective)) if math.isfinite(objective) else None
    finally:
        set_current_game_version(previous_game_version)


def project_build_score(char, solution, cached_only=False, stored_only=False):
    """The BuildScore of a set: the solver's weights objective plus the weapon hits, None without one; cached_only and stored_only never read the weapon hits, up to seconds a set."""
    if solution is None or not char.stats_weight:
        return None
    try:
        weights = pickle.loads(char.stats_weight)
    except Exception:
        return None
    if not isinstance(weights, dict):
        return None
    try:
        game_version = getattr(char, 'game_version', None) or 'dofus3'
        score = _weights_objective(char, solution, game_version)
    except Exception:
        logger.exception('could not score a set of char %s', getattr(char, 'id', '?'))
        return None
    if score is None:
        return None
    hits = _weapon_hits(char, solution, weights, game_version, cached_only, stored_only)
    return BuildScore(score + (hits or 0), hits)


def calculate_project_build_score(char, solution):
    score = project_build_score(char, solution)
    return None if score is None else score.total


def score_difference(score, other):
    """How much the BuildScore score is above other; None when either lacks its weapon hits."""
    if score is None or other is None or None in (score.weapon_hits, other.weapon_hits):
        return None
    return score.total - other.total


def _read_weapon_hits(char, solutions):
    try:
        for solution in solutions:
            project_build_score(char, solution)
    finally:
        _background_reading.release()
        connection.close()


def read_weapon_hits_in_background(char, solutions):
    """Caches the weapon hits of the sets for the next view, one build at a time per process."""
    if not solutions or not _background_reading.acquire(blocking=False):
        return
    try:
        threading.Thread(target=_read_weapon_hits, args=(char, solutions), daemon=True).start()
    except RuntimeError:
        _background_reading.release()
        logger.warning('could not start reading the weapon hits of char %s', char.id, exc_info=True)


def calculate_public_build_score(solution, game_version=None):
    if solution is None:
        return None
    try:
        return calculate_score_from_stats(
            _get_stats_gear_for_version(solution, game_version),
            GENERIC_BUILD_WEIGHTS,
            game_version)
    except Exception:
        return None
