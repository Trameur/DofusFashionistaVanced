# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Melee and ranged cast rules for a build's best turn."""
import copy

from django.utils.translation import gettext_lazy as _

from chardata.char_blobs import read_char_blob
from chardata.spell_reference import get_spell_reference
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.structure import get_current_game_version, get_structure

MELEE_REACH = 1
MIN_DISTANCE = MELEE_REACH + 1

RANGED = 'ranged'
MIXED = 'mixed'
MELEE = 'melee'
REACHES = (RANGED, MIXED, MELEE)
OPTION = 'turn_reach'
DISTANCE_OPTION = 'turn_distance'
LABELS = ((RANGED, _('Ranged')), (MIXED, _('Mixed')), (MELEE, _('Melee')))

# Reach marker for hits that land with their cast.
HIT_REACH = 'hit_reach'
DEALT_AT = {MELEE: 'permedam', RANGED: 'perrandam'}

_DAMAGE_FIELDS = ('plain_alternatives', 'crit_alternatives', 'waiting_plain', 'waiting_crit',
                  'delayed_plain', 'delayed_crit')


_offered = {}


def reach_offered(game_version=None):
    """Turn reach requires weapon ranges in the version's data."""
    game_version = game_version or get_current_game_version()
    try:
        if not get_game_version(game_version).dofus:
            return False
    except KeyError:
        return False
    structure = get_structure(game_version)
    cached = _offered.get(game_version)
    if cached is None or cached[0] is not structure:
        cached = (structure, any(getattr(weapon, 'range', None)
                                 for weapon in structure.weapons_by_key.values()))
        _offered[game_version] = cached
    return cached[1]


def read_reach(value):
    return value if value in REACHES else MIXED


def reach_label(reach):
    """Return the short label, or an empty string for Mixed."""
    return '' if reach not in (RANGED, MELEE) else str(dict(LABELS)[reach])


def _offered_options(char):
    """Return the options dict, or an empty dict if the version lacks reach modes."""
    blob = getattr(char, 'options', None)
    if not blob or not reach_offered(getattr(char, 'game_version', None)):
        return {}
    options = read_char_blob(blob, {}, 'options', char)
    return options if isinstance(options, dict) else {}


def turn_reach(char):
    """Use Mixed if the build has no supported reach choice."""
    return read_reach(_offered_options(char).get(OPTION))


_longest = {}


def longest_distance(game_version=None):
    """Return the largest allowed Ranged distance in cells."""
    game_version = game_version or get_current_game_version()
    if game_version not in _longest:
        _longest[game_version] = max(
            [span[1] for entries in get_spell_reference(game_version).values()
             for entry in entries or () for span in entry.get('range') or ()
             if span and isinstance(span[1], int)] + [MIN_DISTANCE])
    return _longest[game_version]


def read_distance(value, game_version=None):
    """Return a whole distance in cells within bounds, or None."""
    if isinstance(value, bool):
        return None
    try:
        distance = int(value)
    except (TypeError, ValueError):
        return None
    if str(distance) != str(value).strip():
        return None
    return distance if MIN_DISTANCE <= distance <= longest_distance(game_version) else None


def distance_offered(game_version=None):
    from chardata.weapon_terms import VERSIONS
    game_version = game_version or get_current_game_version()
    return game_version in VERSIONS and reach_offered(game_version)


def turn_distance(char):
    """Return the chosen Ranged distance in cells, or MIN_DISTANCE."""
    options = _offered_options(char)
    if (read_reach(options.get(OPTION)) != RANGED
            or not distance_offered(getattr(char, 'game_version', None))):
        return MIN_DISTANCE
    return (read_distance(options.get(DISTANCE_OPTION), getattr(char, 'game_version', None))
            or MIN_DISTANCE)


def at_reach(stats, reach, game_version):
    """Mark the stats for melee or ranged damage when the version supports it."""
    rules = load_rules(game_version)
    if reach not in DEALT_AT or rules is None or rules.melee_ranged_received() is None:
        return stats
    return dict(stats, **{HIT_REACH: reach})


def without_reach(stats):
    """Delayed hits do not have a known cast distance."""
    if HIT_REACH not in stats:
        return stats
    return {key: value for key, value in stats.items() if key != HIT_REACH}


