# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Whether a finished search says anything about the score the build shows today."""
import copy
import hashlib
import logging
from datetime import timedelta

from chardata.char_blobs import read_char_blob
from chardata.data_versions import current_data_version

logger = logging.getLogger(__name__)

HOLDS = 'holds'
#: The search counted hits and prices read on a first set, the score reads them on the worn one
FIRST_SET = 'first_set'
SAFEGUARD = 'safeguard'
CHANGED = 'changed'
#: A set stored before it kept its settings, on a build saved since
UNKNOWN = 'unknown'

#: A set stored before it kept its settings was changed when its build was saved later than this
SAME_SAVE = timedelta(seconds=5)

_BLOBS = (('stats_weight', {}), ('minimum_stats', {}), ('minimum_crits', {}), ('options', {}),
          ('inclusions', {}), ('exclusions', []), ('empty_slots', []))


def _ordered(value):
    if isinstance(value, dict):
        return sorted(((repr(key), _ordered(one)) for key, one in value.items()))
    if isinstance(value, (set, frozenset)):
        return sorted(repr(one) for one in value)
    if isinstance(value, (list, tuple)):
        return [_ordered(one) for one in value]
    return repr(value)


def _own_points(char):
    """The characteristics the player set: the scrolls alone when the solver spends the points."""
    from chardata.models import CharBaseStats
    column = 'scrolled_value' if char.allow_points_distribution else 'total_value'
    return sorted(CharBaseStats.objects.filter(char=char).exclude(**{column: 0})
                  .values_list('stat', column))


def settings_key(char, copies=True):
    """The build's settings a search answers, as one short key; copies off gives the key of a search that ignored how many copies of a ring the player owns."""
    from chardata.inventory_solver import (apply_inventory_restriction, get_effective_stat_overrides,
                                           get_inventory_solver_settings, rings_by_copies)
    from chardata.lock_forbid import get_all_exclusions_ids
    parts = [char.game_version, char.level, char.char_class, char.gender or 0,
             bool(char.allow_points_distribution),
             _own_points(char),
             _ordered(get_effective_stat_overrides(char))]
    parts += [_ordered(read_char_blob(getattr(char, field), empty, field, char))
              for field, empty in _BLOBS]
    mode, folder = get_inventory_solver_settings(char)
    if mode == 'only':
        parts.append(_ordered(set(apply_inventory_restriction(
            char, get_all_exclusions_ids(char), folder))))
        _once, twice = rings_by_copies(char, folder)
        if twice and copies:
            parts.append(['two copies', twice])
    return hashlib.sha1(repr(parts).encode('utf-8')).hexdigest()


def _since_the_search(char, minimal):
    from chardata.solver_rules import rules_are_current, rules_widened, set_may_be_refused
    current = rules_are_current(minimal)
    version = getattr(minimal, 'data_version', None)
    if version is not None and version != current_data_version(char.game_version):
        return CHANGED
    key = getattr(minimal, 'settings_key', None)
    if key is not None:
        if key != settings_key(char, copies=current):
            return CHANGED
    elif (version is None or char.solved_time is None or char.modified_time is None
            or char.modified_time > char.solved_time + SAME_SAVE):
        return UNKNOWN
    if not current and (rules_widened(char) or set_may_be_refused(char, minimal)):
        return UNKNOWN
    return None


def proof_scope(char, minimal):
    """HOLDS, or why the finished search behind a stored set is no proof on the build's score; None for a search that did not finish."""
    from chardata.fashion_action import prices_spell_modifiers, solves_per_search
    from chardata.presets import counts_damage
    if getattr(minimal, 'proven', None) is not True:
        return None
    try:
        since = _since_the_search(char, minimal)
        if since is not None:
            return since
        if solves_per_search(char) > 1 or (prices_spell_modifiers() and counts_damage(char)):
            return FIRST_SET
        guard = getattr(minimal, 'guard', None) or {}
        if guard and (guard.get('out_of_time') or not guard.get('fallback')):
            return SAFEGUARD
    except Exception:
        logger.exception('could not weigh the proof of char %s', getattr(char, 'id', '?'))
        return UNKNOWN
    return HOLDS


def gap_holds(char, minimal):
    """Whether the bound of a search stopped early, or its tolerance, also bounds the score shown."""
    finished = copy.copy(minimal)
    finished.proven = True
    return proof_scope(char, finished) == HOLDS


def shown_proof(char, minimal):
    """(proven, tolerance) a view may state on the score shown, None for what does not hold on it."""
    proven, tolerance = getattr(minimal, 'proven', None), getattr(minimal, 'tolerance', None)
    if proven is True:
        return (True, None) if proof_scope(char, minimal) == HOLDS else (None, None)
    if proven is False and tolerance:
        return (False, tolerance) if gap_holds(char, minimal) else (None, None)
    return proven, None
