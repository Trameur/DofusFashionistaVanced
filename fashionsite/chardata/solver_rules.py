# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a set searched before the solver's rules last changed is still worth under them."""
import weakref
from collections import Counter

from chardata.char_blobs import read_char_blob
from chardata.malus_exos import most_on_a_malus, pieces_of
from chardata.presets import PERCENT_RESIST_KEYS
from fashionistapulp.exo_options import EXO_OPTIONS, exo_per_item, exos_global
from fashionistapulp.model import (EXO_LOCKS, MAXIMUM_ABSOLUTE, SOLVER_RULES_REVISION,
                                   TRANSCENDENCE_LOCKS, TRANSCENDENCE_VERSIONS, ModelInput,
                                   _minimum_dependencies, dracorune_count, transcendence_count)
from fashionistapulp.structure import get_structure


def rules_of(minimal):
    """The revision of the rules the set was searched under, 0 before they were counted."""
    return getattr(minimal, 'rules', None) or 0


def rules_are_current(minimal):
    return rules_of(minimal) == SOLVER_RULES_REVISION


def set_may_be_refused(char, minimal):
    """Whether the set may break a rule its search did not have, or was scored on points it does not have."""
    worn = [item_id for item_id in minimal.item_per_slot.values() if item_id is not None]
    rules = rules_of(minimal)
    return ((rules < 1 and _breaks_the_first_rules(char, worn))
            or (rules < 2 and (_counts_a_second_mp_exo(char, worn) or _was_paid_for_lost_points(char, worn)))
            or (rules < 3 and _lost_the_lock_of_a_copy(char, minimal)))


def _breaks_the_first_rules(char, worn):
    """A ring worn more than it is owned, a piece refused above some AP, MP or range beside an exo point the search could leave out."""
    from chardata.inventory_solver import get_inventory_solver_settings, rings_by_copies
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


def _counts_a_second_mp_exo(char, worn):
    """The exo Gelano beside a piece recorded with an MP exo."""
    if exo_per_item(char.game_version):
        return False
    structure = get_structure(char.game_version)
    gelano = structure.get_item_by_name('Gelano (#1)')
    return (gelano is not None and gelano.id in {structure.current_item_id(item_id) for item_id in worn}
            and 'mp' in _recorded_exos(char, worn))


def _was_paid_for_lost_points(char, worn):
    """A negative weight on a stat the worn set or a worn piece caps."""
    from chardata.stats_weights import get_stats_weights
    structure = get_structure(char.game_version)
    items = [item for item in map(structure.get_item_by_id, worn) if item is not None]
    pieces = Counter(item.set for item in items if item.set)
    capped = {stat_id for item in items for stat_id, _value in getattr(item, 'max_caps', None) or ()}
    for set_id, count in pieces.items():
        capped |= {stat_id for number, stat_id, _value in structure.get_set_by_id(set_id).max_caps or ()
                   if number == count}
    if not capped:
        return False
    weights = get_stats_weights(char, persist=False)
    return any((weights.get(structure.get_stat_by_id(stat_id).key) or 0) < 0 for stat_id in capped)


def _lost_the_lock_of_a_copy(char, minimal):
    """Two copies of a ring locked with their own exo or transcendence rune, one of which the set does not hold."""
    from chardata.lock_forbid import get_inclusions_dict
    from chardata.piece_additions import model_options
    inclusions = get_inclusions_dict(char)
    twice = {item_id for item_id, copies in Counter(filter(None, inclusions.values())).items() if copies > 1}
    if not twice or char.game_version not in TRANSCENDENCE_VERSIONS:
        return False
    options = read_char_blob(char.options, {}, 'options', char)
    locks = model_options(options, inclusions, char.game_version)
    for name, field in ((TRANSCENDENCE_LOCKS, 'transcendences'), (EXO_LOCKS, 'placed_exos')):
        if name == EXO_LOCKS and exos_global(options):
            continue
        asked = Counter((inclusions[slot], value) for slot, value in locks.get(name, {}).items()
                        if inclusions[slot] in twice)
        if asked - Counter(map(tuple, (getattr(minimal, field, None) or {}).values())):
            return True
    return False


def _exo_points_shown(char, worn):
    """The keys of the exo points the sheet counts without the solver placing them on a piece."""
    version = char.game_version
    if exo_per_item(version):
        return set()
    options = read_char_blob(char.options, {}, 'options', char)
    shown = set()
    if exos_global(options) or version not in TRANSCENDENCE_VERSIONS:
        shown = {key for key, option in EXO_OPTIONS if options.get(option) is True}
    return shown | _recorded_exos(char, worn)


def _recorded_exos(char, worn):
    """The keys of the exo points the player recorded on worn pieces."""
    from chardata.inventory_solver import get_effective_stat_overrides
    shown = set()
    structure = get_structure(char.game_version)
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


def rules_widened(char, rules=0, bound=None):
    """Whether today's rules may allow or score higher a set that a search under those rules could not; bound is what that search proved no set beats."""
    return ((rules < 1 and _widened_by_the_first_rules(char))
            or (rules < 2 and _may_go_below_zero_resist(char))
            or (rules < 3 and _may_cancel_a_malus(char)
                and (bound is None or _may_beat_on_a_malus(char, bound))))


