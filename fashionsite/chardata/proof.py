# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Whether a finished search says anything about the score the build shows today."""
import copy
import hashlib
import logging
from datetime import timedelta

from chardata.char_blobs import read_char_blob
from chardata.data_versions import current_data_version
from fashionistapulp.structure import get_structure

logger = logging.getLogger(__name__)

HOLDS = 'holds'
#: Finished among the sets with no % resistance below 0, the only ones its solver allowed
ABOVE_ZERO = 'above_zero'
#: The search counted hits and prices read on a first set, the score reads them on the worn one
FIRST_SET = 'first_set'
SAFEGUARD = 'safeguard'
CHANGED = 'changed'
#: Single items replaced after the search, a set no solver compared with every other
SWAPPED = 'swapped'
#: A set stored before it kept its settings, on a build saved since
UNKNOWN = 'unknown'
STATED = (HOLDS, ABOVE_ZERO)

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
    rows = getattr(char, '_solution_base_stats', None)
    if rows is not None:
        return sorted((row.stat, getattr(row, column)) for row in rows if getattr(row, column))
    return sorted(CharBaseStats.objects.filter(char=char).exclude(**{column: 0})
                  .values_list('stat', column))


def settings_key(char, copies=True):
    """The build's settings a search answers, as one short key; copies off gives the key of a search that ignored how many copies of a ring the player owns."""
    from chardata.inventory_solver import (apply_inventory_restriction, get_effective_stat_overrides,
                                           get_inventory_solver_settings, rings_by_copies)
    from chardata.lock_forbid import get_all_exclusions_ids, get_inclusions_dict
    from chardata.resource_ban import OPTION_KEY, banned_resource_keys, items_the_ban_forbids
    parts = [char.game_version, char.level, char.char_class, char.gender or 0,
             bool(char.allow_points_distribution),
             _own_points(char),
             _ordered(get_effective_stat_overrides(char))]
    blobs = {field: read_char_blob(getattr(char, field), empty, field, char)
             for field, empty in _BLOBS}
    parts += [_ordered(value) for value in blobs.values()]
    mode, folder = get_inventory_solver_settings(char)
    if mode == 'only':
        parts.append(_ordered(set(apply_inventory_restriction(
            char, get_all_exclusions_ids(char), folder))))
        _once, twice = rings_by_copies(char, folder)
        if twice and copies:
            parts.append(['two copies', twice])
    if folder is not None and (blobs['options'] or {}).get(OPTION_KEY) and banned_resource_keys(char):
        forbidden = items_the_ban_forbids(
            char, get_structure(char.game_version), get_inclusions_dict(char).values())
        parts.append(['resource bans with inventory', _ordered(forbidden)])
    if char.char_name:
        required_name = get_structure(char.game_version).name_a_piece_asks_for(char.char_name)
        if required_name:
            parts.append(['required name', required_name])
    return hashlib.sha1(repr(parts).encode('utf-8')).hexdigest()


def _since_the_search(char, minimal, weigh):
    from chardata.solver_rules import (_widened_by_the_first_rules, awaits_the_bound, beaten_on_a_malus,
                                       rules_of, set_may_be_refused)
    rules = rules_of(minimal)
    version = getattr(minimal, 'data_version', None)
    if version is not None and version != current_data_version(char.game_version):
        return CHANGED
    key = getattr(minimal, 'settings_key', None)
    if key is not None:
        if key != settings_key(char, copies=rules >= 1):
            return CHANGED
    elif (version is None or char.solved_time is None or char.modified_time is None
            or char.modified_time > char.solved_time + SAME_SAVE):
        return UNKNOWN
    if ((rules < 1 and _widened_by_the_first_rules(char)) or set_may_be_refused(char, minimal)
            or (beaten_on_a_malus if weigh else awaits_the_bound)(char, minimal)):
        return UNKNOWN
    return None


def counts_more_than_the_weights(char):
    """Whether a search of the build adds to its weights prices read on a first set."""
    from chardata.fashion_action import prices_spell_modifiers, solves_per_search
    from chardata.presets import counts_damage
    return solves_per_search(char) > 1 or (prices_spell_modifiers() and counts_damage(char))


def proof_scope(char, minimal, weigh=True):
    """HOLDS, ABOVE_ZERO, or why the finished search behind a stored set is no proof on the build's score; None for a search that did not finish. weigh=False leaves out the bound of malus_exos, too slow for each card of a list: UNKNOWN where only it could tell."""
    from chardata.solver_rules import _may_go_below_zero_resist, rules_of
    swapped = getattr(minimal, 'swapped', False)
    if getattr(minimal, 'proven', None) is not True and not swapped:
        return None
    try:
        since = _since_the_search(char, minimal, weigh)
        if since is not None:
            return since
        if swapped:
            return SWAPPED
        if counts_more_than_the_weights(char):
            return FIRST_SET
        guard = getattr(minimal, 'guard', None) or {}
        if guard and (guard.get('out_of_time') or not guard.get('fallback')):
            return SAFEGUARD
        if rules_of(minimal) < 2 and _may_go_below_zero_resist(char):
            return ABOVE_ZERO
    except Exception:
        logger.exception('could not weigh the proof of char %s', getattr(char, 'id', '?'))
        return UNKNOWN
    return HOLDS


def scope_if_finished(char, minimal, weigh=True):
    """What proof_scope would say of a search stopped early: how far its bound or its tolerance reaches."""
    finished = copy.copy(minimal)
    finished.proven = True
    return proof_scope(char, finished, weigh)


def stated_proof(char, minimal, reach=None, weigh=True):
    """(proven, tolerance, above_zero) a view may state on the score shown, None for what does not hold on it; above_zero when it leaves out the sets with a % resistance below 0."""
    proven, tolerance = getattr(minimal, 'proven', None), getattr(minimal, 'tolerance', None)
    if proven is not True and not (proven is False and tolerance):
        return proven, None, False
    if reach is None:
        reach = scope_if_finished(char, minimal, weigh)
    if reach not in STATED:
        return None, None, False
    return proven, None if proven else tolerance, reach == ABOVE_ZERO


def shown_proof(char, minimal):
    """The (proven, tolerance) of stated_proof."""
    return stated_proof(char, minimal)[:2]
