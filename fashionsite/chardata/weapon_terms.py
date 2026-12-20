# Copyright (C) 2026 The Dofus Fashionista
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

"""Objective terms for weapon hits: what a weapon's swings add to the best turn, in played characteristic points."""

import logging
import pickle

from chardata.turn_reach import (MIN_DISTANCE, MIXED, range_of, turn_distance, turn_reach,
                                 within_reach)
from fashionistapulp.item_effects import played_characteristics

logger = logging.getLogger(__name__)

VERSIONS = ('dofus3',)
CHARACTERISTIC_STEP = 20
#: Least share of what Power adds to the turn that a played characteristic is taken to add
LEAST_SHARE_OF_POWER = 0.4
SEARCHED = 3


def weapon_swing(item, stats):
    """The weapon as a castable of the turn, potion element picked on these stats; None without hits."""
    from chardata.spell_combo import WeaponCastable
    from fashionistapulp.modelresult import ModelResultItem
    piece = ModelResultItem(item)
    if not getattr(piece, 'ap', 0) or not hasattr(piece, 'non_crit_hits'):
        return None
    piece.mage_weapon_smartly(stats)
    castable = WeaponCastable(piece)
    return castable if castable.alternatives else None


def candidate_weapons(structure, level, forbidden):
    return [item for item in structure.get_available_items_list()
            if structure.get_type_name_by_id(item.type) == 'Weapon'
            and item.level <= level and item.id not in forbidden]


class TurnReader(object):
    """best_turn on one set of stats and spells, on the target when one is given; spell-only turns kept by AP."""

    def __init__(self, stats, spells, ap, game_version, level, reach=MIXED,
                 distance=MIN_DISTANCE, target=None):
        from chardata.spell_combo import ap_primer, ap_within_reach, best_turn
        self.best_turn = best_turn
        self.stats = stats
        self.spells = within_reach(spells, reach, distance, range_of(stats))
        self.ap = ap
        self.game_version = game_version
        self.level = level
        self.reach = reach
        self.distance = distance
        self.target = target
        self.ap_within_reach = ap_within_reach(self.spells, ap)
        self.primed = ap_primer(self.spells, ap, game_version)
        self._spells_only = {}
        self._beside = {}
        self._swings = {}

    def _cast(self, castables, ap, stats=None, deltas=None):
        used = dict(self.stats if stats is None else stats)
        for key, value in (deltas or {}).items():
            used[key] = used.get(key, 0) + value
        return self.best_turn(used, castables, ap, standing={}, game_version=self.game_version,
                              pushback=False, caster_level=self.level, target=self.target,
                              reach=self.reach, distance=self.distance)

    def cast(self, weapon=None, deltas=None, ap=None):
        """(best turn, its cast order) on the spells and the weapon, on `ap` when given."""
        castables = self.spells + ([weapon] if weapon is not None else [])
        return self._cast(castables, self.ap if ap is None else ap, deltas=deltas)

    def full(self, weapon=None, deltas=None):
        return self.cast(weapon, deltas)[0]

    def spells_only(self, ap):
        """(best spell-only turn within ap, the stats once its buffs are cast)."""
        if ap <= 0:
            return 0.0, self.stats
        if ap not in self._spells_only:
            total, order = self._cast(self.spells, ap)
            self._spells_only[ap] = (total, self._buffed(order))
        return self._spells_only[ap]

    def _buffed(self, order):
        from chardata.elemental_states import add_elements, elements_by_cast
        from chardata.spell_combo import add_gauge, ap_steps_by_cast, gauge_by_cast
        counts = {}
        for (name, _damage), (_gained, bare) in zip(order, ap_steps_by_cast(self.spells, order)):
            if not bare:
                counts[name] = counts.get(name, 0) + 1
        stats = dict(self.stats)
        for spell in self.spells:
            if spell.buffs and counts.get(spell.name):
                for stat, value in spell.buff_deltas(counts[spell.name]).items():
                    stats[stat] = stats.get(stat, 0) + value
        values = gauge_by_cast(self.spells, order)
        if values and values[-1] not in self.spells[0].gauge['weapon_bars']:
            add_gauge(stats, self.stats, self.spells, values, -1)
        return add_elements(stats, self.spells, elements_by_cast(self.spells, order), -1)

    def spells_beside(self, spent):
        """(best spell turn once the weapon spends that AP, the stats after its buffs), None when no AP pays it."""
        if spent not in self._beside:
            found = [self.spells_only(self.ap - spent)] if spent <= self.ap else []
            if self.primed and spent <= self.primed[2]:
                _primer, others, ap = self.primed
                total, order = self._cast(others, ap - spent) if ap > spent else (0.0, [])
                found.append((total, self._buffed(order)))
            self._beside[spent] = max(found, key=lambda turn: turn[0]) if found else None
        return self._beside[spent]

    def one_swing(self, weapon, spent):
        """One swing after the buffs of the spell turn beside it."""
        key = (id(weapon), spent)
        if key not in self._swings:
            self._swings[key] = self._cast([weapon], weapon.cost,
                                           stats=self.spells_beside(spent)[1])[0]
        return self._swings[key]

    def swing_counts(self, weapon):
        cost = weapon.cost
        if not cost or cost > self.ap_within_reach:
            return 0
        most = self.ap_within_reach // cost
        return min(most, weapon.limit) if weapon.limit else most

    def lower_gain(self, weapon):
        """The spell turn on the AP left, what a first cast gives beyond its cost included, then the swings after its buffs."""
        without = self.spells_only(self.ap)[0]
        best = without
        for swings in range(1, self.swing_counts(weapon) + 1):
            spent = swings * weapon.cost
            beside = self.spells_beside(spent)
            if beside is None:
                break
            best = max(best, beside[0] + swings * self.one_swing(weapon, spent))
        return best - without

    def gain(self, weapon):
        """The turn with the weapon less the turn without it, from best_turn itself."""
        if not self.swing_counts(weapon):
            return 0.0
        return self.full(weapon) - self.spells_only(self.ap)[0]