def dealt_at_reach(stats):
    """Return the percentage damage bonus for the marked reach."""
    return stats.get(DEALT_AT.get(stats.get(HIT_REACH)), 0) or 0


def received_at_reach(stats, target):
    """Return the target's resistance percentage at the marked reach."""
    reach = stats.get(HIT_REACH)
    if reach is None or not target.received:
        return 0
    return target.received[0 if reach == MELEE else 1]


def weapon_resisted(target):
    """Return the target's weapon resistance percentage, or 0 if unsupported."""
    if not target.received or load_rules(target.version).weapon_received() is None:
        return 0
    return target.received[2]


def range_of(stats):
    getter = getattr(stats, 'get', None)
    return (getter('range', 0) or 0) if getter is not None else 0


def cast_reach(castable, range_total=0):
    """Return the maximum cast distance in cells, adjusted when range is modifiable."""
    reach = getattr(castable, 'reach', None)
    if reach is None or not getattr(castable, 'modifiable_range', False):
        return reach
    return max(getattr(castable, 'min_reach', 0) or 0, reach + range_total)


def is_melee(castable):
    """Self-casts count as melee. Return None if spell range is missing."""
    reach = getattr(castable, 'reach', None)
    return None if reach is None else reach <= MELEE_REACH


def deals_damage(castable):
    if not getattr(castable, 'is_spell', True):
        return True
    return bool(any(rows for name in _DAMAGE_FIELDS for rows in getattr(castable, name, None) or ())
                or getattr(castable, 'taken', None) or getattr(castable, 'push_cells', 0)
                or getattr(castable, 'push_cells_with', 0) or getattr(castable, 'removes', None))


def buffs_only(castable):
    kept = copy.copy(castable)
    # AP steps tied to the gauge are part of the damage cast.
    if vars(kept).get('gauge_steps') is not None:
        vars(kept).pop('ap_steps', None)
    for name in _DAMAGE_FIELDS + ('alternatives', 'hits'):
        setattr(kept, name, [])
    for name in ('recasts', 'stack_labels', 'hp_share', 'hp_share_level', 'state_view',
                 'face_target_state', 'held_views', 'gauge_views', 'gauge_steps', 'mark', 'mark_hit', 'removes'):
        vars(kept).pop(name, None)
    kept.late_by_effect = {}
    kept.taken = None
    kept.pushes = False
    kept.push_cells = kept.push_cells_with = kept.push_cells_without = 0
    kept.push_needs_state = kept.push_target_state = None
    kept.strips_pushback_resist = 0
    kept.gives_target_states = kept.takes_target_states = frozenset()
    kept.stacked = kept.counts_both_runs = False
    kept.worst_faces = 1
    if getattr(castable, 'counter_views', None):
        kept.counter_views = {face: buffs_only(view) for face, view in castable.counter_views.items()}
    return kept


def in_reach(castable, reach, distance=MIN_DISTANCE, range_total=0):
    """Ranged casts need the requested distance or more if their range is known."""
    if reach == MELEE:
        return is_melee(castable) is not False
    if reach != RANGED:
        return True
    far = cast_reach(castable, range_total)
    return far is None or far >= distance


def _within_the_beasts_range(castable, distance):
    """Block the cast in forms whose range is shorter than the requested distance."""
    value, longest = getattr(castable, 'gauge_range', None) or (None, distance)
    if longest >= distance or value in castable.gauge_bars:
        return castable
    kept = copy.copy(castable)
    kept.gauge_bars = list(castable.gauge_bars) + [value]
    return kept


def within_reach(castables, reach, distance=MIN_DISTANCE, range_total=0):
    """Filter casts by reach, keeping buffs from casts that cannot deal damage at that distance."""
    if reach not in (RANGED, MELEE):
        return castables
    kept = []
    for castable in castables:
        near = in_reach(castable, reach, distance, range_total)
        if near or not deals_damage(castable) and not (
                getattr(castable, 'gauge_steps', None) and castable.reach and not castable.buffs):
            kept.append(_within_the_beasts_range(castable, distance) if reach == RANGED else castable)
        elif getattr(castable, 'buffs', None):
            kept.append(buffs_only(castable))
    return kept
