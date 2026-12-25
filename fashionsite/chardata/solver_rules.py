# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a set searched before the solver's rules last changed is still worth under them."""
from chardata.char_blobs import read_char_blob
from fashionistapulp.exo_options import EXO_OPTIONS, exo_per_item, exos_global
from fashionistapulp.model import (MAXIMUM_ABSOLUTE, SOLVER_RULES_REVISION, TRANSCENDENCE_VERSIONS,
                                   _minimum_dependencies, transcendence_count)
from fashionistapulp.structure import get_structure


def rules_are_current(minimal):
    return getattr(minimal, 'rules', None) == SOLVER_RULES_REVISION


def set_may_be_refused(char, minimal):
    """Whether the set may break a rule its search did not have: a ring worn more than it is owned, a piece refused above some AP, MP or range beside an exo point the search could leave out."""
    from chardata.inventory_solver import get_inventory_solver_settings, rings_by_copies
    worn = [item_id for item_id in minimal.item_per_slot.values() if item_id is not None]
    mode, folder = get_inventory_solver_settings(char)
    if mode == 'only':
        once, _twice = rings_by_copies(char, folder)
        if any(worn.count(item_id) > 1 for item_id in once):
            return True
    shown = _exo_points_shown(char, worn)
    structure = get_structure(char.game_version)
    for item_id in worn if shown else ():
        item = structure.get_item_by_id(item_id)
        if item is None:
            continue
        limits = [stat_id for stat_id, _value in item.max_stats_to_equip]
        limits += [stat_id for gates in item.or_conditions or ()
                   for stat_id, is_max, _value in gates if is_max]
        if any(structure.get_stat_by_id(stat_id).key in shown for stat_id in limits):
            return True
    return False


def _exo_points_shown(char, worn):
    """The keys of the exo points the sheet counts without the solver placing them on a piece."""
    from chardata.inventory_solver import get_effective_stat_overrides
    version = char.game_version
    if exo_per_item(version):
        return set()
    options = read_char_blob(char.options, {}, 'options', char)
    shown = set()
    if exos_global(options) or version not in TRANSCENDENCE_VERSIONS:
        shown = {key for key, option in EXO_OPTIONS if options.get(option) is True}
    structure = get_structure(version)
    overrides = get_effective_stat_overrides(char) or {}
    for key, _option in EXO_OPTIONS:
        stat_id = structure.get_stat_by_key(key).id
        for item_id in worn:
            recorded = (overrides.get(item_id) or {}).get(stat_id)
            item = structure.get_item_by_id(item_id)
            if recorded is not None and item is not None and recorded > sum(
                    value for one, value in item.stats if one == stat_id):
                shown.add(key)
    return shown


def rules_widened(char):
    """Whether today's rules may allow or score higher a set the search could not: a maximum on a stat a tenth of a characteristic adds to, runes beside a global exo, a roll on a stat its piece lists twice."""
    from chardata.inventory_solver import get_effective_stat_overrides
    from chardata.min_stats import solver_maximums
    version = char.game_version
    dependencies = _minimum_dependencies(version)
    for name, (_value, mode) in solver_maximums(char).items():
        if mode == MAXIMUM_ABSOLUTE and any(rate < 1 for rate in dependencies.get(name, [[], []])[1]):
            return True
    options = read_char_blob(char.options, {}, 'options', char)
    if (version in TRANSCENDENCE_VERSIONS and exos_global(options) and transcendence_count(options)
            and any(options.get(option) is True for _key, option in EXO_OPTIONS)):
        return True
    structure = get_structure(version)
    for item_id, rolls in (get_effective_stat_overrides(char) or {}).items():
        item = structure.get_item_by_id(item_id)
        listed = [stat_id for stat_id, _value in item.stats] if item is not None else []
        if any(listed.count(stat_id) > 1 for stat_id in rolls):
            return True
    return False