def stat_lines_value(item, weights, structure):
    return sum(weights.get(structure.get_stat_by_id(stat_id).key, 0) * value
               for stat_id, value in item.stats)


def turn_per_point(reader, worn, played):
    """The turn a point of the played characteristics adds, kept off 0 by what Power adds when the turn is mostly cast in other elements; 0 when they add nothing."""
    base = reader.full(worn)

    def added(keys):
        raised = reader.full(worn, {key: CHARACTERISTIC_STEP for key in keys})
        return (raised - base) / float(CHARACTERISTIC_STEP * len(played))
    per_point = added(played)
    return max(per_point, LEAST_SHARE_OF_POWER * added(('pow',))) if per_point > 0 else 0


def terms_on_stats(reader, weights, worn, weapons_by_id, line_values=None, searched=SEARCHED,
                   per_point=None):
    """{item id: term} on one set of stats, priced at per_point when given; the shortlist and the worn weapon get best_turn's gain."""
    played = played_characteristics(weights)
    if not played:
        return {}
    per_point = per_point or turn_per_point(reader, worn, played)
    if not per_point:
        return {}
    paid = sum(weights.get(key, 0) for key in played) / float(len(played))
    gains = {item_id: reader.lower_gain(weapon) for item_id, weapon in weapons_by_id.items()}
    line_values = line_values or {}

    def estimate(item_id):
        return gains[item_id] / per_point * paid + line_values.get(item_id, 0)
    shortlist = sorted(gains, key=estimate, reverse=True)[:searched]
    worn_id = getattr(getattr(worn, 'weapon', None), 'id', None)
    if worn_id in weapons_by_id:
        shortlist.append(worn_id)
    for item_id in set(shortlist):
        gains[item_id] = max(gains[item_id], reader.gain(weapons_by_id[item_id]))
    return {item_id: gain / per_point * paid for item_id, gain in gains.items() if gain > 0}


