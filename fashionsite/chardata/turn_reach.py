# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Which casts the best turn of a build counts: ranged ones, melee ones or both."""
import copy

from django.utils.translation import gettext_lazy as _

from chardata.char_blobs import read_char_blob
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.structure import get_current_game_version, get_structure

MELEE_REACH = 1

RANGED = 'ranged'
MIXED = 'mixed'
MELEE = 'melee'
REACHES = (RANGED, MIXED, MELEE)
OPTION = 'turn_reach'
LABELS = ((RANGED, _('Ranged')), (MIXED, _('Mixed')), (MELEE, _('Melee')))

_DAMAGE_FIELDS = ('plain_alternatives', 'crit_alternatives', 'waiting_plain', 'waiting_crit',
                  'delayed_plain', 'delayed_crit')


_offered = {}


def reach_offered(game_version=None):
    """Whether the version's game data gives weapon ranges: without them every weapon would count in every mode."""
    game_version = game_version or get_current_game_version()
    if not get_game_version(game_version).dofus:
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


def turn_reach(char):
    """The build's choice, Mixed for a build that never made one or whose version does not offer it."""
    blob = getattr(char, 'options', None)
    if not blob or not reach_offered(getattr(char, 'game_version', None)):
        return MIXED
    options = read_char_blob(blob, {}, 'options', char)
    return read_reach(options.get(OPTION) if isinstance(options, dict) else None)


def is_melee(castable):
    """None when the data gives no range; a cast on the caster lands around it, so it is melee."""
    reach = getattr(castable, 'reach', None)
    return None if reach is None else reach <= MELEE_REACH


def deals_damage(castable):
    if not getattr(castable, 'is_spell', True):
        return True
    return bool(any(rows for name in _DAMAGE_FIELDS for rows in getattr(castable, name, None) or ())
                or getattr(castable, 'taken', None) or getattr(castable, 'push_cells', 0)
                or getattr(castable, 'push_cells_with', 0))


def buffs_only(castable):
    """The cast with its damage on the target taken off: what casting it for its buffs gives."""
    kept = copy.copy(castable)
    for name in _DAMAGE_FIELDS + ('alternatives', 'hits'):
        setattr(kept, name, [])
    for name in ('recasts', 'stack_labels', 'hp_share', 'hp_share_level'):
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
    return kept


def within_reach(castables, reach):
    """The castables the turn counts in this mode; a cast out of reach keeps only its buffs."""
    if reach not in (RANGED, MELEE):
        return castables
    kept = []
    for castable in castables:
        melee = is_melee(castable)
        if melee is None or melee == (reach == MELEE) or not deals_damage(castable):
            kept.append(castable)
        elif getattr(castable, 'buffs', None):
            kept.append(buffs_only(castable))
    return kept