def awaits_the_bound(char, minimal):
    """Whether the set was searched before an exo could go on a malus the build may wear."""
    return rules_of(minimal) < 3 and _may_cancel_a_malus(char)


def beaten_on_a_malus(char, minimal):
    """Whether an exo placed on a piece removing its stat may give a set worth more than this one."""
    if not awaits_the_bound(char, minimal):
        return False
    from chardata.own_value import weights_input, weights_value
    from chardata.solution import working_copy
    from chardata.version_copy import in_version
    with in_version(char.game_version):
        return _may_beat_on_a_malus(char, weights_value(char, minimal, weights_input(char, working_copy(minimal))))


def _may_cancel_a_malus(char):
    """Whether an exo the build asks for could go on a piece it may wear that removes a point of its stat."""
    from chardata.piece_additions import exos_placed
    version = char.game_version
    options = read_char_blob(char.options, {}, 'options', char)
    if not exos_placed(version) or exos_global(options):
        return False
    keys = {key for key, option in EXO_OPTIONS if options.get(option) is True}
    if not keys:
        return False
    removing = {piece.id for piece in pieces_of(get_structure(version))
                if piece.level <= char.level and not piece.malus.isdisjoint(keys)}
    return bool(removing) and bool(removing - _never_worn(char))


def _may_beat_on_a_malus(char, worth):
    """Whether a set the exos on a malus allow may be worth more on the weights; yes when runes, locked additions, changed rolls, TemporiX or prices read on a set leave it unknown."""
    from chardata.inventory_solver import get_effective_stat_overrides
    from chardata.proof import counts_more_than_the_weights
    from chardata.stats_weights import get_stats_weights
    from chardata.util import base_stats_by_attr_for
    options = read_char_blob(char.options, {}, 'options', char)
    if (options.get('temporix') or transcendence_count(options) or dracorune_count(options)
            or any(options.get(locks) for locks in (TRANSCENDENCE_LOCKS, EXO_LOCKS))
            or get_effective_stat_overrides(char) or counts_more_than_the_weights(char)):
        return True
    model_input = ModelInput(
        char.level, base_stats_by_attr_for(char), {}, {}, _never_worn(char), get_stats_weights(char, persist=False),
        options, char.char_class, 5 * (char.level - 1) if char.allow_points_distribution else 0)
    most = most_on_a_malus(get_structure(char.game_version), model_input,
                           [key for key, option in EXO_OPTIONS if options.get(option) is True])
    return most is None or most > worth


def _never_worn(char):
    """The items the build's search leaves out: excluded, or outside the only inventory it may use."""
    from chardata.inventory_solver import apply_inventory_restriction, get_inventory_solver_settings
    from chardata.lock_forbid import get_every_excluded_row
    excluded = set(get_every_excluded_row(char))
    mode, folder = get_inventory_solver_settings(char)
    if mode == 'only':
        excluded = set(apply_inventory_restriction(char, excluded, folder))
    return excluded


def _may_go_below_zero_resist(char):
    """Whether a piece or a set the build may wear lowers a % resist it asks no minimum of 0 or more on."""
    from chardata.min_stats import get_min_stats
    structure = get_structure(char.game_version)
    minimums = get_min_stats(char)
    free = set()
    for stat in _percent_resists(structure):
        asked = minimums.get(stat.name)
        if not isinstance(asked, int) or asked < 0:
            free.add(stat.id)
    if not free:
        return False
    lowering = [(number, [item_id for item_id, level in pieces if level <= char.level])
                for stat_id, number, pieces in _resist_losses(structure) if stat_id in free]
    lowering = [(number, pieces) for number, pieces in lowering if len(pieces) >= number]
    if not lowering:
        return False
    excluded = _never_worn(char)
    return any(len(set(pieces) - excluded) >= number for number, pieces in lowering)


def _percent_resists(structure):
    return [stat for stat in map(structure.get_stat_by_key, PERCENT_RESIST_KEYS) if stat is not None]


_losses = weakref.WeakKeyDictionary()


def _resist_losses(structure):
    """[(% resist stat id, pieces worn, [(item id, level)])] of each piece and set bonus that lowers one, read once per structure."""
    if structure not in _losses:
        resists = {stat.id for stat in _percent_resists(structure)}
        found = []
        members = {}
        for item in structure.get_available_items_list():
            members.setdefault(item.set, []).append((item.id, item.level))
            found += [(stat_id, 1, [(item.id, item.level)]) for stat_id, value in item.stats
                      if stat_id in resists and value < 0]
        for item_set in structure.sets_list:
            found += [(stat_id, number, members.get(item_set.id, ()))
                      for number, stat_id, value in item_set.bonus if stat_id in resists and value < 0]
        _losses[structure] = found
    return _losses[structure]


def _widened_by_the_first_rules(char):
    """A maximum on a stat a tenth of a characteristic adds to, runes beside a global exo, a roll on a stat its piece lists twice."""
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