def weapon_hit_terms(char, result, model_input, range_total=None, worn_only=False, per_point=None,
                     target=None):
    """{weapon item id: objective term}, read on the set `result` wears, on the target when one is given, its range raised to range_total and its turn priced at per_point when given, for its own weapon alone when worn_only; {} when weapon hits do not apply."""
    game_version = getattr(char, 'game_version', None)
    if result is None or game_version not in VERSIONS:
        return {}
    if 'weapon' in (model_input.empty_slot_types or []) or (model_input.locked_equips or {}).get('weapon'):
        return {}
    weights = model_input.objective_values
    if not played_characteristics(weights):
        return {}
    from chardata.solution import get_solution_from_minimal
    from fashionistapulp.structure import get_structure
    try:
        solution = get_solution_from_minimal(char, pickle.loads(pickle.dumps(result)),
                                             refresh_base_stats=False)
        stats = dict(solution.get_stats_total())
    except Exception:
        logger.exception('could not read the first set of char %s for weapon hit terms',
                         getattr(char, 'id', '?'))
        return {}
    if range_total is not None and range_total > range_of(stats):
        stats['range'] = range_total
    worn_id = result.item_per_slot.get('weapon') if worn_only else None
    candidates = [item for item in candidate_weapons(get_structure(game_version), char.level,
                                                     model_input.forbidden_equips or ())
                  if not worn_only or item.id == worn_id]
    return _terms_on_set(char, solution, stats, weights, candidates, per_point, target)


def worn_weapon_hits(char, solution, weights):
    """The objective term of the weapon `solution` wears, locked and forbidden ones included; 0.0 when weapon hits do not apply."""
    game_version = getattr(char, 'game_version', None)
    if game_version not in VERSIONS or not played_characteristics(weights):
        return 0.0
    from fashionistapulp.structure import get_structure
    worn = [piece for piece in solution.items.get('Weapon') or () if piece.item_added]
    item = get_structure(game_version).get_item_by_id(worn[0].id) if worn else None
    if item is None:
        return 0.0
    return _terms_on_set(char, solution, dict(solution.get_stats_total()), weights,
                         [item]).get(item.id, 0.0)


def _terms_on_set(char, solution, stats, weights, candidates, per_point=None, target=None):
    """{weapon item id: objective term} of the candidate weapons, read on `stats` with the spells of the set `solution`."""
    from chardata.spell_combo import castable_spells, combat_ap
    from chardata.spell_modifiers import worn_spell_modifiers
    from chardata.spells_view import _weapon_castable
    from chardata.temporix_mode import solution_uses_temporix
    from fashionistapulp.structure import get_structure
    game_version = char.game_version
    ap = combat_ap(stats.get('ap'), game_version,
                   temporix=solution_uses_temporix(solution, game_version))
    reach, distance = turn_reach(char), turn_distance(char)
    spells = within_reach(castable_spells(char.char_class, char.level, game_version,
                                          modifiers=worn_spell_modifiers(solution, game_version)),
                          reach, distance, range_of(stats))
    if not ap or not spells:
        return {}
    structure = get_structure(game_version)
    weapons = {}
    for item in candidates:
        swing = weapon_swing(item, stats)
        # Without a uses-per-turn value the swings would fill the whole turn
        if swing is not None and swing.limit and within_reach([swing], reach, distance):
            weapons[item.id] = swing
    if not weapons:
        return {}
    reader = TurnReader(stats, spells, ap, game_version, char.level, reach, distance, target)
    line_values = {item_id: stat_lines_value(structure.get_item_by_id(item_id), weights, structure)
                   for item_id in weapons}
    return terms_on_stats(reader, weights, _weapon_castable(solution, reach, distance), weapons,
                          line_values, per_point=per_point)
