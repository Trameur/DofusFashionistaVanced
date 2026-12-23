# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Which casts the best turn of a build counts: ranged ones, melee ones or both."""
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

# Not a stat: the reach every hit landing with its cast is made at
HIT_REACH = 'hit_reach'
DEALT_AT = {MELEE: 'permedam', RANGED: 'perrandam'}

_DAMAGE_FIELDS = ('plain_alternatives', 'crit_alternatives', 'waiting_plain', 'waiting_crit',
                  'delayed_plain', 'delayed_crit')


_offered = {}


def reach_offered(game_version=None):
    """Whether the version's game data gives weapon ranges: without them every weapon would count in every mode."""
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
    """The short name of a mode other than Mixed, '' for Mixed."""
    return '' if reach not in (RANGED, MELEE) else str(dict(LABELS)[reach])


def _offered_options(char):
    """The build's options blob, {} when the version does not offer the choice."""
    blob = getattr(char, 'options', None)
    if not blob or not reach_offered(getattr(char, 'game_version', None)):
        return {}
    options = read_char_blob(blob, {}, 'options', char)
    return options if isinstance(options, dict) else {}


def turn_reach(char):
    """The build's choice, Mixed for a build that never made one or whose version does not offer it."""
    return read_reach(_offered_options(char).get(OPTION))


_longest = {}


def longest_distance(game_version=None):
    """The longest spell range of the version's data, the farthest a Ranged turn can ask."""
    game_version = game_version or get_current_game_version()
    if game_version not in _longest:
        _longest[game_version] = max(
            [span[1] for entries in get_spell_reference(game_version).values()
             for entry in entries or () for span in entry.get('range') or ()
             if span and isinstance(span[1], int)] + [MIN_DISTANCE])
    return _longest[game_version]


def read_distance(value, game_version=None):
    """A whole number of cells within the game's bounds, None otherwise."""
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
    """Whether the version reads a minimum cast distance: only where the search can seek the range it asks."""
    from chardata.weapon_terms import VERSIONS
    game_version = game_version or get_current_game_version()
    return game_version in VERSIONS and reach_offered(game_version)


def turn_distance(char):
    """How far from the target every cast of a Ranged turn is made, MIN_DISTANCE in the other modes and versions."""
    options = _offered_options(char)
    if (read_reach(options.get(OPTION)) != RANGED
            or not distance_offered(getattr(char, 'game_version', None))):
        return MIN_DISTANCE
    return (read_distance(options.get(DISTANCE_OPTION), getattr(char, 'game_version', None))
            or MIN_DISTANCE)


def at_reach(stats, reach, game_version):
    """The stats, marked with the reach of the turn so its hits count % Melee or % Ranged; unmarked when Mixed or when the version's record does not count them."""
    rules = load_rules(game_version)
    if reach not in DEALT_AT or rules is None or rules.melee_ranged_received() is None:
        return stats
    return dict(stats, **{HIT_REACH: reach})


def without_reach(stats):
    """The stats a hit landing after its cast reads: the distance is no longer known."""
    if HIT_REACH not in stats:
        return stats
    return {key: value for key, value in stats.items() if key != HIT_REACH}


def dealt_at_reach(stats):
    """The % the caster's hits gain at the reach the stats are marked with, 0 when unmarked."""
    return stats.get(DEALT_AT.get(stats.get(HIT_REACH)), 0) or 0


def received_at_reach(stats, target):
    """The % a build target resists at the reach the stats are marked with, 0 when unmarked."""
    reach = stats.get(HIT_REACH)
    if reach is None or not target.received:
        return 0
    return target.received[0 if reach == MELEE else 1]


def weapon_resisted(target):
    """The % a build target resists on a weapon hit, 0 when its version does not count it."""
    if not target.received or load_rules(target.version).weapon_received() is None:
        return 0
    return target.received[2]


def range_of(stats):
    """The range stat of a set of stats, 0 when it has none."""
    getter = getattr(stats, 'get', None)
    return (getter('range', 0) or 0) if getter is not None else 0


def cast_reach(castable, range_total=0):
    """The farthest cell the cast reaches: its longest range, lengthened by the range stat when the game allows it."""
    reach = getattr(castable, 'reach', None)
    if reach is None or not getattr(castable, 'modifiable_range', False):
        return reach
    return max(getattr(castable, 'min_reach', 0) or 0, reach + range_total)


def is_melee(castable):
    """None when the data gives no range; a cast on the caster lands around it, so it is melee."""
    reach = getattr(castable, 'reach', None)
    return None if reach is None else reach <= MELEE_REACH


def deals_damage(castable):
    if not getattr(castable, 'is_spell', True):
        return True
    return bool(any(rows for name in _DAMAGE_FIELDS for rows in getattr(castable, name, None) or ())
                or getattr(castable, 'taken', None) or getattr(castable, 'push_cells', 0)
                or getattr(castable, 'push_cells_with', 0) or getattr(castable, 'removes', None))


def buffs_only(castable):
    """The cast with its damage on the target taken off: what casting it for its buffs gives."""
    kept = copy.copy(castable)
    # The AP told by the gauge goes with it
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
    """Whether the cast counts for its damage: Ranged asks it to be made from distance cells or more."""
    if reach == MELEE:
        return is_melee(castable) is not False
    if reach != RANGED:
        return True
    far = cast_reach(castable, range_total)
    return far is None or far >= distance


def _within_the_beasts_range(castable, distance):
    """The cast, no longer made once its caster's form holds its range under this distance."""
    value, longest = getattr(castable, 'gauge_range', None) or (None, distance)
    if longest >= distance or value in castable.gauge_bars:
        return castable
    kept = copy.copy(castable)
    kept.gauge_bars = list(castable.gauge_bars) + [value]
    return kept


def within_reach(castables, reach, distance=MIN_DISTANCE, range_total=0):
    """The castables the turn counts in this mode, on a set of range_total range; a cast out of reach keeps only its buffs."""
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
