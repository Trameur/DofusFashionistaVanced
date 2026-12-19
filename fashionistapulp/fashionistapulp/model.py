# -*- coding: utf-8 -*-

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

import hashlib
import json
import logging
import math
import time
from copy import deepcopy
from types import SimpleNamespace

from . import dracorune_terms, dracorunes, transcendence
from .transcendence_terms import (TRANSCENDENCE_VERSIONS, class_key, copy_runes,
                                  copy_takes_rune, dracorune_kind, hall_rows, rune_allowed_on,
                                  rune_fits, runes_by_stat)
from .exo_options import EXO_OPTIONS, EXO_PLACEMENT_OPTION, exo_count, exos_global, forgeable_type
from .game_versions import get_game_version, main_game
from .item_effects import effect_term, load_effect_table
from .passives import passives_in_lines
from .temporix import (is_on as temporix_is_on, shiny_items_by_id,
                       temporix_only_item_ids)
from .dofus_constants import TYPE_NAME_TO_SLOT_NUMBER, SLOT_NAME_TO_TYPE, get_stat_maximum, percent_resist_cap, get_soft_caps_for, tier_widths_after_scroll, scrolls_push_cost_curve, NON_STAT_WEIGHT_KEYS
from . import lpproblem
from .lpproblem import LpProblem2
from .modelresult import (ModelResultMinimal, exo_points_shown, level_prospecting,
                          wisdom_per_ap_mp_dodge_point)
import pulp
from .restrictions import Restrictions
from .structure import (fits_the_class, fits_the_level, fits_the_wearer,
                        get_structure, level_to_wear)

from collections import Counter

logger = logging.getLogger(__name__)

#: minimum_stats key: HP / (1 - mean of the five % resists / 100) must reach it
EFFECTIVE_HP_MINIMUM = 'Effective HP'
EFFECTIVE_HP_CONSTRAINT = 'effective_hp_minimum'
PERCENT_RESISTS = ('% Neutral Resist', '% Earth Resist', '% Fire Resist', '% Water Resist',
                   '% Air Resist')

#: maximum_stats modes: the set never goes above, or what is above no longer scores
MAXIMUM_ABSOLUTE = 'absolute'
MAXIMUM_TRUNCATE = 'truncate'
MAXIMUM_MODES = (MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE)

#: A build weighing none of these gets no value for the effects of its pieces
EFFECT_WEIGHT_KEYS = ('dam', 'hp', 'ap', 'mp', 'ch', 'permedam', 'perrandam',
                      'str', 'int', 'agi', 'pow', 'heals', 'trocadeur')

TRUNCATED_PREFIX = 'statmax'
MAXIMUM_CONSTRAINT = 'stat_maximum_%s'

#: Right hand side of a point cap the player left empty, above any value points can give
NO_POINT_CAP = 100000

DRACORUNE_PREFIX = 'draco'
DRACORUNE_TOTAL = 'draco_total'
DRACORUNE_LOCKS = 'dracorune_locks'
TRANSCENDENCE_OPTION = 'transcendence'
TRANSCENDENCE_KEY_REVISION = 1
EXO_PLACEMENT_KEY_REVISION = 1
TRANSCENDENCE_PREFIX = 'trans'
TRANSCENDENCE_TOTAL = 'trans_total'
EXO_PLACEMENT_PREFIX = 'exoon'
TRANSCENDENCE_LOCKS = 'transcendence_locks'
EXO_LOCKS = 'exo_locks'
ADDITION_BANS = 'addition_bans'
BANNED_DRACORUNE = 'dracorune'
BANNED_TRANSCENDENCE = 'transcendence'
REQUIRED_PASSIVES_OPTION = 'required_passives'
PASSIVE_PREFIX = 'passive'


def banned_items(options, kind):
    """Ids of the pieces the build keeps free of that kind of addition, BANNED_DRACORUNE or BANNED_TRANSCENDENCE."""
    bans = (options or {}).get(ADDITION_BANS)
    if not isinstance(bans, dict):
        return set()
    return {item_id for item_id, kinds in bans.items()
            if isinstance(item_id, int) and isinstance(kinds, (list, tuple)) and kind in kinds}


def _positive_count(options, key):
    count = (options or {}).get(key, 0)
    if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
        return 0
    return count


def dracorune_count(options):
    """The runes a build allows, 0 unless its options carry a positive int."""
    return _positive_count(options, 'dracorunes')


def transcendence_count(options):
    """The transcendence runes a build allows, 0 unless its options carry a positive int."""
    return _positive_count(options, TRANSCENDENCE_OPTION)


def readable_runes(version):
    """The version's runes file as load_runes reads it, None without one or when it cannot be read."""
    try:
        return dracorunes.load_runes(version)
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        logger.exception('The runes file of %s cannot be read, no dracorune is offered', version)
        return None


def dracorune_signature(version):
    """[source tag, short sha of the content] of the version's runes file, None without a readable one."""
    runes = readable_runes(version)
    if runes is None:
        return None
    content = json.dumps(runes, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return [runes.get('source_tag'),
            hashlib.sha256(content.encode('ascii')).hexdigest()[:16]]


def readable_transcendence_runes(version):
    """The version's transcendence runes, [] outside TRANSCENDENCE_VERSIONS, without a file or when it cannot be read."""
    if version not in TRANSCENDENCE_VERSIONS:
        return []
    try:
        return transcendence.load_runes(version)
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        logger.exception('The transcendence runes file of %s cannot be read, no rune is offered', version)
        return []


def transcendence_signature(version):
    """Short sha of the version's transcendence runes, None when it offers none."""
    runes = readable_transcendence_runes(version)
    if not runes:
        return None
    content = json.dumps(runes, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(content.encode('ascii')).hexdigest()[:16]


def _dracorune_slug(key):
    kind, _, move = key.partition(':')
    return '_'.join([kind[:1]] + [part for part in move.split('>') if part])


def _effective_hp_terms(floor):
    """(coefficient, stat name) of the effective HP row for that floor."""
    return ([(1, 'HP'), (1, 'Vitality')]
            + [(floor / 500.0, name) for name in PERCENT_RESISTS])


def required_passives(options):
    """The spell ids of the passives the options require, () for a build that never set any."""
    if not isinstance(options, dict):
        return ()
    return tuple(sorted({spell_id for spell_id in options.get(REQUIRED_PASSIVES_OPTION) or ()
                         if isinstance(spell_id, int) and not isinstance(spell_id, bool)}))


def _minimum_dependencies(version):
    """{stat name: [[stat names], [multipliers]]}, the stats a minimum on that stat also counts."""
    wisdom_rate = 1.0 / wisdom_per_ap_mp_dodge_point(version)
    dependencies = {'Dodge': [['Agility'],[0.1]],
                    'Lock': [['Agility'],[0.1]],
                    'AP Reduction': [['Wisdom'],[wisdom_rate]],
                    'MP Reduction': [['Wisdom'],[wisdom_rate]],
                    'AP Loss Resist': [['Wisdom'],[wisdom_rate]],
                    'MP Loss Resist': [['Wisdom'],[wisdom_rate]],
                    'Initiative': [['Agility', 'Intelligence', 'Strength', 'Chance'],
                                   [1, 1, 1, 1]],
                    'Prospecting': [['Chance'],[0.1]],
                    'Pods': [['Strength'],[5]],
                    'HP': [['Vitality'],[1]]}
    if main_game(version) == 'touch':
        dependencies['Dodge'] = [['Chance'], [0.1]]
        del dependencies['Prospecting']
        del dependencies['Pods']
    return dependencies

def _minimum_bound(version, stat_name, value, level):
    """What the stat and its dependencies must sum to for a minimum of value."""
    if stat_name == 'HP':
        return value - 55 - 5*(level-1)
    if stat_name == 'Prospecting' and main_game(version) == 'touch':
        return value - level_prospecting(version, level)
    return value


class Model:

    def __init__(self, stat_overrides=None, temporix=False):
        # TemporiX has other item values and caps, never pooled with classic models
        self.temporix = bool(temporix)
        self.create_structure()

        if self.temporix:
            self._wear_shiny(stat_overrides or {})
        if stat_overrides:
            self._apply_stat_overrides(stat_overrides)
        self._build_dracorune_candidates()
        self._build_transcendence_candidates()

        self.problem = LpProblem2()
        self.restrictions = Restrictions()
        self.item_count = len(self.items_list)

        self.create_variables()
        self.create_constraints()

    _EXO_STAT_KEYS = {'ap', 'mp', 'range'}

    @property
    def _exo_per_item(self):
        return get_game_version(self.structure.game_version).exo_per_item

    _exo_global = False

    @property
    def _exos_placeable(self):
        """True where the version lets the solver place each exo on a worn piece, like a transcendence rune."""
        return (getattr(self.structure, 'game_version', 'dofus3') in TRANSCENDENCE_VERSIONS
                and not self._exo_per_item)

    @property
    def _exos_placed(self):
        """True where an exo point is only gained on a worn piece the solver places it on, unless the build keeps its exos global."""
        return self._exos_placeable and not self._exo_global

    def _apply_stat_overrides(self, stat_overrides):
        # Extra AP, MP or Range is an exo: the piece keeps its catalogue value, see 'exo'
        self._exo_carriers = {key: set() for key in self._EXO_STAT_KEYS}
        # Above the catalogue on another stat: an over, no exo on top of it
        self._overed_items = set()
        for item_id, item_overrides in stat_overrides.items():
            for stat_id, recorded in item_overrides.items():
                stat = self.structure.get_stat_by_id(stat_id)
                if not stat:
                    continue
                catalogue = 0
                for other_id, value in self.structure.get_item_by_id(
                        item_id).stats if self.structure.get_item_by_id(
                            item_id) else ():
                    if other_id == stat_id:
                        catalogue = value
                if recorded <= catalogue:
                    continue
                if stat.key in self._EXO_STAT_KEYS:
                    self._exo_carriers[stat.key].add(item_id)
                else:
                    self._overed_items.add(item_id)

        new_items_list = []
        for item in self.items_list:
            item_overrides = stat_overrides.get(item.id)
            if item_overrides:
                item = deepcopy(item)
                new_stats = []
                seen_stat_ids = set()
                for stat_id, value in item.stats:
                    if stat_id in item_overrides:
                        stat = self.structure.get_stat_by_id(stat_id)
                        if stat and stat.key in self._EXO_STAT_KEYS:
                            new_stats.append((stat_id, min(item_overrides[stat_id], value)))
                        else:
                            new_stats.append((stat_id, item_overrides[stat_id]))
                        seen_stat_ids.add(stat_id)
                    else:
                        new_stats.append((stat_id, value))
                for stat_id, value in item_overrides.items():
                    if stat_id not in seen_stat_ids:
                        stat = self.structure.get_stat_by_id(stat_id)
                        if stat and stat.key in self._EXO_STAT_KEYS:
                            pass  # new AP/MP/Range stat = exo, handled by modify_stat_total_constraints
                        else:
                            new_stats.append((stat_id, value))
                item.stats = new_stats
            new_items_list.append(item)
        self.items_list = new_items_list
        
    def _build_dracorune_candidates(self):
        """{item id: [Variant]} of the worn lines, empty when the version has no runes file."""
        self.dracorune_candidates = {}
        runes = readable_runes(getattr(self.structure, 'game_version', 'dofus3'))
        try:
            found, problems = dracorune_terms.candidates(self.items_list, runes, self.structure)
        except (KeyError, TypeError, ValueError):
            logger.exception('The runes file cannot be read, no dracorune is offered')
            return
        for item_id, message in problems:
            logger.error('No dracorune for item %s: %s', item_id, message)
        self.dracorune_candidates = found

    def _build_transcendence_candidates(self):
        """{item id: {stat key: line}} of the pieces a transcendence rune may go on, and the runes by stat; empty outside TRANSCENDENCE_VERSIONS."""
        self.transcendence_candidates = {}
        self.transcendence_runes = {}
        self.exo_candidates = self._rune_free_pieces() if self._exos_placeable else {}
        runes = readable_transcendence_runes(getattr(self.structure, 'game_version', 'dofus3'))
        if not runes:
            return
        try:
            by_stat = runes_by_stat(runes)
        except (KeyError, TypeError, ValueError):
            logger.exception('The transcendence runes file cannot be read, no rune is offered')
            return
        self.transcendence_candidates = self.exo_candidates or self._rune_free_pieces()
        self.transcendence_runes = by_stat

    def _rune_free_pieces(self):
        """{item id: {stat key: line}} of the pieces that may take a rune or an exo: forgeable, no over, no exo of their own, not TemporiX, not the exo Gelano."""
        carriers = set().union(*(getattr(self, '_exo_carriers', None) or {}).values())
        overed = getattr(self, '_overed_items', None) or set()
        exo_gelano = self._exo_gelano_id()
        found = {}
        for item in self.items_list:
            if item.id == exo_gelano or not copy_takes_rune(
                    self.structure.get_type_name_by_id(item.type),
                    getattr(item, 'weapon_key', None),
                    overed=item.id in overed, exo_carrier=item.id in carriers,
                    temporix=self.temporix):
                continue
            lines = {}
            for stat_id, value in item.stats:
                stat = self.structure.get_stat_by_id(stat_id)
                if stat is not None:
                    lines[stat.key] = lines.get(stat.key, 0) + value
            found[item.id] = lines
        return found

    def _wear_shiny(self, stat_overrides):
        # A piece with recorded rolls was forgemaged, so it can't be shiny
        shiny = shiny_items_by_id(self.structure)
        self.items_list = [
            item if item.id in stat_overrides else shiny.get(item.id, item)
            for item in self.items_list]

    def create_structure(self):
        self.structure = get_structure()
        self.stat_maximum = get_stat_maximum(
            getattr(self.structure, 'game_version', 'dofus3'),
            temporix=getattr(self, 'temporix', False))
        self.items_list = self.structure.get_available_items_list()
        self.sets_list = self.structure.get_sets_list()
        self.stats_list = self.structure.get_stats_list()
        self.main_stats_list = self.structure.get_main_stats_list()

    def create_variables(self):
        self.create_item_number_variables()
        self.create_item_presence_variables()
        self.create_set_variables()
        self.create_stat_total_variables()
        self.create_stat_points_variables()
        self.create_light_set_variables()
        self.create_prysmaradite_variables()
        self.create_capped_resistance_variables()
        self.create_passive_variables()
    
    def create_capped_resistance_variables(self):
        adv_mins = self.structure.get_adv_mins()
        for stat in adv_mins:
            is_percent_resist_sum = all(stat_name.strip().startswith('%') and stat_name.strip().endswith('Resist') 
                                      for stat_name in stat['stats'])
            if is_percent_resist_sum:
                for stat_name in stat['stats']:
                    stat_obj = self.structure.get_stat_by_name(stat_name)
                    var_id = f"capped_{stat_obj.key}"
                    self.problem.setup_variable('capped_resist', var_id, 0,
                                                percent_resist_cap(self.structure.game_version))
    
    def create_item_number_variables(self):
        # Dofus 2/3 allow two copies of a setless ring; Retro 1.29 never allows the same ring twice.
        rings_can_double = get_game_version(self.structure.game_version).rings_can_double
        for item in self.items_list:
            doublable = (rings_can_double
                         and self.structure.get_type_name_by_id(item.type) == 'Ring'
                         and item.set is None)
            max_number = 2 if doublable else 1
            self.problem.setup_variable('x', item.id, 0, max_number)
    
    def create_item_presence_variables(self):
        for item in self.items_list:
            self.problem.setup_variable('p', item.id, 0,  1)
    
    def create_set_variables(self):
        self.set_count = len(self.sets_list)     
        self._max_set_pieces = max([8] + [
            max([len(item_set.items)] + [num_items for num_items, _, _ in item_set.bonus]
                + [num_items for num_items, _, _ in item_set.max_caps])
            for item_set in self.sets_list])
     
        for item_set in self.sets_list:
            self.problem.setup_variable('s', item_set.id, 0, self._max_set_pieces + 1)
            for slot_number in range(0, self._max_set_pieces + 2):
                self.problem.setup_variable('ss', '%d_%d' % (item_set.id, slot_number), 0, 1)    

    def create_stat_total_variables(self):
        self.stat_count = len(self.stats_list)

        # A set cap can go below the base (6-piece Cire Momore caps MP at 2): needs an overage var
        self._capped_stat_ids = set()
        for item_set in self.sets_list:
            if not item_set.max_caps:
                continue
            for num_items, stat_id, max_value in item_set.max_caps:
                stat = self.structure.get_stat_by_id(stat_id)
                if stat and stat.name in self.stat_maximum:
                    self._capped_stat_ids.add(stat_id)
        for item in self.items_list:
            for stat_id, max_value in getattr(item, 'max_caps', None) or ():
                stat = self.structure.get_stat_by_id(stat_id)
                if stat and stat.name in self.stat_maximum:
                    self._capped_stat_ids.add(stat_id)

        for stat in self.stats_list:
            if stat.name in self.stat_maximum:
                self.problem.setup_variable('stat', stat.id, None, self.stat_maximum[stat.name])
                # Gear total, not capped: 13 AP of gear is equippable, the sheet reads 12
                self.problem.setup_variable('total', stat.id, None, None)
                # 1 when the total is over the cap
                self.problem.setup_variable('capped', stat.id, 0, 1)
            else:
                self.problem.setup_variable('stat', stat.id, None, None)

        for stat_id in self._capped_stat_ids:
            stat = self.structure.get_stat_by_id(stat_id)
            if stat and stat.name in self.stat_maximum:
                self.problem.setup_variable('overage', stat_id, 0, self.stat_maximum[stat.name])

        # One exo point per stat for the whole build, or one per forgeable piece
        exo_bound = None if self._exo_per_item else 1
        for stat in self.stats_list:
            if stat.key in self._EXO_STAT_KEYS:
                self.problem.setup_variable('exo', stat.id, 0, exo_bound)

    def create_stat_points_variables(self):
        self.stat_count = len(self.stats_list)
        
        for stat in self.main_stats_list:
            for i in range(0, 6):
                self.problem.setup_variable('stat_point', 'statpoint_%d_%d' % (i, stat.id), 0, None)  
            for i in range(0, 5):  
                self.problem.setup_variable('stat_point_max', 'statpointmax_%d_%d' % (i, stat.id), 0, 1)  
    
    def create_light_set_variables(self):
        self.problem.setup_variable('ytrophy', 1, 0,  1)
        self.problem.setup_variable('ytrophy', 2, 0,  1)
        self.problem.setup_variable('trophies', 1, 0,  1)

    def create_prysmaradite_variables(self):
        self.problem.setup_variable('prysmaradite', 1, 0,  1)

    def create_passive_variables(self):
        """Each passive the model can give, read on its item's presence when one item is its only source, on a variable of its own when a set or another item also grants it."""
        item_ids = {item.id for item in self.items_list}
        set_ids = {item_set.id for item_set in self.sets_list}
        self._passive_sources = {}
        self._passive_columns = {}
        for spell_id, passive in sorted(self.structure.passive_sources.items()):
            sources = [('p', item_id) for item_id in passive.items if item_id in item_ids]
            for set_id, pieces in passive.sets:
                if set_id in set_ids:
                    sources.extend(('ss', '%d_%d' % (set_id, count + 1))
                                   for count in range(pieces, self._max_set_pieces + 1))
            if not sources:
                continue
            if len(sources) == 1:
                self._passive_columns[spell_id] = sources[0]
                continue
            self.problem.setup_variable(PASSIVE_PREFIX, spell_id, 0, 1)
            self._passive_columns[spell_id] = (PASSIVE_PREFIX, spell_id)
            self._passive_sources[spell_id] = sources
        self._passive_carrier_columns = self._passive_carriers()

    def _passive_carriers(self):
        """{item id: column} of the items whose only passive also comes from another source: their effect is that passive's."""
        carriers = {}
        for spell_id, sources in self._passive_sources.items():
            for category, item_id in sources:
                if category != 'p':
                    continue
                item = self.structure.get_item_by_id(item_id)
                if set(passives_in_lines(item.localized_extras)) == {spell_id}:
                    carriers[item_id] = self._passive_columns[spell_id]
        return carriers

    def _add_item_term(self, item_id, term):
        carriers = getattr(self, '_passive_carrier_columns', None) or {}
        category, key = carriers.get(item_id, ('p', item_id))
        self.problem.add_to_of(category, key, term)
        
        
    def add_weird_item_weights_to_objective_funcion(self, objective_values, level):
        version = getattr(self.structure, 'game_version', 'dofus3')
        table = load_effect_table(version)
        if table is None and version != 'beta':
            return

        if not any(objective_values.get(s, 0) for s in EFFECT_WEIGHT_KEYS):
            return

        if table is None:
            self._legacy_weird_item_weights(objective_values, level)
            return
        for key, entry in table['items'].items():
            term = effect_term(entry, objective_values, level)
            if not term:
                continue
            item = self._effect_table_item(key)
            if item is not None:
                self._add_item_term(item.id, term)

    def _effect_table_item(self, key):
        if key.startswith('site:'):
            return self.structure.get_item_by_id(int(key[len('site:'):]))
        return self.structure.get_item_by_ankama_id(int(key))

    # Beta only, until it has its own effect table
    def _legacy_weird_item_weights(self, objective_values, level):
        #Crimson Dofus
        #Deep Crimson: When attacked, the bearer gains 1% final damage for 2 turns (stackable 10 times).
        crimson_dofus_new_stat_weight = objective_values.get('permedam', 0) * 7 + objective_values.get('perrandam', 0) * 7
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Crimson Dofus').id, 
                               crimson_dofus_new_stat_weight)
        
        #Adding more weight to Emerald Dofus equivalent to 0.5 * level HP
        #At the end of the turn, gives 100% of the owner's level in shield points for each adjacent enemy.\nSummons are not counted.
        emerald_dofus_new_stat_weight = objective_values.get('hp', 0) * 0.5 * level
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Emerald Dofus').id, 
                               emerald_dofus_new_stat_weight)
        
        #Adding more weight to Turquoise Dofus equivalent to 5 CH
        #For each Critical Hit inflicted, the final damage is increased by 1% for 3 turns. Can be stacked 10 times.
        turq_dofus_new_stat_weight = objective_values.get('ch', 0) * 5   
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Turquoise Dofus').id, 
                               turq_dofus_new_stat_weight)
        
        #adding random stats to dofusteuse 75 per stat average
        #Increases one elemental characteristic per game turn: 300 to Chance, then 300 to Strength, then 300 to Agility, and then 300 to Intelligence.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Dofusteuse').id, 
                               objective_values.get('agi', 0) * 75)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Dofusteuse').id, 
                               objective_values.get('cha', 0) * 75)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Dofusteuse').id, 
                               objective_values.get('int', 0) * 75)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Dofusteuse').id, 
                               objective_values.get('str', 0) * 75)
        
        #Adding more weight to Cawwot Dofus equivalent to 12.5 MP Loss Res + 12.5 AP Loss Res
        #Gives 25 AP Parry if an AP penalty is suffered, or 25 MP Parry if an MP penalty is suffered. \nThe two effects last 1 turn and do not stack.
        cawwot_dofus_new_stat_weight = objective_values.get('apres', 0) * 12.5 + objective_values.get('mpres', 0) * 12.5
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Cawwot Dofus').id, 
                               cawwot_dofus_new_stat_weight)
        
        #Adding more weight to Vulbis Dofus equivalent to 5% damage + 10 lock
        #Increases damage inflicted by 10% for 1 turn if the bearer has suffered no damage from enemies since the last turn.\nOtherwise, gives 20 Lock.
        vulbis_dofus_new_stat_weight = objective_values.get('permedam', 0) * 5 + objective_values.get('perrandam', 0) * 5 + objective_values.get('lock', 0) * 10
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Vulbis Dofus').id, 
                               vulbis_dofus_new_stat_weight)
        
        #Adding more weight to Black-Spotted Dofus
        #If the bearer inflicts damage during their turn, they and their allies carrying the Dorigami gain 20 damage for 1 turn.\n\nIf the bearer does not inflict damage, they and their allies carrying the Domakuro gain 150% of their respective levels in shield for 1 turn.
        black_spotted_dofus_new_stat_weight = objective_values.get('dam', 0) * 10 + objective_values.get('hp', 0) * 150 * level / 200 / 2
        self.problem.add_to_of('p',
                                 self.structure.get_item_by_name('Black-Spotted Dofus').id,
                                 black_spotted_dofus_new_stat_weight)
        
        #Ebony Dofus
        #Ebony Black: When the bearer attacks in close combat during their turn, they gain 1% ranged damage for 3 turns (stackable 10 times).\nWhen they attack from long range, they gain 1% close-combat damage for 3 turns (stackable 10 times).\nTriggering both effects during the turn allows the next attack to apply a 16 poison in its element for 2 turns (stackable 2 times, once every 2 turns).
        ebony_dofus_new_stat_weight = objective_values.get('permedam', 0) * 5 + objective_values.get('perrandam', 0) * 5 + objective_values.get('pow', 0) * 16 * level / 200
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Ebony Dofus').id, 
                               ebony_dofus_new_stat_weight)
        
        #Adding more weight to Ivory Dofus equivalent to 10% res distance and melee
        #The bearer reduces damage from one out of five attacks by 50%. The reduction is lost if this one is sacrificed.
        ivory_dofus_new_stat_weight = objective_values.get('respermee', 0) * 10 + objective_values.get('resperran', 0) * 10
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name('Ivory Dofus').id,
                                ivory_dofus_new_stat_weight)
        
        #Adding more weight to Ochre Dofus equivalent to 0.2 AP + 16 Dodge
        #Gives 1 AP for 1 turn if the bearer has suffered no damage from enemies since the last turn.\nOtherwise, gives 20 Dodge.
        ochre_dofus_new_stat_weight = objective_values.get('ap', 0) * 0.2 + objective_values.get('dodge', 0) * 16
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Ochre Dofus').id, 
                               ochre_dofus_new_stat_weight)
        
        #Cloudy Dofus
        #On odd turns, the bearer gains 20% final damage but loses 10% final healing.\nOn even turns, the bearer gains 20% final healing but loses 10% final damage.
        cloudy_dofus_new_stat_weight = objective_values.get('permedam', 0) * 5 + objective_values.get('perrandam', 0) * 5 + objective_values.get('heals', 0) * 5
        self.problem.add_to_of('p',
                                 self.structure.get_item_by_name('Cloudy Dofus').id,
                                 cloudy_dofus_new_stat_weight)
        
        #TODO: find better way to add weight to Watchers Dofus
        #Adding more weight to Watchers Dofus equivalent to 10 heals
        #At the end of the turn, returns 7% HP to aligned allies. 
        watchers_dofus_new_stat_weight = (objective_values.get('heals', 0) * 10 + 2500) * level / 200.0
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Watchers Dofus').id, 
                               watchers_dofus_new_stat_weight)
        
        #Adding more weight to Dokoko
        #Every 3 turns starting on turn 3, returns 10% of their maximum health points.
        dokoko_new_stat_weight = objective_values.get('hp', 0) * (4500.0 * 10 / 100) * (1/3) * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name('Dokoko').id,
                                dokoko_new_stat_weight)
        
        #Abyssal Dofus
        #At the start of each turn, if there are no enemies in close combat, gives 1 MP. Otherwise, gives 1 AP.
        abyssal_dofus_new_stat_weight = objective_values.get('ap', 0) * 2.5 + objective_values.get('mp', 0) * 2.5
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Abyssal Dofus').id, 
                               abyssal_dofus_new_stat_weight)
        
        #Adding more weight to Lavasmith Dofus
        #Applies 100% of level as shield points to its bearer, 1 time max per turn for pushback damage and 1 time for each type of movement: \n- pushback damage\n- pushback / attraction\n- place switching / teleportation / Eliotrope portal\n- carried by a Pandawa\n\nThe effect can only be triggered by enemies.
        lavasmith_dofus_new_stat_weight = objective_values.get('hp', 0) * 100 * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name('Lavasmith Dofus').id,
                                lavasmith_dofus_new_stat_weight)
        
        #Adding more weight to Silver Dofus equivalent to some HP
        #As soon as the bearer falls below 20% of their health points, the Dofus's effect is triggered.\nAt the start of their next turn: heals 20% HP (once per fight).
        #Formula: expected life at lvl 200: 4500 - get 20% of that. 
        #Multiply by 0.2, since you wont get the bonus too often
        #Correct for level
        silver_dofus_new_stat_weight = objective_values.get('hp', 0) * (4500.0 * 20 / 100) * 0.2 * level / 200
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Silver Dofus').id, 
                               silver_dofus_new_stat_weight)
        
        #Adding more weight to Sparkling Silver Dofus equivalent to some HP
        #As soon as the bearer falls below 20% of their health points, the Dofus's effect is triggered.\nAt the start of their next turn: heals 30% HP and gives 20% final damage for 1 turn (once per fight).
        
        #Formula: expected life at lvl 200: 4500 - get 40% of that. 
        # Add 30% power to simulate final damage
        # Multiply by 0.2, since you wont get the bonus too often
        # Correct for level
        sparkling_silver_dofus_new_stat_weight_hp = objective_values.get('hp', 0) * (4500.0 * 30 / 100) * 0.2 * level / 200
        sparkling_silver_dofus_new_stat_weight_pow = objective_values.get('respermee', 0) * 20 * 0.2 + objective_values.get('resperran', 0) * 20 * 0.2
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Sparkling Silver Dofus').id, 
                               sparkling_silver_dofus_new_stat_weight_hp)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Sparkling Silver Dofus').id, 
                               sparkling_silver_dofus_new_stat_weight_pow)
        
        #TODO: find better way to add weight to Crocobur
        #Adding more weight to Crocobur equivalent to 100 HP + 140 HP * share of melee attacks
        #At the start of each turn, the bearer inflicts 15 damage on themself in their best attack element to inflict the same amount of health-steal damage on adjacent entities at the end of the bearer's turn. Also heals attackers by 7% of damage inflicted on enemies hit for 2 turns (stackable 1 time).
        melee_weight = max(objective_values.get('permedam', 0), 0)
        ranged_weight = max(objective_values.get('perrandam', 0), 0)
        melee_share = melee_weight / (melee_weight + ranged_weight) if melee_weight + ranged_weight else 0
        crocobur_self_heal = 0.07 * 10 * level * melee_share
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Crocobur 3").id, 
                               objective_values.get('hp', 0) * (level / 2 + crocobur_self_heal) + objective_values.get('perrandam', 0) * level / 200)
        
        #Buhorado Feather
        #When the bearer lands a critical hit, they gain 10 Pushback Damage for 3 turns.
        buhorado_feather_new_stat_weight = objective_values.get('pshdam', 0) * 50 * objective_values.get('ch', 0) / 100
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Buhorado Feather").id, 
                               buhorado_feather_new_stat_weight)
        
        #Adding more weight to Fallanster's Rectitude equivalent to 2% HP
        #If the bearer ends their turn with a line of sight to at least one opponent, they earn a 10% damage suffered reduction for 1 turn as long as they haven't been pushed, attracted, carried, teleported or transposed.
        fallanster_new_stat_weight = objective_values.get('respermee', 0) * 8 + objective_values.get('resperran', 0) * 8
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Fallanster's Rectitude").id, 
                               fallanster_new_stat_weight)
        
        #Adding more weight to Death-Defying equivalent to 2.5% res distance and melee
        #Damage suffered by the bearer is increased by 15% whenever they have more than 50% HP, but damage suffered is reduced by 20% whenever they have less than 50% HP.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Death-Defying").id, 
                               objective_values.get('respermee', 0) * 2.5 + objective_values.get('resperran', 0) * 2.5)
        
        #Adding more weight to Bram Worldbeard's Crown equivalent to 5% final damage
        #When the bearer performs or suffers an attempted AP or MP removal, they gain 2% final damage for 2 turns (stackable 5 times).
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Bram Worldbeard's Crown").id, 
                               objective_values.get('permedam', 0) * 5 + objective_values.get('perrandam', 0) * 5)
        
        #Adding more weight to Ganymede's Diadem equivalent to 1 AP
        #The bearer gains 2 AP on even turns and loses 1 AP on odd turns.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Ganymede's Diadem").id, 
                               objective_values.get('ap', 0))
        
        #Adding more weight to Rykke Errel's Bravery equivalent to 400 hp and -10% ranged damage
        #For each distance attack suffered, the bearer gains shield and loses ranged damage for 1 turn; stackable up to 5 times maximum. The damage penalty and shield values vary according to the distance between the bearer and their attacker.
        #Will consider 3 distance attacks each turn
        distance_attacks = 3
        rikke_new_stat_weight = objective_values.get('hp', 0) * 200 * distance_attacks - objective_values.get('perrandam', 0) * 5 * distance_attacks
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Rykke Errel's Bravery").id, 
                               rikke_new_stat_weight)
        
        #Adding more weight to Jahash Jurgen's Nobility equivalent to 1.5% resists (1-2 hits on each element)
        #When the bearer suffers damage in an element, they gain 3% resistance in that element for 2 turns, stackable 5 times.
        resists_to_consider = 1.5
        jahash_new_stat_weight = (objective_values.get('neutresper', 0) * resists_to_consider
                                  + objective_values.get('airresper', 0) * resists_to_consider
                                  + objective_values.get('earthresper', 0) * resists_to_consider
                                  + objective_values.get('fireresper', 0) * resists_to_consider
                                  + objective_values.get('waterresper', 0) * resists_to_consider)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Jahash Jurgen's Nobility").id, 
                               jahash_new_stat_weight)
        
        #Adding more weight to Thousand-League Boots equivalent to 1 MP
        #The bearer gains 2 MP on odd turns and loses 1 MP on even turns.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Thousand-League Boots').id, 
                               objective_values.get('mp', 0))
        
        #Adding more weight to Kicked Ass Boots equivalent to 30 Dodge and 50 Pushback Damage
        #At the start of each turn, the bearer pushes entities in close combat back 2 cells.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Kicked Ass Boots").id, 
                               objective_values.get('dodge', 0) * 30 + objective_values.get('pshdam', 0) * 50)
        
        #Adding more weight to Dodge's Audacity equivalent to 0.375 MP, 7.5% critical hits, 10 dodge and 10 pushback damage
        #At the start of each turn, the bearer teleports or switches places to a random adjacent cell and gains 1 MP and 10% Critical, or is not moved and gains 40 Dodge and Pushback Damage, for 1 turn.
        dodge_moved_share = 0.75
        dodge_audacity_new_stat_weight = (dodge_moved_share * (objective_values.get('mp', 0) * 0.5 + objective_values.get('ch', 0) * 10)
                                          + (1 - dodge_moved_share) * (objective_values.get('dodge', 0) + objective_values.get('pshdam', 0)) * 40)
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Dodge's Audacity").id, 
                               dodge_audacity_new_stat_weight)
        
        #Adding more weight to Lady Jhessica's Courage equivalent to 25 Lock
        #At end of their turn, the bearer removes 100 Dodge from adjacent enemies for 1 turn.
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name("Lady Jhessica's Courage").id, 
                               objective_values.get('lock', 0) * 50)
        
        #Adding more weight to Cocoa Dofus
        #Each ranged attack suffered while you are in close combat with an enemy grants a chocolate mark.\n\nThese marks are consumed at the end of your turn; each one gives 25% of your level in shield for 1 turn.
        cocoa_dofus_new_stat_weight = objective_values.get('hp', 0) * 50 * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Cocoa Dofus 2").id,
                                cocoa_dofus_new_stat_weight)
        
        #Adding more weight to Prytekt
        #The bearer gains 550% of their level in shield points on the first turn, 200% on the second turn and 100% on the third.
        prytekt_new_stat_weight = objective_values.get('hp', 0) * ((0.7*550+0.85*200+100)/4) * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prytekt-O-Mat").id,
                                prytekt_new_stat_weight)
        #Shiny Prytekt
        #The bearer gains 150% of their level in shield points on the first turn, 450% on the second turn and 150% on the third.
        shiny_prytekt_new_stat_weight = objective_values.get('hp', 0) * ((0.7*150+0.85*450+150)/4) * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Shiny Prytekt").id,
                                shiny_prytekt_new_stat_weight)

        #Iridescent Prytekt
        #The bearer gains 100% of their level in shield points on the first turn, 200% on the second turn and 350% on the third.
        iridescent_prytekt_new_stat_weight = objective_values.get('hp', 0) * ((0.7*100+0.85*200+350)/4) * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Iridescent Prytekt").id,
                                iridescent_prytekt_new_stat_weight)

        #Pryssure
        #The bearer gains 1 AP for 3 turns but inflicts -10% damage.
        pryssure_new_stat_weight = objective_values.get('ap', 0) * 0.75 - objective_values.get('permedam', 0) * 7.5 - objective_values.get('perrandam', 0) * 7.5     
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Pryssure-O-Mat").id,
                                pryssure_new_stat_weight)

        #Shiny Pryssure
        #The bearer gains 2 AP for 2 turns but inflicts -35% damage.
        shiny_pryssure_new_stat_weight = objective_values.get('ap', 0) * 1 - objective_values.get('permedam', 0) * 17.5 - objective_values.get('perrandam', 0) * 17.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Shiny Pryssure").id,
                                shiny_pryssure_new_stat_weight)


        #Iridescent Pryssure
        #The bearer gains 4 AP for 1 turn but inflicts -50% damage.
        iridescent_pryssure_new_stat_weight = objective_values.get('ap', 0) * 1 - objective_values.get('permedam', 0) * 12.5 - objective_values.get('perrandam', 0) * 12.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Iridescent Pryssure").id,
                                iridescent_pryssure_new_stat_weight)

        #Surpryz
        #The bearer gains 100% Critical on the first turn, 35% on the second turn and 15% on the third turn.
        surpryz_new_stat_weight = objective_values.get('ch', 0) * 20
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Surpryz").id,
                                surpryz_new_stat_weight)

        #Prynyang
        #The bearer sacrifices 10% resistance to gain 10% final damage on the first turn, then gains 3% final damage and resistance on the second turn, and sacrifices 10% final damage to gain 10% resistance on the third turn.
        prynyang_new_stat_weight = (objective_values.get('permedam', 0) * 5 + objective_values.get('perrandam', 0) * 5 + 
                                    objective_values.get('respermee', 0) * 4 + objective_values.get('resperran', 0) * 4)
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prynyang").id,
                                prynyang_new_stat_weight)

        #Prycapture
        #The bearer gains 1 MP (2 turns) per enemy more than 15 cells away.
        prycapture_new_stat_weight = objective_values.get('mp', 0) * 0.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prycapture").id,
                                prycapture_new_stat_weight)

        #Prygenerate
        #Heals 15% of enemy damage suffered until the end of the third turn.
        prygenerate_new_stat_weight = objective_values.get('hp', 0) * 0.15 * 3 * level
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prygenerate").id,
                                prygenerate_new_stat_weight)

        #Prysipitate
        #The bearer gains +2 AP for their first round.
        prysipitate_new_stat_weight = objective_values.get('ap', 0) * 0.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prysipitate-O-Mat").id,
                                prysipitate_new_stat_weight)

        #Shiny Prysipitate
        #The bearer gains +3 AP for their first round but also loses 2 MP.
        shiny_prysipitate_new_stat_weight = objective_values.get('ap', 0) * 0.75 - objective_values.get('mp', 0) * 0.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Shiny Prysipitate").id,
                                shiny_prysipitate_new_stat_weight)

        #Iridescent Prysipitate
        #The bearer gains +4 AP for their first round but also loses 4 MP.
        iridescent_prysipitate_new_stat_weight = objective_values.get('ap', 0) * 1 - objective_values.get('mp', 0) * 1
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Iridescent Prysipitate").id,
                                iridescent_prysipitate_new_stat_weight)

        #Spryritual
        #The bearer gains 250 AP Parry on the first turn, then 50 AP Parry on the second turn.
        spryritual_new_stat_weight = objective_values.get('apres', 0) * 100
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Spryritual").id,
                                spryritual_new_stat_weight)

        #Prysical
        #The bearer gains 250 MP Parry on the first turn, then 50 MP Parry on the second turn.
        prysical_new_stat_weight = objective_values.get('mpres', 0) * 100
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prysical").id,
                                prysical_new_stat_weight)

        #Caraprys
        #At the end of their first turn, the bearer reduces damage by 5% (3 turns) for each enemy (excluding summons) in their line of sight.
        caraprys_new_stat_weight = objective_values.get('respermee', 0) * 7.5 + objective_values.get('resperran', 0) * 7.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Caraprys").id,
                                caraprys_new_stat_weight)

        #TODO: find better way to add weight to Disaprys
        #Disaprys
        #The bearer becomes invisible (1 turn) at the start of their first round.
        disaprys_new_stat_weight = objective_values.get('hp', 0) * 0.5 * level
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Disaprys").id,
                                disaprys_new_stat_weight)

        #TODO: find better way to add weight to Prywitchment
        #Prywitchment
        #Reduces the duration of active effects on the bearer by 4 at the start of their first round.
        prywitchment_new_stat_weight = objective_values.get('hp', 0) * 0.5 * level
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prywitchment").id,
                                prywitchment_new_stat_weight)

        #Pryshield
        #The bearer gains 200% of their level in shield (infinite) for each opponent (excluding summons) that plays before them.
        pryshield_new_stat_weight = objective_values.get('hp', 0) * 2 * level * 1.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Pryshield").id,
                                pryshield_new_stat_weight)

        #Pryximity
        #The bearer gains 2% close-combat damage for 3 turns for each enemy fighter within 3 cells or less of the bearer at the start of their first turn.
        pryximity_new_stat_weight = objective_values.get('permedam', 0) * 2 * 2 * 0.5
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Pryximity").id,
                                pryximity_new_stat_weight)

        #Prymune
        #The bearer reduces all types of damage suffered by 80% on the first turn.
        prymune_new_stat_weight = (objective_values.get('respermee', 0) + objective_values.get('resperran', 0)) * 80 * 0.18
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Prymune").id,
                                prymune_new_stat_weight)

        #Gravprysy
        #The bearer gains the Gravity state as long as they have not suffered any damage. If they suffer damage, the duration of the state changes to 1 turn.
        gravprysy_new_stat_weight = objective_values.get('dodge', 0) * 50 + objective_values.get('lock', 0) * 50
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Gravprysy").id,
                                gravprysy_new_stat_weight)

        #War's Halbaxe
        #If the bearer is in close contact with an enemy at the start of their turn, they gain 20 MP Reduction for 1 turn; if not, they gain 30 Lock. When the bearer kills an opponent (excluding summons) with direct damage, they gain 1 MP until the end of the fight, stackable max. 3 times.
        wars_halbaxe_new_stat_weight = objective_values.get('mpres', 0) * 10 + objective_values.get('lock', 0) * 15 + objective_values.get('mp', 0) * 0.25
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("War's Halbaxe").id,
                                wars_halbaxe_new_stat_weight)

        #TODO: find better way to add weight to Corruption Pestilence
        #Corruption Pestilence
        #When the caster returns to 100% HP via healing or a health steal, they apply a start-of-turn poison in their best element on entities two cells away or less. The poison lasts 2 turns, cannot be unbewitched, and can be stacked a maximum of 1 time.
        corruption_pestilence_new_stat_weight = objective_values.get('permedam', 0) * 2 + objective_values.get('perrandam', 0) * 2
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Corruption Pestilence").id,
                                corruption_pestilence_new_stat_weight)

        #TODO: find better way to add weight to Servitude's Embrace
        #Servitude's Embrace
        #At the end of each turn, the bearer attracts entities in a 3-cell cross around themself by 2 cells. If the bearer has no entities next to them at the end of their turn, they enter the Unmovable state until the start of their next turn. The state is removed if they suffer damage.
        servitudes_embrace_new_stat_weight = objective_values.get('dodge', 0) * 20 + objective_values.get('lock', 0) * 20
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Servitude's Embrace").id,
                                servitudes_embrace_new_stat_weight)

        #Misery's Flail-Scale
        #When the bearer suffers an AP, MP or Range reduction, the damage they suffer is reduced by 4% for 2 turns. Damage suffered by the attacker is increased by 4% for 2 turns. Stackable max. 3 times.
        miserys_flail_scale_new_stat_weight = objective_values.get('respermee', 0) * 4 + objective_values.get('resperran', 0) * 4
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Misery's Flail-Scale").id,
                                miserys_flail_scale_new_stat_weight)
        
        #Adding more weight to Domakuro equivalent to dmg * 10 (includes summon buff)
        #Starting on turn 5, the bearer and their summons gain up to 64 Damage until the end of the fight.\nThis bonus is reduced each time the bearer inflicts damage on an enemy during their turn for each of the first 4 turns of the fight:\nNo attacks: 16 Damage\n1 attack: 8 Damage\n2 attacks or more: 0 Damage
        domakuro_dofus_new_stat_weight = (objective_values.get('neutdam', 0) + 
                                          objective_values.get('earthdam', 0) + 
                                          objective_values.get('firedam', 0) + 
                                          objective_values.get('airdam', 0) + 
                                          objective_values.get('waterdam', 0)) * 8
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Domakuro').id, 
                               domakuro_dofus_new_stat_weight)
        #Adding more weight to Dorigami equivalent to 20 (avg vit weight) + lvl * 1.25
        #Applies 100% of level as Shield at the start of each turn for the first 5 turns. \nDuring each of these 5 turns, if the caster kills a summons, the caster gains 100% of their level as shield for 2 turns (max. 4 times), and 300% (max. 2 times) for a monster or player.\nShields are only obtained during the caster's turn.
        dorigami_dofus_new_stat_weight = 20 * level * 1.25
        self.problem.add_to_of('p', 
                               self.structure.get_item_by_name('Dorigami').id, 
                               dorigami_dofus_new_stat_weight)
        
        #Nightmare Dofus
        #Bontarian Shield: When the bearer is unbewitched or debuffed, the bearer gains 100% of their level as shield for 1 turn.\nBrakmarian Power: Whenever the bearer inflicts or suffers pushback damage, the bearer gains 100 Power for 1 turn.\nNightmare Eye: If the bearer triggers Bontarian Shield and Brakmarian Power in the same turn, the damage they inflict and suffer increases by 10% for 1 turn.\nThe effects can only be triggered once per turn.
        nightmare_dofus_new_stat_weight = objective_values.get('hp', 0) * level * 0.5 + objective_values.get('pow', 0) * 40 + objective_values.get('permedam', 0) * 4 + objective_values.get('perrandam', 0) * 4
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Nightmare Dofus").id,
                                nightmare_dofus_new_stat_weight)

        #Sylvan Dofus
        #For each MP used, the bearer gains 8 Power for 2 turns, stackable 20 times. If the bearer does not use any MP, they are healed for 10% of their HP at the end of their turn.
        sylvan_dofus_new_stat_weight = objective_values.get('pow', 0) * 50 + objective_values.get('hp', 0) * (4500.0 * 10 / 100) * 0.2 * level / 200
        self.problem.add_to_of('p',
                                self.structure.get_item_by_name("Sylvan Dofus 2").id,
                                sylvan_dofus_new_stat_weight)

    def write_objective_function(self, objective_values, level, item_terms=None):
        self.problem.init_objective_function()
        truncated = getattr(self, '_truncated_stats', None) or {}

        for stat, value in objective_values.items():
            if stat not in NON_STAT_WEIGHT_KEYS:
                stat_obj = self.structure.get_stat_by_key(stat)
                if stat_obj and stat_obj.id in truncated and value > 0:
                    self.problem.add_to_of(TRUNCATED_PREFIX, stat_obj.id, value)
                elif stat_obj:
                    self.problem.add_to_of('stat', stat_obj.id, value)
                else:
                    logger.warning('Could not find stat %s', stat)
        
        self.add_weird_item_weights_to_objective_funcion(objective_values, level)
        for item_id, term in sorted((item_terms or {}).items()):
            self.problem.add_to_of('p', item_id, term)

        for (category, key), value in sorted((getattr(self, '_modifier_terms', None)
                                              or {}).items()):
            self.problem.add_to_of(category, key, value)

        for (category, key), value in sorted((getattr(self, '_crit_hinge_terms', None)
                                              or {}).items()):
            self.problem.add_to_of(category, key, value)

        for (category, key), value in sorted((getattr(self, '_range_hinge_terms', None)
                                              or {}).items()):
            self.problem.add_to_of(category, key, value)

        self.problem.finish_objective_function()
        shortfalls = getattr(self, '_shortfall_objective', None)
        if shortfalls:
            self.problem.pulp_lp.setObjective(
                -pulp.lpSum(weight * variable for _name, variable, _asked, weight in shortfalls))

    _AP_TIER_BIG_M = 100

    def modify_spell_modifier_terms(self, modifier_values, modifier_overlaps=None):
        """modifier_values is {item id: {AP: value}}: a piece earns its value at the AP the set
        reaches. modifier_overlaps is {(item id, item id): {AP: value}}, added when both are."""
        lp = self.problem.pulp_lp
        for name in getattr(self, '_modifier_constraints', ()):
            constraint = lp.constraints.pop(name, None)
            if constraint is not None:
                lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                          if c is not constraint]
        stale = set(getattr(self, '_modifier_variables', ()))
        if stale:
            # PuLP keeps every variable it has seen, even once out of every constraint
            lp._variables = [v for v in lp._variables if v.name not in stale]
            lp._variable_ids = {key: v for key, v in lp._variable_ids.items()
                                if v.name not in stale}
            for name in stale:
                self.problem.pulp_vars.pop(name, None)
        self._modifier_constraints = []
        self._modifier_variables = []
        self._modifier_terms = {}

        present = {item.id for item in self.items_list}
        values = {(item_id, int(ap)): value
                  for item_id, per_ap in (modifier_values or {}).items() if item_id in present
                  for ap, value in per_ap.items() if value > 0}
        if not values:
            return
        ap_total = self.problem.pulp_vars['stat_%s' % self.structure.get_stat_by_key('ap').id]
        big_m = self._AP_TIER_BIG_M

        # Binary, not continuous: CBC 2.10 stops short of the optimum with continuous ones here
        def variable(name):
            created = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
            self.problem.pulp_vars[name] = created
            self._modifier_variables.append(name)
            return created

        def constraint(name, expression):
            lp.addConstraint(expression, name)
            self._modifier_constraints.append(name)

        tiers = {}
        for ap in sorted({ap for _item_id, ap in values}):
            tier = tiers[ap] = variable('modap_%d' % ap)
            constraint('modifier_ap_%d_at_most' % ap, ap_total + big_m * tier <= ap + big_m)
            constraint('modifier_ap_%d_at_least' % ap, ap_total - big_m * tier >= ap - big_m)
        constraint('modifier_ap_one_total', pulp.lpSum(tiers.values()) <= 1)
        picks = {}
        for (item_id, ap), value in sorted(values.items()):
            key = '%d_%d' % (item_id, ap)
            pick = picks[(item_id, ap)] = variable('modpick_' + key)
            worn = self.problem.pulp_vars['p_%d' % item_id]
            constraint('modifier_%s_worn' % key, pick <= worn)
            constraint('modifier_%s_at_ap' % key, pick <= tiers[ap])
            self._modifier_terms[('modpick', key)] = value
        for (first, second), per_ap in sorted((modifier_overlaps or {}).items()):
            for ap, value in sorted(per_ap.items()):
                ap = int(ap)
                if value >= 0 or (first, ap) not in picks or (second, ap) not in picks:
                    continue
                key = '%d_%d_%d' % (first, second, ap)
                both = variable('modboth_' + key)
                constraint('modifier_%s_both' % key,
                           picks[(first, ap)] + picks[(second, ap)] - both <= 1)
                self._modifier_terms[('modboth', key)] = value
    
    def modify_crit_hinges(self, hinges):
        """hinges is ((breakpoint, drop), ...): a crit point above a breakpoint is paid drop less."""
        lp = self.problem.pulp_lp
        for name in getattr(self, '_crit_hinge_constraints', ()):
            constraint = lp.constraints.pop(name, None)
            if constraint is not None:
                lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                          if c is not constraint]
        stale = set(getattr(self, '_crit_hinge_variables', ()))
        if stale:
            lp._variables = [v for v in lp._variables if v.name not in stale]
            lp._variable_ids = {key: v for key, v in lp._variable_ids.items()
                                if v.name not in stale}
            for name in stale:
                self.problem.pulp_vars.pop(name, None)
        self._crit_hinge_constraints = []
        self._crit_hinge_variables = []
        self._crit_hinge_terms = {}

        if not hinges:
            return
        if any(drop < 0 for _breakpoint, drop in hinges):
            raise ValueError('the crit slopes must not rise')
        crit = self._scored_stat_variable(self.structure.get_stat_by_key('ch').id)
        for number, (breakpoint, drop) in enumerate(hinges):
            name = 'crithinge_%d' % number
            over = pulp.LpVariable(name, 0)
            self.problem.pulp_vars[name] = over
            self._crit_hinge_variables.append(name)
            constraint_name = 'crit_hinge_%d' % number
            lp.addConstraint(over - crit >= -breakpoint, constraint_name)
            self._crit_hinge_constraints.append(constraint_name)
            self._crit_hinge_terms[('crithinge', number)] = -drop

    def modify_range_hinges(self, hinges):
        """hinges is ((total range, value), ...): a set whose range reaches a total earns its value."""
        self._drop_rune_entries((), getattr(self, '_range_hinge_constraints', ()),
                                getattr(self, '_range_hinge_variables', ()))
        self._range_hinge_constraints = []
        self._range_hinge_variables = []
        self._range_hinge_terms = {}

        if not hinges:
            return
        if any(value < 0 for _total, value in hinges):
            raise ValueError('a range hinge must not cost')
        lp = self.problem.pulp_lp
        reached_range = self.problem.pulp_vars['stat_%s' % self.structure.get_stat_by_key('range').id]
        big_m = self._AP_TIER_BIG_M
        for number, (total, value) in enumerate(hinges):
            name = 'rangehinge_%d' % number
            reached = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
            self.problem.pulp_vars[name] = reached
            self._range_hinge_variables.append(name)
            constraint_name = 'range_hinge_%d' % number
            lp.addConstraint(reached_range - (total + big_m) * reached >= -big_m, constraint_name)
            self._range_hinge_constraints.append(constraint_name)
            self._range_hinge_terms[('rangehinge', number)] = value

    def _drop_rune_entries(self, terms, constraints, variables):
        """Takes these row terms, named rows and columns out of the LP."""
        lp = self.problem.pulp_lp
        for restriction, variable in terms:
            restriction.expr.pop(variable, None)
        removed = set()
        for name in constraints:
            constraint = lp.constraints.pop(name, None)
            if constraint is not None:
                removed.add(id(constraint))
        if removed:
            lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                      if id(c) not in removed]
        stale = set(variables)
        if stale:
            lp._variables = [v for v in lp._variables if v.name not in stale]
            lp._variable_ids = {key: v for key, v in lp._variable_ids.items()
                                if v.name not in stale}
            for name in stale:
                self.problem.pulp_vars.pop(name, None)

    def _forget_dracorune_terms(self):
        self._drop_rune_entries(getattr(self, '_dracorune_terms', ()),
                                getattr(self, '_dracorune_constraints', ()),
                                getattr(self, '_dracorune_variables', ()))
        self._dracorune_terms = []
        self._dracorune_constraints = []
        self._dracorune_variables = []
        self._dracorune_forced = {}
        self.dracorune_columns = {}

    def _forget_transcendence_terms(self):
        self._drop_rune_entries(getattr(self, '_transcendence_terms', ()),
                                getattr(self, '_transcendence_constraints', ()),
                                getattr(self, '_transcendence_variables', ()))
        self._transcendence_terms = []
        self._transcendence_constraints = []
        self._transcendence_variables = []
        self._transcendence_forced = {}
        self.transcendence_columns = {}
        self.transcendence_classes = {}

    def _locked_equips(self, model_input):
        return ((getattr(self, 'input', None) or {}).get('locked_equips')
                or model_input.locked_equips or {})

    def _forced_transcendences(self, model_input, pool, candidates, by_stat):
        """{item id: rune} the locked pieces already carry, the entries that no longer fit or that a locked Dracorune blocks being left out."""
        locks = (model_input.options or {}).get(TRANSCENDENCE_LOCKS)
        if not locks or not isinstance(locks, dict):
            return {}
        locked = self._locked_equips(model_input)
        runes = {rune['id']: rune for group in by_stat.values() for rune in group}
        kinds = {}
        for item_id, key in getattr(self, '_dracorune_forced', None) or {}:
            kinds.setdefault(item_id, set()).add(dracorune_kind(key))
        forced = {}
        for slot, rune_id in sorted(locks.items(), key=repr):
            item_id = locked.get(slot)
            rune = runes.get(rune_id) if isinstance(rune_id, int) else None
            if (rune is None or item_id not in pool or item_id in forced
                    or not rune_fits(rune, candidates[item_id].get(rune['stat_key']))
                    or not all(rune_allowed_on(kind, rune['stat_key'])
                               for kind in kinds.get(item_id, ()))):
                continue
            forced[item_id] = rune
        return forced

    def _forced_dracorunes(self, model_input, pool):
        """{(item id, variant key): copies} the locked pieces already carry, the entries that no longer fit being left out."""
        locks = (model_input.options or {}).get(DRACORUNE_LOCKS)
        if not locks or not isinstance(locks, dict):
            return {}
        locked = ((getattr(self, 'input', None) or {}).get('locked_equips')
                  or model_input.locked_equips or {})
        forced = {}
        taken = {}
        for slot, key in sorted(locks.items(), key=repr):
            item_id = locked.get(slot)
            variants = pool.get(item_id) if isinstance(item_id, int) else None
            worn = self.problem.pulp_vars.get('x_%s' % str(item_id).replace('-', '_'))
            if (not variants or worn is None or not isinstance(key, str)
                    or not any(variant.key == key for variant in variants)
                    or taken.get(item_id, 0) >= (worn.upBound or 0)):
                continue
            taken[item_id] = taken.get(item_id, 0) + 1
            forced[(item_id, key)] = forced.get((item_id, key), 0) + 1
        return forced

    def _could_be_worn(self, item):
        level = self.restrictions.level_constraints.get(item.id)
        forbidden = self.restrictions.forbidden_items_constraints.get(item.id)
        if level is None or forbidden is None:
            return False
        if -level.constant <= 0 or -forbidden.constant <= 0:
            return False
        slots = self.restrictions.type_constraints.get(
            self.structure.get_type_name_by_id(item.type))
        return slots is None or -slots.constant > 0

    def dracorune_context(self, model_input, items):
        """The pruning context of a setup: weights, G, L and C by stat id, for these candidates."""
        structure = self.structure
        version = getattr(structure, 'game_version', 'dofus3')
        weights = {}
        for key, value in (model_input.objective_values or {}).items():
            if key in NON_STAT_WEIGHT_KEYS or not value:
                continue
            stat = structure.get_stat_by_key(key)
            if stat is not None:
                weights[stat.id] = weights.get(stat.id, 0) + value

        def ids(names):
            return {stat.id for stat in map(structure.get_stat_by_name, names)
                    if stat is not None}

        minimum_stats = model_input.minimum_stats or {}
        dependencies = _minimum_dependencies(version)
        lower, upper = (set(bound) for bound in dracorune_terms.condition_bounds(items))
        for stat in self.stats_list:
            if _is_number(minimum_stats.get(stat.name)):
                lower.add(stat.id)
                lower |= ids(dependencies.get(stat.name, [[], []])[0])
        advanced = minimum_stats.get('adv_mins') or {}
        for entry in structure.get_adv_mins():
            if _is_number(advanced.get(entry['name'])):
                lower |= ids(entry['stats'])
        if minimum_stats.get(EFFECTIVE_HP_MINIMUM):
            lower |= ids(name for _coefficient, name in _effective_hp_terms(1))
        capped_by_the_build = set()
        for name, entry in (getattr(model_input, 'maximum_stats', None) or {}).items():
            names = [name] + list(dependencies.get(name, [[], []])[0])
            if entry and entry[1] == MAXIMUM_TRUNCATE:
                capped_by_the_build |= ids([name])
            upper |= ids(names)
        upper |= dracorune_terms.set_cap_stats(self.sets_list)
        upper |= dracorune_terms.item_cap_stats(self.items_list)
        both = set()
        if getattr(self, '_modifier_terms', None):
            both.add(structure.get_stat_by_key('ap').id)
        if getattr(self, '_crit_hinge_terms', None):
            both.add(structure.get_stat_by_key('ch').id)
        if getattr(self, '_range_hinge_terms', None):
            both.add(structure.get_stat_by_key('range').id)
        capped = {stat.id for stat in self.stats_list if stat.name in self.stat_maximum}
        capped |= capped_by_the_build
        return dracorune_terms.build_context(weights, lower | both, upper | both, capped)

    def _rebuild_rune_terms(self, count, model_input, for_minimums=False):
        """Forgets both rune kinds, then adds up to count Dracorunes and the transcendence runes model_input allows."""
        self._forget_exo_placement_terms()
        self._forget_transcendence_terms()
        self._forget_dracorune_terms()
        self._dracorune_setup = (count, model_input, for_minimums)
        self._add_dracorune_terms(count, model_input, for_minimums)
        self._add_transcendence_terms(model_input)
        self._add_exo_placement_terms(model_input)
        self._place_maximum_big_m_rows()

    def _add_dracorune_terms(self, count, model_input, for_minimums=False):
        """Up to count worn copies take a rune: a column per kept variant on its stat rows; for_minimums also keeps what the minimums alone could use."""
        candidates = getattr(self, 'dracorune_candidates', None)
        if not count or not candidates:
            return
        wearable = [item for item in self.items_list if self._could_be_worn(item)]
        banned = banned_items(model_input.options, BANNED_DRACORUNE)
        pool = {item.id: candidates[item.id] for item in wearable
                if item.id in candidates and item.id not in banned}
        forced = self._forced_dracorunes(model_input, pool)
        count = max(count, sum(forced.values()))
        self._dracorune_setup = (count, model_input, for_minimums)
        self._dracorune_forced = forced
        context = self.dracorune_context(model_input, wearable)
        kept, _capped = dracorune_terms.prune(pool, context)
        if for_minimums:
            for_shortfall, _capped = dracorune_terms.prune(pool, context._replace(weights={}))
            for item_id, variants in for_shortfall.items():
                known = {variant.key for variant in kept.get(item_id, ())}
                kept[item_id] = list(kept.get(item_id, ())) + [
                    variant for variant in variants if variant.key not in known]
        for item_id, key in forced:
            if not any(variant.key == key for variant in kept.get(item_id, ())):
                kept[item_id] = list(kept.get(item_id, ())) + [
                    variant for variant in pool[item_id] if variant.key == key]
        if not kept:
            return
        lp = self.problem.pulp_lp
        rows = self.restrictions.stat_total_constraints
        columns = []
        for item_id in sorted(kept):
            worn = self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
            item_columns = []
            for variant in kept[item_id]:
                stats = [(self.structure.get_stat_by_id(stat_id), change)
                         for stat_id, change in variant.delta]
                if any(stat is None or stat.name not in rows for stat, _change in stats):
                    logger.warning('No stat row for dracorune %s of item %s',
                                   variant.key, item_id)
                    continue
                name = '%s_%s_%s' % (DRACORUNE_PREFIX, str(item_id).replace('-', '_'),
                                     _dracorune_slug(variant.key))
                if name in self.problem.pulp_vars:
                    logger.warning('Dracorune column %s named twice', name)
                    continue
                column = pulp.LpVariable(name, forced.get((item_id, variant.key), 0),
                                         worn.upBound, pulp.LpInteger)
                self.problem.pulp_vars[name] = column
                self._dracorune_variables.append(name)
                self.dracorune_columns[name] = (item_id, variant.key)
                for stat, change in stats:
                    rows[stat.name].expr.addterm(column, change)
                    self._dracorune_terms.append((rows[stat.name], column))
                item_columns.append(column)
            if item_columns:
                link = '%s_link_%s' % (DRACORUNE_PREFIX, str(item_id).replace('-', '_'))
                lp.addConstraint(pulp.lpSum(item_columns) - worn <= 0, link)
                self._dracorune_constraints.append(link)
                columns.extend(item_columns)
        if columns:
            lp.addConstraint(pulp.lpSum(columns) <= count, DRACORUNE_TOTAL)
            self._dracorune_constraints.append(DRACORUNE_TOTAL)

    def _add_transcendence_terms(self, model_input):
        """Up to N worn copies take a transcendence rune: a column per rune of each one-slot type or class of ring copies, their Hall rows, the exo rows and the count row."""
        candidates = getattr(self, 'transcendence_candidates', None)
        by_stat = getattr(self, 'transcendence_runes', None)
        if not candidates or not by_stat:
            return
        wearable = [item for item in self.items_list if self._could_be_worn(item)]
        banned = banned_items(model_input.options, BANNED_TRANSCENDENCE)
        pool = sorted(item.id for item in wearable if item.id in candidates and item.id not in banned)
        forced = self._forced_transcendences(model_input, set(pool), candidates, by_stat)
        self._transcendence_forced = forced
        count = max(transcendence_count(model_input.options), len(forced))
        if not count or not pool:
            return
        context = self.dracorune_context(model_input, wearable)
        upper, capped = self._transcendence_stats(context)
        upper &= set(by_stat)
        if not upper and not forced:
            return
        pinned, free_weights, bounded_weights = self._transcendence_dominance(context)
        draconized = self._dracorune_columns_by_item()
        classes = {}
        kept_runes = {}
        slots = {}
        for item_id in pool:
            kept = copy_runes(by_stat, candidates[item_id], upper, capped, pinned,
                              free_weights, item_id in draconized, bounded_weights)
            if item_id in forced and forced[item_id] not in kept:
                kept = list(kept) + [forced[item_id]]
            if kept and self._single_slot_type(item_id):
                slots.setdefault(self._type_of(item_id), []).append((item_id, kept))
                continue
            kept_stats = {rune['stat_key'] for rune in kept}
            key = (item_id in draconized, class_key(by_stat, candidates[item_id], kept_stats),
                   tuple(rune['id'] for rune in kept))
            if item_id in forced:
                key += (item_id,)
            if kept:
                classes.setdefault(key, []).append(item_id)
                kept_runes[key] = kept
        row_bound = {stat.key for stat in self.stats_list if stat.key in self._EXO_STAT_KEYS}
        rows = self.restrictions.stat_total_constraints
        every = []
        for number, key in enumerate(sorted(classes)):
            members = classes[key]
            worn = [self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
                    for item_id in members]
            bound = min(sum(variable.upBound or 0 for variable in worn), count)
            class_columns = []
            for rune in kept_runes[key]:
                stat = self.structure.get_stat_by_key(rune['stat_key'])
                if stat is None or stat.name not in rows:
                    logger.warning('No stat row for transcendence rune %s', rune['id'])
                    continue
                name = '%s_%d_%s_%d' % (TRANSCENDENCE_PREFIX, number, rune['stat_key'], rune['rank'])
                column = pulp.LpVariable(name, 0, 1 if rune['stat_key'] in row_bound else bound,
                                         pulp.LpInteger)
                self.problem.pulp_vars[name] = column
                self._transcendence_variables.append(name)
                self.transcendence_columns[name] = (number, rune['id'])
                rows[stat.name].expr.addterm(column, rune['bonus'])
                self._transcendence_terms.append((rows[stat.name], column))
                class_columns.append((column, rune))
            self._force_transcendence_columns(members, class_columns)
            if class_columns:
                self.transcendence_classes[number] = list(members)
                self._add_transcendence_class_rows(
                    number, worn, class_columns,
                    [entry for item_id in members for entry in draconized.get(item_id, ())])
                every.extend(class_columns)
        for offset, type_name in enumerate(sorted(slots)):
            slot_columns = self._add_transcendence_slot(
                len(classes) + offset, slots[type_name], draconized, rows)
            self._force_transcendence_columns([item_id for item_id, _kept in slots[type_name]],
                                              slot_columns)
            every.extend(slot_columns)
        if every:
            self._add_transcendence_global_rows(every, count, wearable)

    def _force_transcendence_columns(self, members, class_columns):
        """The column of the rune a locked member carries takes it at least once."""
        for item_id in members:
            rune = self._transcendence_forced.get(item_id)
            for column, kept in class_columns:
                if rune is not None and kept['id'] == rune['id']:
                    column.lowBound = 1

    def _type_of(self, item_id):
        return self.structure.get_type_name_by_id(self.structure.get_item_by_id(item_id).type)

    def _single_slot_type(self, item_id):
        """True when the item's type has one slot and the item one copy."""
        worn = self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
        return TYPE_NAME_TO_SLOT_NUMBER.get(self._type_of(item_id)) == 1 and worn.upBound == 1

    def _add_transcendence_slot(self, number, entries, draconized, rows):
        """A column per rune the pieces of a one-slot type keep, a row per rune for the pieces it fits, and T1 to T4 for the one worn piece."""
        members = [item_id for item_id, _kept in entries]
        worn = {item_id: self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
                for item_id in members}
        wanted = {}
        for _item_id, kept in entries:
            for rune in kept:
                wanted[rune['id']] = rune
        class_columns = []
        by_stat_columns = {}
        for rune_id in sorted(wanted):
            rune = wanted[rune_id]
            stat = self.structure.get_stat_by_key(rune['stat_key'])
            if stat is None or stat.name not in rows:
                logger.warning('No stat row for transcendence rune %s', rune['id'])
                continue
            name = '%s_%d_%s_%d' % (TRANSCENDENCE_PREFIX, number, rune['stat_key'], rune['rank'])
            column = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
            self.problem.pulp_vars[name] = column
            self._transcendence_variables.append(name)
            self.transcendence_columns[name] = (number, rune['id'])
            rows[stat.name].expr.addterm(column, rune['bonus'])
            self._transcendence_terms.append((rows[stat.name], column))
            class_columns.append((column, rune))
            by_stat_columns.setdefault(rune['stat_key'], []).append((column, rune))
        if not class_columns:
            return []
        self.transcendence_classes[number] = list(members)
        everyone = pulp.lpSum(worn.values())
        self._add_transcendence_row(
            pulp.lpSum(column for column, _rune in class_columns) - everyone <= 0,
            '%s_t1_%d' % (TRANSCENDENCE_PREFIX, number))
        lines = {item_id: self.transcendence_candidates[item_id] for item_id in members}
        for stat_key, stat_columns in sorted(by_stat_columns.items()):
            ordered = sorted(stat_columns, key=lambda pair: -pair[1]['bonus'])
            fits = {rune['id']: {item_id for item_id in members
                                 if rune_fits(rune, lines[item_id].get(stat_key))}
                    for _column, rune in ordered}
            nested = all(fits[ordered[k][1]['id']] <= fits[ordered[k + 1][1]['id']]
                         for k in range(len(ordered) - 1))
            for k, (column, rune) in enumerate(ordered):
                fitting = fits[rune['id']]
                if len(fitting) == len(members):
                    continue
                heads = [pair[0] for pair in ordered[:k + 1]] if nested else [column]
                missing = [worn[item_id] for item_id in members if item_id not in fitting]
                name = '%s_fit_%d_%s_%d' % (TRANSCENDENCE_PREFIX, number, stat_key, rune['rank'])
                if len(fitting) <= len(missing):
                    self._add_transcendence_row(
                        pulp.lpSum(heads) - pulp.lpSum(worn[item_id] for item_id in sorted(fitting)) <= 0,
                        name)
                else:
                    self._add_transcendence_row(pulp.lpSum(heads) + pulp.lpSum(missing) <= 1, name)
        taken_by_kind = [entry for item_id in members for entry in draconized.get(item_id, ())]
        for row, blocked, kinds in hall_rows():
            if blocked is None:
                continue
            runes = [column for column, rune in class_columns if rune['stat_key'] in blocked]
            taken = [column for column, kind in taken_by_kind if kind in kinds]
            if not runes or not taken:
                continue
            self._add_transcendence_row(
                pulp.lpSum(runes + taken) - everyone <= 0,
                '%s_%s_%d' % (TRANSCENDENCE_PREFIX, row.lower(), number))
        return class_columns

    def _transcendence_stats(self, context):
        """(U, L) as stat keys: the stats a rune may usefully raise, and those a bigger rune may overshoot."""
        def keys(ids):
            return {stat.key for stat in map(self.structure.get_stat_by_id, ids)
                    if stat is not None}
        raised = {stat_id for stat_id, weight in context.weights.items() if weight > 0}
        lowered = {stat_id for stat_id, weight in context.weights.items() if weight < 0}
        return keys(raised | context.lower), keys(lowered | context.upper)

    def _transcendence_dominance(self, context):
        """(pinned, free weights, bounded weights) as stat keys: the stats a minimum or condition reads, the weight of each stat nothing but its own row reads, and that of each other stat a maximum or cap bounds."""
        rows = self.restrictions.stat_total_constraints
        pinned = {stat.key for stat in map(self.structure.get_stat_by_id, context.lower)
                  if stat is not None}
        pinned |= self._floored_resist_keys()
        free = {}
        bounded = {}
        for stat_id, weight in context.weights.items():
            stat = self.structure.get_stat_by_id(stat_id)
            if stat is None or stat.name not in rows or weight <= 0:
                continue
            if dracorune_terms.classify(stat_id, context) == ('F',):
                free[stat.key] = weight
            elif stat_id not in context.lower:
                bounded[stat.key] = weight
        return pinned, free, bounded

    def _floored_resist_keys(self):
        """Keys of the % resists a capped_resist row floors at 0, whatever the minimums asked."""
        found = set()
        for adv in self.structure.get_adv_mins():
            if all(name.strip().startswith('%') and name.strip().endswith('Resist') for name in adv['stats']):
                found.update(stat.key for stat in map(self.structure.get_stat_by_name, adv['stats'])
                             if stat is not None)
        return found

    def _exo_gelano_id(self):
        """Id of Gelano (#1), whose MP line is the build's MP exo, None without it."""
        gelano = self.structure.get_item_by_name('Gelano (#1)')
        return None if gelano is None else gelano.id

    def _presence(self, item_id):
        """The p column of an item."""
        return self.problem.pulp_vars['p_%s' % str(item_id).replace('-', '_')]

    def _dracorune_columns_by_item(self):
        """{item id: [(column, kind)]} of the Dracorune columns the setup kept."""
        found = {}
        for name, (item_id, key) in getattr(self, 'dracorune_columns', {}).items():
            found.setdefault(item_id, []).append((self.problem.pulp_vars[name], dracorune_kind(key)))
        return found

    def _add_transcendence_class_rows(self, number, worn, class_columns, draconized=()):
        """T1 to T4: the runes a Dracorune kind blocks fit on the class copies that kind leaves alone."""
        for row, blocked, kinds in hall_rows():
            runes = [column for column, rune in class_columns
                     if blocked is None or rune['stat_key'] in blocked]
            taken = [column for column, kind in draconized if kind in kinds]
            if not runes or (blocked is not None and not taken):
                continue
            self._add_transcendence_row(
                pulp.lpSum(runes + taken) - pulp.lpSum(worn) <= 0,
                '%s_%s_%d' % (TRANSCENDENCE_PREFIX, row.lower(), number))

    def _add_transcendence_global_rows(self, columns, count, wearable):
        """The count row, at most one AP, MP or range from exos, the exo Gelano and runes, and a piece for each rune and counted exo."""
        self._add_transcendence_row(
            pulp.lpSum(column for column, _rune in columns) <= count, TRANSCENDENCE_TOTAL)
        exos = {stat.key: self.problem.pulp_vars['exo_%s' % stat.id]
                for stat in self.stats_list if stat.key in self._EXO_STAT_KEYS}
        for key in sorted(exos):
            on_stat = [column for column, rune in columns if rune['stat_key'] == key]
            if on_stat:
                self._add_transcendence_row(exos[key] + pulp.lpSum(on_stat) <= 1,
                                            '%s_cap_%s' % (TRANSCENDENCE_PREFIX, key))
        gelano = self._exo_gelano_id()
        on_mp = [column for column, rune in columns if rune['stat_key'] == 'mp']
        if on_mp and any(item.id == gelano for item in wearable):
            self._add_transcendence_row(self._presence(gelano) + pulp.lpSum(on_mp) <= 1,
                                        '%s_gelano' % TRANSCENDENCE_PREFIX)
        if not self._exos_placed:
            self._add_transcendence_pieces_row(columns, exos, wearable)

    def _add_transcendence_pieces_row(self, columns, exos, wearable):
        """Runes and counted exos fit on the free forgeable copies worn, a worn exo carrier holding its own exo."""
        carriers = getattr(self, '_exo_carriers', None) or {}
        overed = getattr(self, '_overed_items', None) or set()
        holding = set().union(*carriers.values()) if carriers else set()
        worn_ids = {item.id for item in wearable}
        counted = []
        held = []
        for key in sorted(exos):
            restriction = self.restrictions.exo_constraints.get(key)
            holders = [self._presence(item_id) for item_id in sorted(carriers.get(key, ()))
                       if item_id in worn_ids]
            if restriction is None or (-restriction.constant <= 0 and not holders):
                continue
            counted.append(exos[key])
            if holders:
                held.append(self._add_held_exo(key, exos[key], holders))
        if not counted:
            return
        gelano = self._exo_gelano_id()
        room = [self.problem.pulp_vars['x_%s' % str(item.id).replace('-', '_')] for item in wearable
                if forgeable_type(self.structure.get_type_name_by_id(item.type),
                                  getattr(item, 'weapon_key', None))
                and item.id not in overed and item.id not in holding and item.id != gelano]
        self._add_transcendence_row(
            pulp.lpSum([column for column, _rune in columns] + counted)
            - pulp.lpSum(held + room) <= 0,
            '%s_pieces' % TRANSCENDENCE_PREFIX)

    def _add_held_exo(self, key, exo, holders):
        """A column for the stat's exo when a worn carrier holds it, which takes no free piece."""
        name = '%s_held_%s' % (TRANSCENDENCE_PREFIX, key)
        column = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
        self.problem.pulp_vars[name] = column
        self._transcendence_variables.append(name)
        self._add_transcendence_row(column - exo <= 0, '%s_held_%s_exo' % (TRANSCENDENCE_PREFIX, key))
        self._add_transcendence_row(column - pulp.lpSum(holders) <= 0,
                                    '%s_held_%s_worn' % (TRANSCENDENCE_PREFIX, key))
        return column

    def _add_transcendence_row(self, constraint, name):
        self.problem.pulp_lp.addConstraint(constraint, name)
        self._transcendence_constraints.append(name)

    def _forget_exo_placement_terms(self):
        self._drop_rune_entries(getattr(self, '_exo_placement_terms', ()),
                                getattr(self, '_exo_placement_constraints', ()),
                                getattr(self, '_exo_placement_variables', ()))
        self._exo_placement_terms = []
        self._exo_placement_constraints = []
        self._exo_placement_variables = []
        self._exo_forced = {}
        self.exo_placement_columns = {}

    def _exo_placement_column(self, name):
        column = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
        self.problem.pulp_vars[name] = column
        self._exo_placement_variables.append(name)
        return column

    def _add_exo_placement_row(self, constraint, name):
        self.problem.pulp_lp.addConstraint(constraint, name)
        self._exo_placement_constraints.append(name)

    def _forced_exos(self, model_input):
        """{item id: stat key} of the exos the locked pieces already carry, the entries that no longer fit, that a locked rune or a worn exo of their stat already gives, being left out."""
        options = model_input.options or {}
        locks = options.get(EXO_LOCKS)
        candidates = getattr(self, 'exo_candidates', None) or {}
        if not locks or not isinstance(locks, dict) or not candidates:
            return {}
        locked = self._locked_equips(model_input)
        runes = getattr(self, '_transcendence_forced', None) or {}
        given = {rune['stat_key'] for rune in runes.values()}
        carriers = getattr(self, '_exo_carriers', None) or {}
        given |= {key for key, ids in carriers.items() if ids & set(locked.values())}
        if options.get('mp_exo') == 'gelano':
            given.add('mp')
        items = {item.id: item for item in self.items_list}
        forced = {}
        for slot, key in sorted(locks.items(), key=repr):
            item_id = locked.get(slot)
            lines = candidates.get(item_id)
            if (not isinstance(key, str) or key not in self._EXO_STAT_KEYS
                    or lines is None or lines.get(key)
                    or key in given or item_id in runes or item_id in forced
                    or item_id not in items or not self._could_be_worn(items[item_id])):
                continue
            forced[item_id] = key
            given.add(key)
        return forced

    def _exo_placement_groups(self, keys):
        """{group: [(item id, stats it may take an exo on)]} of the worn candidates: a one-slot type, or the copies of a rune class, or the other copies of a type, sharing the same stats; a locked exo's piece in a group of its own."""
        candidates = getattr(self, 'exo_candidates', None) or {}
        rune_group = {item_id: number for number, members in self.transcendence_classes.items()
                      for item_id in members}
        groups = {}
        for item in self.items_list:
            lines = candidates.get(item.id)
            if lines is None or not self._could_be_worn(item):
                continue
            stats = tuple(key for key in keys if not lines.get(key))
            if self._single_slot_type(item.id):
                group = ('type', self._type_of(item.id), rune_group.get(item.id))
            elif not stats:
                continue
            elif item.id in rune_group:
                group = ('class', rune_group[item.id], stats)
            else:
                group = ('free', self._type_of(item.id), stats)
            if item.id in self._exo_forced:
                group += ('locked', item.id)
            groups.setdefault(group, []).append((item.id, stats))
        return groups

    def _add_exo_placement_terms(self, model_input):
        """Each exo an option asks for takes a worn candidate without a line of its stat, and a piece holds one rune or one exo: a column per stat and group of pieces the exo sees alike, the rune rows of the pieces' class taking those exos too."""
        options = model_input.options or {}
        if not self._exos_placed or not getattr(self, 'exo_candidates', None):
            return
        self._exo_forced = self._forced_exos(model_input)
        keys = [key for key in sorted(self._EXO_STAT_KEYS)
                if options.get('%s_exo' % key) is True or key in self._exo_forced.values()]
        if not keys:
            return
        runes = {rune['id']: rune for group in (self.transcendence_runes or {}).values()
                 for rune in group}
        rune_columns = {}
        for name, (number, rune_id) in sorted(self.transcendence_columns.items()):
            rune_columns.setdefault(number, []).append(
                (self.problem.pulp_vars[name], runes[rune_id]['stat_key']))
        placed = {key: [] for key in keys}
        by_class = {}
        for number, (group, entries) in enumerate(sorted(self._exo_placement_groups(keys).items(),
                                                         key=repr)):
            copies = {item_id: self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
                      for item_id, _stats in entries}
            columns = []
            for key in keys:
                ids = [item_id for item_id, stats in entries if key in stats]
                if not ids:
                    continue
                name = '%s_%s_%d' % (EXO_PLACEMENT_PREFIX, key, number)
                column = self._exo_placement_column(name)
                self.exo_placement_columns[name] = (key, ids)
                if any(self._exo_forced.get(item_id) == key for item_id in ids):
                    self._force_exo_column(column, key)
                if len(ids) < len(entries):
                    self._add_exo_placement_row(
                        column - pulp.lpSum(copies[item_id] for item_id in ids) <= 0,
                        '%s_fit_%s_%d' % (EXO_PLACEMENT_PREFIX, key, number))
                columns.append(column)
                placed[key].append(column)
            if not columns:
                continue
            held = ([column for column, _stat in rune_columns.get(group[2], ())]
                    if group[0] == 'type' else [])
            self._add_exo_placement_row(
                pulp.lpSum(columns + held) - pulp.lpSum(copies.values()) <= 0,
                '%s_room_%d' % (EXO_PLACEMENT_PREFIX, number))
            if group[0] == 'class':
                by_class.setdefault(group[1], []).append((columns, entries))
        for number, class_groups in sorted(by_class.items()):
            self._add_exo_placement_class_rows(number, class_groups, rune_columns.get(number, []))
        for key in keys:
            row = self.restrictions.exo_constraints.get(key)
            if not placed[key] or row is None:
                continue
            for column in placed[key]:
                row.expr.addterm(column, -1)
                self._exo_placement_terms.append((row, column))
            self._add_exo_placement_row(pulp.lpSum(placed[key]) <= 1,
                                        '%s_once_%s' % (EXO_PLACEMENT_PREFIX, key))

    def _force_exo_column(self, column, key):
        """A locked exo is placed, counted, and no worn piece carries one of its stat beside it."""
        column.lowBound = 1
        stat_id = self.structure.get_stat_by_key(key).id
        self._add_exo_placement_row(column - self.problem.pulp_vars['exo_%s' % stat_id] <= 0,
                                    '%s_lock_%s' % (EXO_PLACEMENT_PREFIX, key))
        carriers = [self._presence(item.id) for item in self.items_list
                    if item.id in (getattr(self, '_exo_carriers', None) or {}).get(key, ())]
        if carriers:
            self._add_exo_placement_row(column + pulp.lpSum(carriers) <= 1,
                                        '%s_lock_carrier_%s' % (EXO_PLACEMENT_PREFIX, key))

    def _add_exo_placement_class_rows(self, number, class_groups, rune_columns):
        """T1 to T4 of a rune class with its exos: the runes and exos fit on the class copies, and the runes a Dracorune kind blocks with the exos of one group fit on the copies that kind leaves plus those of the group; exact as a class is ring copies, two at most, so one exo beside a blocked rune."""
        worn = pulp.lpSum(self.problem.pulp_vars['x_%s' % str(item_id).replace('-', '_')]
                          for item_id in self.transcendence_classes[number])
        exos = [column for columns, _entries in class_groups for column in columns]
        self._add_exo_placement_row(
            pulp.lpSum([column for column, _stat in rune_columns] + exos) - worn <= 0,
            '%s_t1_%d' % (EXO_PLACEMENT_PREFIX, number))
        draconized = self._dracorune_columns_by_item()
        for row, blocked, kinds in hall_rows():
            if blocked is None:
                continue
            blocked_runes = [column for column, stat in rune_columns if stat in blocked]
            taken = [column for item_id in self.transcendence_classes[number]
                     for column, kind in draconized.get(item_id, ()) if kind in kinds]
            if not blocked_runes or not taken:
                continue
            for index, (columns, entries) in enumerate(class_groups):
                inside = {item_id for item_id, _stats in entries}
                others = [column for item_id in self.transcendence_classes[number]
                          if item_id not in inside
                          for column, kind in draconized.get(item_id, ()) if kind in kinds]
                self._add_exo_placement_row(
                    pulp.lpSum(blocked_runes + others + columns) - worn <= 0,
                    '%s_%s_%d_%d' % (EXO_PLACEMENT_PREFIX, row.lower(), number, index))

    def placed_exo_picks(self, worn_ids):
        """[(ids of the worn pieces that may carry it, stat key)] of each exo point the last solution places, a stat a worn exo carrier holds left out."""
        worn = set(worn_ids)
        carriers = getattr(self, '_exo_carriers', None) or {}
        picks = []
        for key in sorted(self._EXO_STAT_KEYS):
            exo = self.problem.pulp_vars.get('exo_%s' % self.structure.get_stat_by_key(key).id)
            if exo is None or round(exo.varValue or 0) < 1 or carriers.get(key, set()) & worn:
                continue
            for name, (stat_key, ids) in sorted(getattr(self, 'exo_placement_columns', {}).items()):
                column = self.problem.pulp_vars.get(name)
                if stat_key == key and column is not None and round(column.varValue or 0) >= 1:
                    picks.append((sorted(item_id for item_id in ids if item_id in worn), key))
                    break
        return picks

    def chosen_transcendences(self):
        """[(class number, rune id)], once per rune the last solution counts."""
        chosen = []
        for name, (number, rune_id) in sorted(getattr(self, 'transcendence_columns', {}).items()):
            column = self.problem.pulp_vars.get(name)
            copies = int(round((column.varValue if column is not None else 0) or 0))
            chosen.extend([(number, rune_id)] * copies)
        return chosen

    def chosen_dracorunes(self):
        """[(item id, variant key)], once per draconized copy in the last solution."""
        chosen = []
        for name, (item_id, key) in sorted(getattr(self, 'dracorune_columns', {}).items()):
            column = self.problem.pulp_vars.get(name)
            copies = int(round((column.varValue if column is not None else 0) or 0))
            chosen.extend([(item_id, key)] * copies)
        return chosen

    _WASTED_RUNE_TOLERANCE = 1e-6

    def _solution_holds(self, changed):
        """True when every row and the bounds of the changed variables hold on the current values."""
        eps = self._WASTED_RUNE_TOLERANCE
        for variable in changed:
            value = variable.varValue
            if value is None:
                return False
            if variable.lowBound is not None and value < variable.lowBound - eps:
                return False
            if variable.upBound is not None and value > variable.upBound + eps:
                return False
        try:
            return all(constraint.valid(eps)
                       for constraint in self.problem.pulp_lp.constraints.values())
        except TypeError:
            return False

    def _values_without_one_rune(self, column):
        """{variable: value} once one copy of the column is off, its stat rows still balanced."""
        return self._values_after({column: -1})

    def _values_after(self, moves):
        """{variable: value} once each column of moves {column: copies} moves by its copies, its stat rows still balanced."""
        variables = self.problem.pulp_vars
        values = {column: column.varValue + copies for column, copies in moves.items()}
        for stat in self.stats_list:
            row = self.restrictions.stat_total_constraints.get(stat.name)
            if row is None:
                continue
            change = sum((row.expr.get(column) or 0) * copies for column, copies in moves.items())
            if not change:
                continue
            if stat.name in self.stat_maximum:
                total = variables['total_%s' % stat.id]
                cap = self.stat_maximum[stat.name]
                values[total] = total.varValue + change
                values[variables['stat_%s' % stat.id]] = min(cap, values[total])
                values[variables['capped_%s' % stat.id]] = 1 if values[total] > cap else 0
            else:
                head = variables['stat_%s' % stat.id]
                values[head] = head.varValue + change
        return values

    def _keep_useful(self, chosen, names, owed, start, best):
        """chosen less each rune the solution holds every row and its objective without, the values of the removals staying in place and the first ones met kept in start."""
        objective = self.problem.pulp_lp.objective
        kept = []
        for pair in sorted(chosen, key=repr):
            if owed.get(pair):
                owed[pair] -= 1
                kept.append(pair)
                continue
            column = self.problem.pulp_vars.get(names.get(pair))
            if column is None or not column.varValue:
                kept.append(pair)
                continue
            values = self._values_without_one_rune(column)
            before = {variable: variable.varValue for variable in values}
            for variable, value in values.items():
                start.setdefault(variable, variable.varValue)
                variable.varValue = value
            now = objective.value()
            if (now is not None and now >= best - self._WASTED_RUNE_TOLERANCE
                    and self._solution_holds(values)):
                continue
            for variable, value in before.items():
                variable.varValue = value
            kept.append(pair)
        return kept

    def useful_rune_choices(self, dracorunes, transcendences):
        """(dracorunes, transcendences) less each rune the solution keeps every row and its objective without, the removals adding up across both kinds, each transcendence rune then raised as _raise_transcendences says."""
        dracorune_columns = getattr(self, 'dracorune_columns', None) or {}
        transcendence_columns = getattr(self, 'transcendence_columns', None) or {}
        if (not (dracorunes or transcendences) or not (dracorune_columns or transcendence_columns)
                or self.problem.get_status() != 'Optimal'):
            return dracorunes, transcendences
        start = {}
        try:
            best = self.problem.pulp_lp.objective.value()
            if best is None or not self._solution_holds(()):
                return dracorunes, transcendences
            owed = dict(getattr(self, '_dracorune_forced', None) or {})
            kept_dracorunes = self._keep_useful(
                dracorunes, {pair: name for name, pair in dracorune_columns.items()}, owed,
                start, best)
            names = {pair: name for name, pair in transcendence_columns.items()}
            kept_transcendences = self._keep_useful(transcendences, names, {}, start, best)
            kept_transcendences = self._raise_transcendences(kept_transcendences, names, start)
        finally:
            for variable, value in start.items():
                variable.varValue = value
        return kept_dracorunes, kept_transcendences

    def _raise_transcendences(self, chosen, names, start):
        """chosen with each rune on a stat the build weighs above 0 moved to the highest rune of that stat its class has a column for, when every row holds and the objective gains, or only does not lose while the shortfall is the objective."""
        objective = self.problem.pulp_lp.objective
        best = objective.value()
        if not chosen or best is None:
            return chosen
        weights = self.input.get('objective_values') or {}
        by_stat = getattr(self, 'transcendence_runes', None) or {}
        runes = {rune['id']: rune for group in by_stat.values() for rune in group}
        lenient = bool(getattr(self, '_shortfall_objective', None))
        raised = []
        for pair in sorted(chosen, key=repr):
            number, rune_id = pair
            rune = runes.get(rune_id)
            source = self.problem.pulp_vars.get(names.get(pair))
            if (rune is None or source is None or not source.varValue
                    or (weights.get(rune['stat_key']) or 0) <= 0):
                raised.append(pair)
                continue
            for higher in by_stat[rune['stat_key']]:
                if higher['bonus'] <= rune['bonus']:
                    break
                target = self.problem.pulp_vars.get(names.get((number, higher['id'])))
                if target is None or target.varValue is None:
                    continue
                values = self._values_after({source: -1, target: 1})
                before = {variable: variable.varValue for variable in values}
                for variable, value in values.items():
                    start.setdefault(variable, variable.varValue)
                    variable.varValue = value
                now = objective.value()
                margin = max(self._WASTED_RUNE_TOLERANCE, 1e-9 * abs(best))
                if (now is not None and (now >= best - margin if lenient else now > best + margin)
                        and self._solution_holds(values)):
                    best = now
                    pair = (number, higher['id'])
                    break
                for variable, value in before.items():
                    variable.varValue = value
            raised.append(pair)
        return raised

    def useful_dracorunes(self, chosen):
        """chosen less each rune the solution keeps every row and its objective without, so a wasted rune is not shown."""
        return self.useful_rune_choices(chosen, [])[0]

    def transcendence_picks(self, chosen, worn_ids):
        """[(ids of the worn members that fit the rune, rune id, stat key)] of the chosen runes, less a rune on a stat the page's exo point already gives."""
        if not chosen:
            return []
        worn = set(worn_ids)
        runes = {rune['id']: rune for group in self.transcendence_runes.values() for rune in group}
        shown = set()
        if not self._exo_per_item:
            carriers = {key for key, ids in (getattr(self, '_exo_carriers', None) or {}).items()
                        if ids & worn}
            shown = (carriers | {key for _ids, key in self.placed_exo_picks(worn_ids)}
                     if self._exos_placed else exo_points_shown(self.input['options'], carriers))
        picks = []
        for number, rune_id in chosen:
            rune = runes[rune_id]
            stat = rune['stat_key']
            if stat in shown:
                continue
            ids = sorted(item_id for item_id in self.transcendence_classes.get(number, ())
                         if item_id in worn
                         and rune_fits(rune, self.transcendence_candidates[item_id].get(stat)))
            picks.append((ids, rune_id, stat))
        return picks

    #def add_objective_term(self, stat_name, weight):
    #    for item in self.items_list:
    #        for stat_id, value in item.stats:
    #            if self.structure.get_stat_name_by_id(stat_id) == stat_name:
    #                self.problem.add_to_of('x', item.id, value * weight)
    #    
    #    for item_set in self.sets_list:
    #        for num_items, stat_id, value in item_set.bonus:
    #            if self.structure.get_stat_name_by_id(stat_id) == stat_name:
    #                self.problem.add_to_of('ss', '%d_%d' % (set.id, num_items + 1), value * weight)
    
    def create_constraints(self):
        self.create_type_constraints()
        self.create_presence_constraints()
        self.create_level_constraints()
        self.create_set_constraints()
        self.create_set_max_cap_constraints()
        self.create_stat_total_constraints()
        self.create_stat_cap_constraints()
        self.create_exo_constraints()
        self.create_condition_contraints()
        self.create_minimum_stat_constraints()
        self.create_advanced_minimum_stat_constraints()
        self.create_or_item_count_constraints()
        self.create_locked_equip_constraints()
#        self.create_two_handed_constraints()
        self.create_forbidden_items_constraints()
        self.create_stats_points_constraints()
        self.create_light_set_constraints()
        self.create_sets_equipped_constraints()
        self.create_prysmaradite_constraints()
        self.create_not_worn_together_constraints()
        self.create_passive_constraints()
        
    def _gelano_locks_read_by_the_option(self, locked_equips, options):
        """The locks on either Gelano row moved to the row the MP exo option lets the build wear."""
        gelano1 = self.structure.get_item_by_name('Gelano (#1)')
        gelano2 = self.structure.get_item_by_name('Gelano (#2)')
        if not (gelano1 and gelano2) or not locked_equips:
            return locked_equips
        worn = gelano1.id if (options or {}).get('mp_exo') == 'gelano' else gelano2.id
        rows = {gelano1.id, gelano2.id}
        return {slot: worn if item_id in rows else item_id
                for slot, item_id in locked_equips.items()}

    def setup(self, model_input):
        self.input = model_input.get_old_input()
        self._exo_global = exos_global(model_input.options)
        locked_equips = self._gelano_locks_read_by_the_option(model_input.locked_equips,
                                                              model_input.options)
        self.input['locked_equips'] = locked_equips
        modifier_values = getattr(model_input, 'modifier_values', None) or {}
        self._valued_items = {item_id for item_id, per_ap in modifier_values.items()
                              if any(value > 0 for value in per_ap.values())}

        self.modify_level_constraints(model_input.char_level)
        self.modify_stat_total_constraints(model_input.base_stats_by_attr,
                                           model_input.options)
        self.modify_minimum_stat_constraints(model_input.minimum_stats, 
                                             model_input.char_level)
        self.modify_effective_hp_constraint(model_input.minimum_stats.get(EFFECTIVE_HP_MINIMUM),
                                            model_input.char_level)
        self.modify_maximum_stats(getattr(model_input, 'maximum_stats', None),
                                  model_input.char_level, model_input.objective_values,
                                  model_input.options, getattr(model_input, 'crit_hinges', None))
        self.modify_locked_equip_constraints(locked_equips)
        self.modify_not_worn_together_constraints(locked_equips)
        self.modify_required_passives(required_passives(model_input.options))
        self.modify_forbidden_items_constraints(model_input.forbidden_equips,
                                                model_input.options,
                                                model_input.char_class,
                                                getattr(model_input, 'gender', None),
                                                getattr(model_input, 'char_name', None))
        self.modify_stats_points_constraints(model_input.char_class,
                                             model_input.stat_points_to_distribute,
                                             model_input.base_stats_by_attr,
                                             getattr(model_input, 'point_caps', None))
        self.modify_empty_slot_constraints(model_input.empty_slot_types)
        self.modify_spell_modifier_terms(modifier_values,
                                         getattr(model_input, 'modifier_overlaps', None))
        self.modify_crit_hinges(getattr(model_input, 'crit_hinges', None))
        self.modify_range_hinges(getattr(model_input, 'range_hinges', None))
        self._rebuild_rune_terms(dracorune_count(model_input.options), model_input)

        self.item_terms = dict(getattr(model_input, 'item_terms', None) or {})
        self.write_objective_function(model_input.objective_values, model_input.char_level,
                                      self.item_terms)
    
    def create_passive_constraints(self):
        """A passive with several sources is there exactly when one of them is worn, and counts once."""
        for spell_id, sources in self._passive_sources.items():
            self.problem.restriction_lt_eq(0, [(1, PASSIVE_PREFIX, spell_id)]
                                           + [(-1, category, key) for category, key in sources])
            for category, key in sources:
                self.problem.restriction_lt_eq(0, [(1, category, key), (-1, PASSIVE_PREFIX, spell_id)])

    def modify_required_passives(self, spell_ids):
        """The passives the build must have; one unknown to this version is left out."""
        required = set(spell_ids)
        for spell_id, (category, key) in self._passive_columns.items():
            variable = self.problem.pulp_vars['%s_%s' % (category, key)]
            variable.lowBound = 1 if spell_id in required else 0

    def create_type_constraints(self):
        types_list = self.structure.get_types_list()
        for item_type in types_list:
            items_of_type = []
            for item in self.items_list:
                if self.structure.get_type_name_by_id(item.type) == item_type:
                    items_of_type.append(item)
            # A type with no items (Shield in Retro 1.29) collapses sum([]) <= n into a bool.
            if not items_of_type:
                continue
            restriction = self.problem.restriction_lt_eq(TYPE_NAME_TO_SLOT_NUMBER[item_type],
                                                        [(1, 'x', item_entry.id) for item_entry in items_of_type])
            self.restrictions.type_constraints[item_type] = restriction

    def modify_empty_slot_constraints(self, empty_slots):
        locked_count = {}
        for slot in empty_slots:
            t = SLOT_NAME_TO_TYPE.get(slot)
            if t:
                locked_count[t] = locked_count.get(t, 0) + 1
        for type_name, constraint in self.restrictions.type_constraints.items():
            max_slots = TYPE_NAME_TO_SLOT_NUMBER[type_name]
            locked = locked_count.get(type_name, 0)
            constraint.changeRHS(max(0, max_slots - locked))

#     def create_two_handed_constraints(self):
#         one_handed_items = []
#         for item in self.items_list:
#             if item.is_one_handed:
#                 one_handed_items.append(item)
#         for item in self.items_list:
#             if self.structure.get_type_name_by_id(item.type) == 'Shield':
#                 restriction = self.problem.restriction_lt_eq(0, [(-1, 'p', item_entry.id) for item_entry in one_handed_items] + [(1, 'p', item.id)])
#                 self.restrictions.two_handed_constraints[item.id] = restriction
    
    def create_presence_constraints(self):
        for item in self.items_list:
            restriction1 = self.problem.restriction_lt_eq(0, [(1, 'p', item.id),
                                                              (-1, 'x', item.id)])
            restriction2 = self.problem.restriction_lt_eq(0, [(-2, 'p', item.id),
                                                              (1, 'x', item.id)])
            self.restrictions.first_presence_constraints[item.id] = restriction1
            self.restrictions.second_presence_constraints[item.id] = restriction2
            

    def create_level_constraints(self):
        for item in self.items_list:
            restriction = self.problem.restriction_lt_eq(0, [(1, 'p', item.id)])
            self.restrictions.level_constraints[item.id] = restriction
    
    def modify_level_constraints(self, char_level):
        locked = set(((getattr(self, 'input', None) or {}).get('locked_equips')
                      or {}).values())
        for item in self.items_list:
            restriction = self.restrictions.level_constraints.get(item.id, None)
            # Keep a locked piece past its highest level, banning it makes the build infeasible
            wearable = (fits_the_level(item, char_level)
                        or (item.id in locked and level_to_wear(item) <= char_level))
            restriction.changeRHS(1 if wearable else 0)
    
    def create_forbidden_items_constraints(self):
        for item in self.items_list:
            restriction = self.problem.restriction_lt_eq(0, [(1, 'p', item.id)])  
            self.restrictions.forbidden_items_constraints[item.id] = restriction
    
    def create_stats_points_constraints(self):
        for stat in self.main_stats_list:
            self.restrictions.first_stats_points_constraints[stat.key] = {}
            self.restrictions.second_stats_points_constraints[stat.key] = {}
            self.restrictions.third_stats_points_constraints[stat.key] = {}
            for i in range(1, 6):
                restriction = self.problem.restriction_lt_eq(1990, [(-1, 'stat_point', 'statpoint_%d_%d' % (i, stat.id)),
                                                                    (1990, 'stat_point_max', 'statpointmax_%d_%d' % (i-1, stat.id))])  
                self.restrictions.first_stats_points_constraints[stat.key][i] = restriction
            for i in range(0, 6):
                restriction = self.problem.restriction_lt_eq(0, [(1, 'stat_point', 'statpoint_%d_%d' % (i, stat.id))])  
                self.restrictions.second_stats_points_constraints[stat.key][i] = restriction
            for i in range(0, 5):
                restriction = self.problem.restriction_lt_eq(0, [(-1, 'stat_point', 'statpoint_%d_%d' % (i, stat.id)),
                                                              (-2000, 'stat_point_max', 'statpointmax_%d_%d' % (i, stat.id))]) 
                self.restrictions.third_stats_points_constraints[stat.key][i] = restriction 
        matrix = []
        for stat in self.main_stats_list:
            matrix.extend([(0.5, 'stat_point', 'statpoint_0_%d' % stat.id),
                           (1, 'stat_point', 'statpoint_1_%d' % stat.id),
                           (2, 'stat_point', 'statpoint_2_%d' % stat.id),
                           (3, 'stat_point', 'statpoint_3_%d' % stat.id),
                           (4, 'stat_point', 'statpoint_4_%d' % stat.id),
                           (5, 'stat_point', 'statpoint_5_%d' % stat.id)])
        restriction = self.problem.restriction_lt_eq(0, matrix)
        self.restrictions.fourth_stats_points_constraint = restriction 
        # Characteristic value the points give, the scrolls apart
        for stat in self.main_stats_list:
            self.restrictions.point_cap_constraints[stat.key] = self.problem.restriction_lt_eq(
                NO_POINT_CAP, [(1, 'stat_point', 'statpoint_%d_%d' % (i, stat.id)) for i in range(0, 6)])

    def modify_stats_points_constraints(self, char_class, stat_points, base_stats_by_attr=None,
                                        point_caps=None):
        """point_caps is {stat key: most characteristic value the points may give}."""
        game_version = getattr(self.structure, 'game_version', 'dofus3')
        caps = get_soft_caps_for(game_version, char_class)
        base_stats_by_attr = base_stats_by_attr or {}
        # base_stats_by_attr is keyed by full stat name; the cost tiers by stat key.
        name_by_key = {stat.key: stat.name for stat in self.main_stats_list}
        push_curve = scrolls_push_cost_curve(game_version)
        for stat in caps:
            # On retro the scrolled base eats the cheap low tiers before any point is spent.
            scrolled = (base_stats_by_attr.get(name_by_key.get(stat), 0)
                        if push_curve else 0)
            widths = tier_widths_after_scroll(caps[stat], scrolled)
            second = self.restrictions.second_stats_points_constraints.get(stat, None)
            third = self.restrictions.third_stats_points_constraints.get(stat, None)
            for i in range(0, 6):
                second[i].changeRHS(widths[i] if widths[i] is not None else 1991)
            for i in range(0, 5):
                third[i].changeRHS(-widths[i] if widths[i] is not None else -1991)

        restriction = self.restrictions.fourth_stats_points_constraint
        restriction.changeRHS(stat_points)
        point_caps = point_caps or {}
        for key, restriction in self.restrictions.point_cap_constraints.items():
            cap = point_caps.get(key)
            restriction.changeRHS(NO_POINT_CAP if cap is None else max(0, cap))
    
    def modify_forbidden_items_constraints(self, forbidden_equips, options,
                                           char_class=None, gender=None,
                                           char_name=None):
        # Copy, the caller's set is part of its cache key
        new_forbid_list = set(forbidden_equips)
        
        or_items = self.structure.get_available_or_items()
        for _, or_item_items in or_items.items():
            for item in or_item_items:
                if item.id in forbidden_equips:
                    for or_item in or_item_items:
                        new_forbid_list.add(or_item.id)

        # Ankama lists some pieces several times under other ids (Retro "Ecaflip Paw")
        for item_id in tuple(new_forbid_list):
            new_forbid_list.update(
                self.structure.get_rows_of_the_same_item(item_id))

        locked = set(((getattr(self, 'input', None) or {}).get('locked_equips')
                      or {}).values())
        # TemporiX-only pieces are in the live Touch data too
        if temporix_is_on(options, self.structure.game_version):
            temporix_only = set()
        else:
            temporix_only = temporix_only_item_ids(self.structure)
            # Keep locked pieces, banning them makes the build infeasible
            temporix_only -= locked
        emblem_type = self.structure.get_type_id_by_name('Emblem')
        valued = getattr(self, '_valued_items', None) or set()
        not_worn_unless_locked = {
            item.id for item in self.items_list
            if item.id not in locked
            and ((item.type == emblem_type and item.id not in valued)
                 or not fits_the_class(item, char_class)
                 or not fits_the_wearer(item, gender, char_name))}

        for item in self.items_list:
            restriction = self.restrictions.forbidden_items_constraints.get(item.id, None)
            if ((item.id in new_forbid_list)
                or (not options.get('shields', True) and item.type == self.structure.get_type_id_by_name('Shield'))
                or (not options.get('trophies', True) and 'Trophy' in item.flags)
                or (options['dofus'] == 'lightset'
                    and item.type == self.structure.get_type_id_by_name('Dofus')
                    and (item.weird_conditions['light_set']
                         or item.weird_conditions.get('sets_equipped')))
                or (options['dofus'] == False 
                    and item.type == self.structure.get_type_id_by_name('Dofus'))
                or (options['dofus'] == 'cawwot' 
                    and item.type == self.structure.get_type_id_by_name('Dofus'))
                    and item.id != self.structure.get_item_by_name('Cawwot Dofus').id
                or ((not options['dragoturkey'])
                    and item.type == self.structure.get_type_id_by_name('Pet'))
                    and 'Dragoturkey' in item.name
                or ((not options['seemyool'])
                    and item.type == self.structure.get_type_id_by_name('Pet'))
                    and 'Seemyool' in item.name
                or ((not options['rhineetle'])
                    and item.type == self.structure.get_type_id_by_name('Pet'))
                    and 'Rhineetle' in item.name
                or ((not options['prysmaradite'])
                    and item.weird_conditions['prysmaradite'])
                or item.id in temporix_only
                or item.id in not_worn_unless_locked):
                restriction.changeRHS(0)
            else:
                restriction.changeRHS(1)
        # The exo option picks the Gelano row, a forbid still wins
        gelano1 = self.structure.get_item_by_name('Gelano (#1)')
        gelano2 = self.structure.get_item_by_name('Gelano (#2)')
        if gelano1 and gelano2:
            wants_exo = options['mp_exo'] == 'gelano'
            for gelano, allowed_by_option in ((gelano2, not wants_exo),
                                              (gelano1, wants_exo)):
                restriction = self.restrictions.forbidden_items_constraints.get(
                    gelano.id, None)
                if restriction is None:
                    continue
                restriction.changeRHS(
                    1 if allowed_by_option and gelano.id not in new_forbid_list
                    else 0)
    
    def create_or_item_count_constraints(self):
        """The "(#1)" and "(#2)" rows of one item count as one item."""
        for _name, members in self.structure.get_available_or_items().items():
            if len(members) < 2:
                continue
            first = members[0]
            doublable = (get_game_version(self.structure.game_version).rings_can_double
                         and self.structure.get_type_name_by_id(first.type) == 'Ring'
                         and first.set is None)
            restriction = self.problem.restriction_lt_eq(
                2 if doublable else 1,
                [(1, 'x', item.id) for item in members])
            self.restrictions.or_item_count_constraints[first.id] = restriction

    def create_locked_equip_constraints(self):
        for item in self.items_list:
            restriction = self.problem.restriction_lt_eq(-1, [(-1, 'x', item.id)])
            self.restrictions.locked_equip_constraints[item.id] = restriction
        or_items = self.structure.get_available_or_items()
        for item_name in or_items:
            restriction2 = self.problem.restriction_lt_eq(-1, [(-1, 'x', item.id) for item in or_items[item_name]])
            self.restrictions.locked_equip_constraints[item_name] = restriction2

    def modify_locked_equip_constraints(self, locked_equips):
        locked_equip_values = []
        for item in list(locked_equips.values()):
                locked_equip_values.append(item)
        locked_dic = Counter(locked_equip_values)
        locked_dic_names = Counter(list(locked_equips.values()))
        or_items = self.structure.get_available_or_items()
        for item_id, occurrences in locked_dic.items():
            if occurrences > 1 and item_id != '':
                item = self.structure.get_item_by_id(item_id)
                if item is None:
                    continue
                locked_dic[item_id] = 2 if self.structure.get_type_name_by_id(item.type) == 'Ring' and item.set == None else 1
        for item_name, occurrences in locked_dic_names.items():
            if occurrences > 1 and item_name != '':
                if item_name in or_items:
                    item = or_items[item_name].get(0)
                    locked_dic_names[item_name] = 2 if self.structure.get_type_name_by_id(item.type) == 'Ring' and item.set == None else 1
        
        
        for item in self.items_list:
            restriction = self.restrictions.locked_equip_constraints[item.id]
            restriction.changeRHS(-locked_dic[item.id] if item.id in locked_equip_values else 0)
        for item_name in or_items:
            restriction = self.restrictions.locked_equip_constraints[item_name]
            restriction.changeRHS(-locked_dic_names[item_name] if item_name in list(locked_equips.values()) else 0)
            
    def create_set_constraints(self):
        pieces = {}
        for item_set in self.sets_list:
            
            valid_items_in_set = []
            s = get_structure()
            for item in item_set.items:
                if not s.get_item_by_id(item).removed:
                    valid_items_in_set.append(item)
            restriction = self.problem.restriction_eq(0, [(1, 'x', item) for item in valid_items_in_set]
                                                            + [(-1, 's', item_set.id)])
            self.restrictions.first_set_constraints[item_set.name] = restriction
            pieces[item_set.id] = len(valid_items_in_set)

        most = self._max_set_pieces
        for item_set in self.sets_list:
            self._add_set_tier_rows(item_set, most, pieces[item_set.id])

    def _add_set_tier_rows(self, item_set, most, pieces):
        """One tier binary per piece count, the one taken being s; a count over the set's pieces is out."""
        tiers = [(count, 'ss', '%d_%d' % (item_set.id, count + 1)) for count in range(0, most + 1)]
        self.restrictions.third_set_constraints[item_set.name] = self.problem.restriction_eq(
            1, [(1, family, key) for _count, family, key in tiers])
        self.restrictions.fourth_set_constraints[item_set.name] = self.problem.restriction_eq(
            0, [(count, family, key) for count, family, key in tiers if count]
            + [(-1, 's', item_set.id)])
        for count, family, key in tiers:
            if count > pieces:
                self.problem.pulp_vars['%s_%s' % (family, key)].upBound = 0

    def create_set_max_cap_constraints(self):
        """Big-M constraints for the stat caps a set tier or a worn item imposes (e.g. Cire Momore MP/Range limits)."""
        overage_ss_per_stat = {}

        for item_set in self.sets_list:
            if not item_set.max_caps:
                continue
            for num_items, stat_id, max_value in item_set.max_caps:
                stat = self.structure.get_stat_by_id(stat_id)
                if stat is None or stat.name not in self.stat_maximum:
                    continue
                global_max = self.stat_maximum[stat.name]
                if max_value >= global_max:
                    continue
                matrix = [
                    (1, 'stat', stat_id),
                    (global_max - max_value, 'ss', '%d_%d' % (item_set.id, num_items + 1)),
                ]
                restriction = self.problem.restriction_lt_eq(global_max, matrix)
                self.restrictions.set_max_cap_constraints[(item_set.id, num_items, stat_id)] = restriction

                if stat_id in self._capped_stat_ids:
                    overage_ss_per_stat.setdefault(stat_id, []).append(
                        ('ss', '%d_%d' % (item_set.id, num_items + 1)))

        for item in self.items_list:
            for stat_id, max_value in getattr(item, 'max_caps', None) or ():
                stat = self.structure.get_stat_by_id(stat_id)
                if stat is None or stat.name not in self.stat_maximum:
                    continue
                global_max = self.stat_maximum[stat.name]
                if max_value >= global_max:
                    continue
                restriction = self.problem.restriction_lt_eq(global_max, [
                    (1, 'stat', stat_id),
                    (global_max - max_value, 'p', item.id),
                ])
                self.restrictions.item_max_cap_constraints[(item.id, stat_id)] = restriction
                if stat_id in self._capped_stat_ids:
                    overage_ss_per_stat.setdefault(stat_id, []).append(('p', item.id))

        for stat_id, keys in overage_ss_per_stat.items():
            stat = self.structure.get_stat_by_id(stat_id)
            if not stat or stat.name not in self.stat_maximum:
                continue
            global_max = self.stat_maximum[stat.name]
            overage_matrix = [(1, 'overage', stat_id)]
            for family, key in keys:
                overage_matrix.append((-global_max, family, key))
            self.problem.restriction_lt_eq(0, overage_matrix)

    def create_light_set_constraints(self):
        """
        Constraints for light sets:
        - Only one bonus 3 present if at least one item has the weird_condition 'light_set'
        - Only two bonus 2 present if at least one item has the weird_condition 'light_set'
        - If there is no weird_condition 'light_set' present, there can be at most 6 trophies
        """
        N_TOTAL_SETS = len(self.sets_list)
        # Count 1 for each bonus 2 for all item sets tested
        matrix = [(1, 'ss', '%d_%d' % (item_set.id, 2 + 1)) for item_set in self.sets_list]
        # Count 2 for each bonus 3 for all item sets tested
        matrix += [(2, 'ss', '%d_%d' % (item_set.id, 3 + 1)) for item_set in self.sets_list]
        matrix.append((-N_TOTAL_SETS, 'ytrophy', 1))
        # Light-set trophy cap: "Set bonus < 3" allows 2, "Set bonus < 2" allows 1.
        light_set_caps = []
        for item in self.items_list:
            cap = item.weird_conditions['light_set']
            if cap:
                light_set_caps.append(2 if cap is True else cap)
        light_set_cap = min(light_set_caps) if light_set_caps else 2
        restriction = self.problem.restriction_lt_eq(light_set_cap, matrix)
        self.restrictions.first_light_set_constraint = restriction
        
        restriction = self.problem.restriction_lt_eq(N_TOTAL_SETS, [(N_TOTAL_SETS, 'ytrophy', 1), 
                                                                              (1, 'trophies', 1)]) 
        self.restrictions.second_light_set_constraint = restriction
        
        plist = []
        # Limits the number of bonus 4 or more to 0
        for set_bonus in range(4, self._max_set_pieces + 1): 
            plist.extend([(1, 'ss', '%d_%d' % (item_set.id, set_bonus + 1)) for item_set in self.sets_list])
        plist.append((-N_TOTAL_SETS, 'ytrophy', 2))
        restriction = self.problem.restriction_lt_eq(0, plist)
        self.restrictions.third_light_set_constraint = restriction
        
        restriction = self.problem.restriction_lt_eq(N_TOTAL_SETS, [(N_TOTAL_SETS, 'ytrophy', 2), 
                                                                              (1, 'trophies', 1)]) 
        self.restrictions.fourth_light_set_constraint = restriction
        plist = []
        # Count one for each item with weird_condition 'light_set'
        for item in self.items_list:
            if item.weird_conditions['light_set']:
                plist.append((1, 'x', item.id))
        #This will only work while all the items with this condition are trophies
        MAXIMUM_TROPHIES = 6
        plist.append((-MAXIMUM_TROPHIES, 'trophies', 1))

        restriction = self.problem.restriction_lt_eq(0, plist) 
        self.restrictions.fifth_light_set_constraint = restriction

    def create_sets_equipped_constraints(self):
        """Trophies with "Sets equipped < N": at most N - 1 sets with two pieces or more, of any size."""
        caps = sorted({item.weird_conditions.get('sets_equipped')
                       for item in self.items_list} - {None, False})
        if not caps:
            return
        n_total_sets = len(self.sets_list)
        # Equipped sets = all sets minus those with 0 or 1 piece worn
        unequipped_sets = [(-1, 'ss', '%d_%d' % (item_set.id, pieces + 1))
                           for item_set in self.sets_list for pieces in (0, 1)]
        maximum_trophies = 6
        for cap in caps:
            self.problem.setup_variable('ysets', cap, 0, 1)
            self.problem.setup_variable('setstrophies', cap, 0, 1)
            self.problem.restriction_lt_eq(
                cap - n_total_sets, unequipped_sets + [(-n_total_sets, 'ysets', cap)])
            self.problem.restriction_lt_eq(
                n_total_sets, [(n_total_sets, 'ysets', cap), (1, 'setstrophies', cap)])
            worn = [(1, 'x', item.id) for item in self.items_list
                    if item.weird_conditions.get('sets_equipped') == cap]
            worn.append((-maximum_trophies, 'setstrophies', cap))
            self.problem.restriction_lt_eq(0, worn)
    
    def create_not_worn_together_constraints(self):
        """Pieces the game refuses together, like the Dofus 2 Belladonna rings."""
        self._not_worn_together = {}
        present = {item.id for item in self.items_list}
        for item in self.items_list:
            for other_id in getattr(item, 'not_worn_with', ()):
                pair = (min(item.id, other_id), max(item.id, other_id))
                if other_id in present and pair not in self._not_worn_together:
                    self._not_worn_together[pair] = self.problem.restriction_lt_eq(
                        1, [(1, 'p', pair[0]), (1, 'p', pair[1])])

    def modify_not_worn_together_constraints(self, locked_equips):
        locked = set((locked_equips or {}).values())
        for pair, restriction in self._not_worn_together.items():
            # Both locked: keep them, forbidding one makes the build infeasible
            restriction.changeRHS(2 if set(pair) <= locked else 1)

    def create_prysmaradite_constraints(self):
        prysmaradite_count = []
        for item in self.items_list:
            if item.weird_conditions['prysmaradite']:
                prysmaradite_count.append((1, 'x', item.id))

        if prysmaradite_count:
            restriction = self.problem.restriction_lt_eq(1, prysmaradite_count)
            self.restrictions.prysmaradite_constraints = restriction
        
    # Most Retro pieces need a stat to equip, and they share a few hundred thresholds
    _GATED_CONDITION_VERSIONS = frozenset({'retro'})

    def create_condition_contraints(self):
        self._condition_gates = set()
        gated = (main_game(getattr(self.structure, 'game_version', 'dofus3'))
                 in self._GATED_CONDITION_VERSIONS)
        for item in self.items_list:
            for stat, value in item.min_stats_to_equip:
                if gated:
                    restriction = self.problem.restriction_lt_eq(
                        0, [(1, 'p', item.id), (-1, 'gate', self._condition_gate(stat, value))])
                else:
                    restriction = self.problem.restriction_lt_eq(10000,
                                                                [(value + 10000, 'p', item.id),
                                                                 (-1, 'stat', stat)])
                self.restrictions.min_condition_contraints[(item.id, stat)] = restriction 
            
        for item in self.items_list:
            for stat, value in item.max_stats_to_equip:
                restriction = self.problem.restriction_lt_eq(100000 + value,
                                                             [(100000, 'p', item.id),
                                                              (1, 'stat', stat)])
                
                self.restrictions.max_condition_contraints[(item.id, stat)] = restriction

        self.create_or_condition_constraints()

    def _condition_gate(self, stat, value):
        """The binary holding stat at value or more when 1, shared by the pieces with that condition."""
        gate = '%s_%s' % (stat, value)
        if gate not in self._condition_gates:
            self.problem.setup_variable('gate', gate, 0, 1)
            self.problem.restriction_lt_eq(10000, [(value + 10000, 'gate', gate),
                                                   (-1, 'stat', stat)])
            self._condition_gates.add(gate)
        return gate

    def create_or_condition_constraints(self):
        """OR conditions like "MP < 6 or AP < 12": one binary per branch."""
        for item in self.items_list:
            if not item.or_conditions:
                continue
            selectors = []
            for number, gates in enumerate(item.or_conditions):
                key = '%s_%s' % (item.id, number)
                self.problem.setup_variable('b', key, 0, 1)
                selectors.append((1, 'b', key))
                for stat, is_max, value in gates:
                    if is_max:
                        # stat <= value unless this branch is off or the item is out
                        restriction = self.problem.restriction_lt_eq(
                            200000 + value,
                            [(100000, 'p', item.id), (100000, 'b', key),
                             (1, 'stat', stat)])
                    else:
                        restriction = self.problem.restriction_lt_eq(
                            200000 - value,
                            [(100000, 'p', item.id), (100000, 'b', key),
                             (-1, 'stat', stat)])
                    self.restrictions.or_condition_contraints[
                        (item.id, number, stat)] = restriction
            # at least one branch when the item is worn: p - sum(b) <= 0
            restriction = self.problem.restriction_lt_eq(
                0, [(1, 'p', item.id)] + [(-c, family, key)
                                          for c, family, key in selectors])
            self.restrictions.or_branch_constraints[item.id] = restriction

    def create_stat_total_constraints(self):
        for stat in self.stats_list:
            # Capped stats: 'total' is the gear sum, 'stat' is min(cap, total)
            head = 'total' if stat.name in self.stat_maximum else 'stat'
            matrix = [(-1, head, stat.id)]
            for item in self.items_list:
                for stat_id, value in item.stats:
                    if stat_id == stat.id:
                        matrix.append((value, 'x', item.id))
            for item_set in self.sets_list:
                for num_items, stat_id, value in item_set.bonus:
                    if stat_id == stat.id:
                        matrix.append((value, 'ss', '%d_%d' % (item_set.id, num_items + 1)))
            if stat in self.main_stats_list:
                for i in range(0, 6):
                    matrix.append((1, 'stat_point', 'statpoint_%d_%d' % (i, stat.id)))
            # overage absorbs excess when a set cap drives the stat below the character's base
            if stat.id in self._capped_stat_ids:
                matrix.append((-1, 'overage', stat.id))
            if stat.key in self._EXO_STAT_KEYS:
                matrix.append((1, 'exo', stat.id))
            restriction = self.problem.restriction_eq(0, matrix)
            self.restrictions.stat_total_constraints[stat.name] = restriction

    _CAP_BIG_M = 100000

    def create_stat_cap_constraints(self):
        """stat = min(cap, total), the way the game reads a capped stat."""
        big_m = self._CAP_BIG_M
        for stat in self.stats_list:
            if stat.name not in self.stat_maximum:
                continue
            cap = self.stat_maximum[stat.name]
            constraints = [
                # stat <= total
                self.problem.restriction_lt_eq(
                    0, [(1, 'stat', stat.id), (-1, 'total', stat.id)]),
                # stat >= total unless the cap is what binds
                self.problem.restriction_lt_eq(
                    0, [(1, 'total', stat.id), (-1, 'stat', stat.id),
                        (-big_m, 'capped', stat.id)]),
                # stat >= cap when the cap is what binds
                self.problem.restriction_lt_eq(
                    big_m - cap, [(big_m, 'capped', stat.id),
                                  (-1, 'stat', stat.id)]),
            ]
            self.restrictions.stat_cap_constraints[stat.name] = constraints

    def create_exo_constraints(self):
        """exo <= (1 when the option is on) + worn pieces that carry one."""
        carriers = getattr(self, '_exo_carriers', None) or {}
        for stat in self.stats_list:
            if stat.key not in self._EXO_STAT_KEYS:
                continue
            matrix = [(1, 'exo', stat.id)]
            for item in self.items_list:
                if item.id in carriers.get(stat.key, ()):
                    matrix.append((-1, 'p', item.id))
            self.restrictions.exo_constraints[stat.key] = (
                self.problem.restriction_lt_eq(0, matrix))
        if self._exo_per_item:
            self._create_exo_per_item_constraints(carriers)

    def _create_exo_per_item_constraints(self, carriers):
        """Exos fit on the forgeable pieces worn, and an owned exo always counts."""
        overed = getattr(self, '_overed_items', None) or set()
        exo_stats = [stat for stat in self.stats_list
                     if stat.key in self._EXO_STAT_KEYS]
        capacity = [(1, 'exo', stat.id) for stat in exo_stats]
        for item in self.items_list:
            held = sum(1 for stat in exo_stats
                       if item.id in carriers.get(stat.key, ()))
            room = held or (1 if item.forgeable and item.id not in overed else 0)
            if room:
                capacity.append((-room, 'p', item.id))
        self.restrictions.exo_capacity = self.problem.restriction_lt_eq(0, capacity)
        for stat in exo_stats:
            matrix = [(-1, 'exo', stat.id)]
            for item in self.items_list:
                if item.id in carriers.get(stat.key, ()):
                    matrix.append((1, 'p', item.id))
            self.restrictions.exo_owned_floor[stat.key] = (
                self.problem.restriction_lt_eq(0, matrix))

    def modify_exo_constraints(self, options):
        for stat in self.stats_list:
            if stat.key not in self._EXO_STAT_KEYS:
                continue
            restriction = self.restrictions.exo_constraints.get(stat.key)
            if restriction is None:
                continue
            option = options.get('%s_exo' % stat.key)
            if self._exo_per_item:
                restriction.changeRHS(exo_count(option))
                continue
            # mp_exo 'gelano' swaps in Gelano (#1), which carries the MP itself
            restriction.changeRHS(1 if option is True and not self._exos_placed else 0)

    def modify_stat_total_constraints(self, base_stats_by_attr, options):
        for stat in self.stats_list:
            restriction = self.restrictions.stat_total_constraints[stat.name]
            # The exo point is not in the base, see the 'exo' variable
            value = base_stats_by_attr.get(stat.name, 0)
            restriction.changeRHS(-value)
        self.modify_exo_constraints(options)

    def create_minimum_stat_constraints(self):
        version = getattr(getattr(self, 'structure', None), 'game_version', 'dofus3')
        dependencies = _minimum_dependencies(version)

        for stat in self.stats_list:
            if stat.name in dependencies:
                sec_stats = dependencies[stat.name][0]
                sec_stats_multipliers = dependencies[stat.name][1]
                matrix = []
                matrix.append((-1, 'stat', stat.id))
                for (i, sec_stat) in enumerate(sec_stats):
                    matrix.append((-sec_stats_multipliers[i], 
                                    'stat', 
                                    self.structure.get_stat_by_name(sec_stat).id))
                restriction = self.problem.restriction_lt_eq(-10000, matrix) 
            else:
                restriction = self.problem.restriction_lt_eq(-10000, [(-1, 'stat', stat.id)])  
            self.restrictions.minimum_stat_constraints[stat.name] = restriction
    
    def create_advanced_minimum_stat_constraints(self):
        adv_mins = self.structure.get_adv_mins()        
        
        for stat in adv_mins:
            matrix = []
            is_percent_resist_sum = all(stat_name.strip().startswith('%') and stat_name.strip().endswith('Resist') 
                                      for stat_name in stat['stats'])
            if is_percent_resist_sum:
                for stat_name in stat['stats']:
                    stat_obj = self.structure.get_stat_by_name(stat_name)
                    var_id = f"capped_{stat_obj.key}"
                    constraint_matrix = [(1, 'capped_resist', var_id), (-1, 'stat', stat_obj.id)]
                    self.problem.restriction_lt_eq(0, constraint_matrix)
                    matrix.append((-1, 'capped_resist', var_id))
            else:
                for stat_name in stat['stats']:
                    matrix.append((-1, 'stat', self.structure.get_stat_by_name(stat_name).id))
            
            restriction = self.problem.restriction_lt_eq(-10000, matrix)   
            self.restrictions.advanced_minimum_stat_constraints[stat['key']] = restriction

    def modify_minimum_stat_constraints(self, minimum_stats, level):
        version = getattr(getattr(self, 'structure', None), 'game_version', 'dofus3')
        for stat in self.stats_list:
            restriction = self.restrictions.minimum_stat_constraints[stat.name]
            restriction.changeRHS(-_minimum_bound(
                version, stat.name, minimum_stats.get(stat.name, -10000), level))
        self.modify_advanced_minimum_stat_constraints(minimum_stats.get('adv_mins', {}))

    def modify_effective_hp_constraint(self, floor, level):
        """Only present while a solve asks for it: HP + floor * mean resist >= floor."""
        lp = self.problem.pulp_lp
        previous = lp.constraints.pop(EFFECTIVE_HP_CONSTRAINT, None)
        if previous is not None:
            lp.modifiedConstraints = [c for c in lp.modifiedConstraints if c is not previous]
        if not floor:
            return
        terms = []
        for coefficient, name in _effective_hp_terms(floor):
            stat = self.structure.get_stat_by_name(name)
            if stat is not None:
                terms.append(coefficient * self.problem.pulp_vars['stat_%s' % stat.id])
        # Base HP of the level, as in ModelResult.get_stats_total
        lp.addConstraint(pulp.lpSum(terms) >= floor - (50 + 5 * level), EFFECTIVE_HP_CONSTRAINT)

    def modify_advanced_minimum_stat_constraints(self, minimum_stats):
        adv_min_stats = self.structure.get_adv_mins()
        for stat in adv_min_stats:
            restriction = self.restrictions.advanced_minimum_stat_constraints[stat['key']]
            restriction.changeRHS(-minimum_stats.get(stat['name'], -10000))

    def _scored_stat_variable(self, stat_id):
        """The variable the objective reads for a stat: its truncated copy when it has one."""
        truncated = getattr(self, '_truncated_stats', None) or {}
        if stat_id in truncated:
            return truncated[stat_id]
        return self.problem.pulp_vars['stat_%s' % stat_id]

    def _maximum_expression(self, stat, dependencies):
        """The stat as the sheet shows it, minus the base the bound takes off: stat plus what counts toward it."""
        names, multipliers = dependencies.get(stat.name, [[], []])
        terms = [(1, stat)]
        for name, multiplier in zip(names, multipliers):
            other = self.structure.get_stat_by_name(name)
            if other is not None:
                terms.append((multiplier, other))
        return [(multiplier, self.problem.pulp_vars['stat_%s' % other.id])
                for multiplier, other in terms]

    def _range_groups(self):
        """{variable name: ('type', type name) or ('set', set id)} of the item and set tier columns."""
        groups = getattr(self, '_range_group_cache', None)
        if groups is None:
            groups = {}
            for item in self.items_list:
                groups['x_%s' % str(item.id).replace('-', '_')] = (
                    'type', self.structure.get_type_name_by_id(item.type))
            for item_set in self.sets_list:
                for slot in range(0, self._max_set_pieces + 2):
                    groups['ss_%d_%d' % (item_set.id, slot)] = ('set', item_set.id)
            self._range_group_cache = groups
        return groups

    def _stat_point_room(self):
        """The most points one stat can take: the points to spend over the cheapest tier."""
        row = self.restrictions.fourth_stats_points_constraint
        costs = [cost for _variable, cost in row.items() if cost > 0]
        return max(0, -row.constant) / min(costs) if costs else 0

    def _stat_value_range(self, stat):
        """(lowest, highest) the stat variable can reach: one piece per slot, one tier per set, every point on it and a rune on each piece."""
        row = self.restrictions.stat_total_constraints[stat.name]
        slots = sum(TYPE_NAME_TO_SLOT_NUMBER.values())
        heads = {'stat_%s' % stat.id, 'total_%s' % stat.id}
        groups = self._range_groups()
        extremes = {}
        low = high = row.constant
        for variable, coefficient in row.items():
            name = variable.name
            if name in heads:
                continue
            group = groups.get(name)
            if group is None and name.startswith('stat_point_'):
                group = ('points',)
            elif group is None and name.startswith((DRACORUNE_PREFIX + '_',
                                                    TRANSCENDENCE_PREFIX + '_')):
                group = ('rune', name.split('_', 1)[0])
            if group is not None:
                least, most = extremes.get(group, (0, 0))
                extremes[group] = (min(least, coefficient), max(most, coefficient))
                continue
            lowest = variable.lowBound if variable.lowBound is not None else -slots
            highest = variable.upBound if variable.upBound is not None else slots
            low += min(coefficient * lowest, coefficient * highest)
            high += max(coefficient * lowest, coefficient * highest)
        sets = []
        for group, (least, most) in extremes.items():
            if group[0] == 'set':
                sets.append((least, most))
                continue
            if group[0] == 'type':
                count = TYPE_NAME_TO_SLOT_NUMBER.get(group[1], slots)
            elif group[0] == 'points':
                count = self._stat_point_room()
            else:
                count = slots
            low += count * least
            high += count * most
        low += sum(sorted(least for least, _most in sets)[:slots])
        high += sum(sorted((most for _least, most in sets), reverse=True)[:slots])
        if stat.name in self.stat_maximum:
            cap = self.stat_maximum[stat.name]
            low, high = min(low, cap), min(high, cap)
        return int(math.floor(low)), int(math.ceil(high))

    def _cap_tiers(self, stat):
        """[(indicator, cap)] of the set tiers and pieces that cap the stat below its global maximum."""
        global_max = self.stat_maximum[stat.name]
        variables = self.problem.pulp_vars
        tiers = []
        for item_set in self.sets_list:
            for num_items, stat_id, max_value in item_set.max_caps or ():
                if stat_id == stat.id and max_value < global_max:
                    tiers.append((variables['ss_%d_%d' % (item_set.id, num_items + 1)],
                                  max_value))
        for item in self.items_list:
            for stat_id, max_value in getattr(item, 'max_caps', None) or ():
                if stat_id == stat.id and max_value < global_max:
                    tiers.append((variables['p_%s' % str(item.id).replace('-', '_')],
                                  max_value))
        return tiers

    def _maximum_binary(self, name):
        variable = pulp.LpVariable(name, 0, 1, pulp.LpInteger)
        self.problem.pulp_vars[name] = variable
        self._maximum_variables.append(name)
        return variable

    def _add_maximum_row(self, name, constraint):
        self.problem.pulp_lp.addConstraint(constraint, name)
        self._maximum_constraints.append(name)

    def _add_big_m_row(self, name, build):
        """A row whose big-M comes from the stat ranges, built again each time the rune columns change."""
        self._maximum_big_m.append((name, build))
        self._maximum_constraints.append(name)

    def _place_maximum_big_m_rows(self):
        lp = self.problem.pulp_lp
        for name, build in getattr(self, '_maximum_big_m', ()):
            constraint = lp.constraints.pop(name, None)
            if constraint is not None:
                lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                          if c is not constraint]
            built = build()
            if built is not None:
                lp.addConstraint(built, name)

    def _add_sheet_value_rows(self, stat):
        """Keeps a set capped stat at what the sheet shows: either no overage, or the stat at the lowest cap worn."""
        variables = self.problem.pulp_vars
        shown = variables['stat_%s' % stat.id]
        overage = variables['overage_%s' % stat.id]
        global_max = self.stat_maximum[stat.name]
        prefix = MAXIMUM_CONSTRAINT % stat.id
        uncapped = self._maximum_binary('%s_sheet_%s' % (TRUNCATED_PREFIX, stat.id))
        self._add_maximum_row(prefix + '_uncapped', overage + global_max * uncapped <= global_max)
        picks = [uncapped]
        for number, (worn, cap) in enumerate(self._cap_tiers(stat)):
            pick = self._maximum_binary('%s_tier_%s_%d' % (TRUNCATED_PREFIX, stat.id, number))
            picks.append(pick)
            self._add_maximum_row('%s_tier_%d_worn' % (prefix, number), pick - worn <= 0)

            def at_the_cap(pick=pick, cap=cap):
                floor = min(self._stat_value_range(stat)[0], cap)
                return shown - (cap - floor) * pick >= floor
            self._add_big_m_row('%s_tier_%d' % (prefix, number), at_the_cap)
        self._add_maximum_row(prefix + '_shown', pulp.lpSum(picks) >= 1)

    def _add_truncated_rows(self, stat, bound, read_below=False):
        """scored = min(own, bound): only the stat's own part is cut, so no dependency is rewarded or punished; scored = own while its range never reaches the bound. A positive weight needs only the two upper rows; read_below adds the binary and the two lower rows for the crit tiers, which pay less for more scored."""
        variables = self.problem.pulp_vars
        prefix = '%s_%s' % (TRUNCATED_PREFIX, stat.id)
        scored = pulp.LpVariable(prefix)
        variables[prefix] = scored
        self._maximum_variables.append(prefix)
        own = variables['stat_%s' % stat.id]
        cap = bound

        def never_binds():
            return self._stat_value_range(stat)[1] <= cap

        def row(build):
            return lambda: None if never_binds() else build(*self._stat_value_range(stat))

        self._add_big_m_row(prefix + '_own', lambda: scored - own == 0 if never_binds() else None)
        self._add_big_m_row(prefix + '_raw', row(lambda _low, _high: scored - own <= 0))
        self._add_big_m_row(prefix + '_cap', row(lambda _low, _high: scored <= cap))
        if read_below:
            at_cap = self._maximum_binary(prefix + '_at_cap')
            self._add_big_m_row(prefix + '_takes_own', row(
                lambda _low, high: scored - own + max(0, high - cap) * at_cap >= 0))
            self._add_big_m_row(prefix + '_takes_cap', row(
                lambda low, _high: scored - max(0, cap - low) * at_cap >= cap - max(0, cap - low)))
        self._truncated_stats[stat.id] = scored

    def _exo_shown_on_the_sheet(self, stat, options):
        """[(name, constraint)] that count the exo point the sheet shows, so an absolute maximum sees it."""
        if stat.key not in self._EXO_STAT_KEYS or getattr(self, '_exo_per_item', False):
            return []
        exo = self.problem.pulp_vars.get('exo_%s' % stat.id)
        if exo is None:
            return []
        counted = []
        if (options or {}).get('%s_exo' % stat.key) is True and not self._exos_placed:
            counted.append(exo >= 1)
        carriers = (getattr(self, '_exo_carriers', None) or {}).get(stat.key, ())
        for item_id in sorted(carriers):
            worn = self.problem.pulp_vars.get('p_%s' % str(item_id).replace('-', '_'))
            if worn is not None:
                counted.append(exo - worn >= 0)
        return [('%s_exo_%d' % (MAXIMUM_CONSTRAINT % stat.id, number), constraint)
                for number, constraint in enumerate(counted)]

    def modify_maximum_stats(self, maximum_stats, level, objective_values=None, options=None,
                             crit_hinges=None):
        """maximum_stats is {stat name: (value, mode)}: absolute keeps the stat at most value, truncate stops scoring it above value; crit_hinges are the tiers modify_crit_hinges sets next."""
        lp = self.problem.pulp_lp
        for name in getattr(self, '_maximum_constraints', ()):
            constraint = lp.constraints.pop(name, None)
            if constraint is not None:
                lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                          if c is not constraint]
        stale = set(getattr(self, '_maximum_variables', ()))
        if stale:
            lp._variables = [v for v in lp._variables if v.name not in stale]
            lp._variable_ids = {key: v for key, v in lp._variable_ids.items()
                                if v.name not in stale}
            for name in stale:
                self.problem.pulp_vars.pop(name, None)
        self._maximum_constraints = []
        self._maximum_variables = []
        self._maximum_rows = []
        self._maximum_big_m = []
        self._truncated_stats = {}
        if not maximum_stats:
            return

        version = getattr(getattr(self, 'structure', None), 'game_version', 'dofus3')
        dependencies = _minimum_dependencies(version)
        weights = objective_values or {}
        for stat in self.stats_list:
            entry = maximum_stats.get(stat.name)
            if not entry:
                continue
            value, mode = entry
            if not _is_number(value) or mode not in MAXIMUM_MODES:
                continue
            bound = _minimum_bound(version, stat.name, value, level)
            if mode == MAXIMUM_ABSOLUTE:
                terms = self._maximum_expression(stat, dependencies)
                name = MAXIMUM_CONSTRAINT % stat.id
                lp.addConstraint(pulp.lpSum(c * v for c, v in terms) <= bound, name)
                self._maximum_constraints.append(name)
                self._maximum_rows.append((stat.name, value, bound, terms, name))
                for exo_name, constraint in self._exo_shown_on_the_sheet(stat, options):
                    lp.addConstraint(constraint, exo_name)
                    self._maximum_constraints.append(exo_name)
                if (stat.id in self._capped_stat_ids and stat.name in self.stat_maximum
                        and bound < self.stat_maximum[stat.name]):
                    self._add_sheet_value_rows(stat)
                continue
            if (weights.get(stat.key) or 0) <= 0:
                continue
            self._add_truncated_rows(stat, bound, bool(crit_hinges) and stat.key == 'ch')
        self._place_maximum_big_m_rows()

    def add_elastic_maximums(self):
        """The absolute maximums turned into ones an excess can break, as [(name, excess, asked, 1 / asked)]; never on a pooled model."""
        lp = self.problem.pulp_lp
        excesses = []
        for number, (name, asked, bound, terms, constraint_name) in enumerate(
                getattr(self, '_maximum_rows', ())):
            constraint = lp.constraints.pop(constraint_name, None)
            if constraint is not None:
                lp.modifiedConstraints = [c for c in lp.modifiedConstraints
                                          if c is not constraint]
            excess = pulp.LpVariable('excess_%d' % number, 0)
            lp.addConstraint(pulp.lpSum(c * v for c, v in terms) - excess <= bound,
                             'elastic_max_%d' % number)
            excesses.append((name, excess, asked, 1.0 / max(abs(asked), 1)))
        self._maximum_rows = []
        return excesses

    def add_elastic_minimums(self, minimum_stats, level):
        """The minimums turned into ones a shortfall can make up, as [(name, shortfall, asked, 1 / asked)]; never on a pooled model, ValueError when a minimum has no variable."""
        lp = self.problem.pulp_lp
        self.modify_minimum_stat_constraints({}, level)
        setup = getattr(self, '_dracorune_setup', None)
        if setup and setup[0]:
            self._rebuild_rune_terms(setup[0], setup[1], for_minimums=True)
        version = getattr(getattr(self, 'structure', None), 'game_version', 'dofus3')
        dependencies = _minimum_dependencies(version)

        def lp_variable(category, name):
            stat = self.structure.get_stat_by_name(name)
            if stat is None:
                return None
            key = stat.id if category == 'stat' else 'capped_%s' % stat.key
            return self.problem.pulp_vars.get(
                '%s_%s' % (category, str(key).replace(' ', '_').replace('-', '_')))

        wanted = []
        for stat in self.stats_list:
            asked = minimum_stats.get(stat.name)
            if not _is_number(asked):
                continue
            names, multipliers = dependencies.get(stat.name, [[], []])
            terms = [(1, lp_variable('stat', stat.name))] + [
                (multiplier, lp_variable('stat', name))
                for name, multiplier in zip(names, multipliers)]
            wanted.append((stat.name, asked, _minimum_bound(version, stat.name, asked, level), terms))
        advanced = minimum_stats.get('adv_mins') or {}
        for stat in self.structure.get_adv_mins():
            asked = advanced.get(stat['name'])
            if not _is_number(asked):
                continue
            is_percent_resist_sum = all(name.strip().startswith('%') and name.strip().endswith('Resist')
                                        for name in stat['stats'])
            category = 'capped_resist' if is_percent_resist_sum else 'stat'
            wanted.append((stat['name'], asked, asked,
                           [(1, lp_variable(category, name)) for name in stat['stats']]))

        unread = [name for name, _asked, _bound, terms in wanted
                  if any(variable is None for _multiplier, variable in terms)]
        if unread:
            raise ValueError('no solver variable behind the minimums %s' % ', '.join(unread))
        shortfalls = []
        for number, (name, asked, bound, terms) in enumerate(wanted):
            shortfall = pulp.LpVariable('shortfall_%d' % number, 0)
            lp.addConstraint(pulp.lpSum(multiplier * variable for multiplier, variable in terms)
                             + shortfall >= bound, 'elastic_%d' % number)
            shortfalls.append((name, shortfall, asked, 1.0 / max(abs(asked), 1)))
        return shortfalls

    def minimise_shortfall(self, shortfalls):
        """The objective becomes the weighted shortfall, minimised; see hold_shortfall."""
        self._shortfall_objective = list(shortfalls)
        self.write_objective_function(self.input['objective_values'], self.input['char_level'])

    def hold_shortfall(self, shortfalls, ceiling):
        """Keeps the weighted shortfall at ceiling and goes back to the build's own objective."""
        self.problem.pulp_lp.addConstraint(
            pulp.lpSum(weight * variable for _name, variable, _asked, weight in shortfalls)
            <= ceiling * (1 + 1e-6) + 1e-6, 'elastic_hold')
        self._shortfall_objective = None
        self.write_objective_function(self.input['objective_values'], self.input['char_level'],
                                      getattr(self, 'item_terms', None))

    def get_shortfall(self, shortfalls):
        return sum(weight * (variable.varValue or 0)
                   for _name, variable, _asked, weight in shortfalls)

    def run(self, retries=0, change_of=False, warm_start=None, seed=None, gap=0):
        if change_of:
            weights = self.input['objective_values']
            self.input['objective_values'] = dict(weights, vit=weights.get('vit', 0) + 1)
            if (getattr(self, '_dracorune_variables', None)
                    or getattr(self, '_transcendence_variables', None)):
                self._rebuild_rune_terms(*self._dracorune_setup)
            self.write_objective_function(self.input['objective_values'], self.input['char_level'],
                                          getattr(self, 'item_terms', None))
        try:
            start, spent = warm_start, 0.0
            if start is None:
                start, spent = self._runeless_start(seed, gap)
            limit = lpproblem.SOLVER.timeLimit
            left = max(1, limit - spent) if spent and limit else None
            self.problem.run(self._start_with_passives(start), seed, gap, time_limit=left)
        except pulp.PulpSolverError:
            if retries > 0:
                asked = self.input['objective_values']
                try:
                    self.run(retries-1, True, warm_start, seed, gap)
                finally:
                    self._back_to_the_asked_weights(asked, self._start_with_passives(warm_start))
            else:
                raise
        else:
            self._spend_fewest_runes()

    def _back_to_the_asked_weights(self, asked, start):
        """After a retry solved with vit nudged: the asked objective back, and the set's state read under it, never proven."""
        self.input['objective_values'] = asked
        self.write_objective_function(asked, self.input['char_level'],
                                      getattr(self, 'item_terms', None))
        problem = self.problem
        lp = problem.pulp_lp
        problem.best_bound = None
        if lp.sol_status == pulp.LpSolutionOptimal:
            lp.sol_status = pulp.LpSolutionIntegerFeasible
        objective = lp.objective
        problem.objective_value = (pulp.value(objective)
                                   if problem.get_status() == 'Optimal' else None)
        if problem.start_objective is not None and start is not None:
            problem.start_objective = objective.constant + sum(
                coefficient * start.get(variable.name, 0)
                for variable, coefficient in objective.items())

    _RUNELESS_START_SHARE = 1 / 3.0

    def _rune_columns(self):
        names = list(getattr(self, 'dracorune_columns', None) or {}) + list(
            getattr(self, 'transcendence_columns', None) or {})
        return [self.problem.pulp_vars[name] for name in names if name in self.problem.pulp_vars]

    def _runeless_start(self, seed, gap):
        """(values, seconds) of a solve with only the forced runes, its set being a start for the rune solve; values is None when it found none."""
        columns = self._rune_columns()
        if not columns:
            return None, 0.0
        limit = lpproblem.SOLVER.timeLimit
        share = max(1, limit * self._RUNELESS_START_SHARE) if limit else None
        bounds = [(column, column.upBound) for column in columns]
        started = time.monotonic()
        values = None
        try:
            for column, _bound in bounds:
                column.upBound = column.lowBound or 0
            self.problem.run(None, seed, gap, time_limit=share)
            if self.problem.get_status() == 'Optimal':
                values = {name: number for name, number in self.problem.get_result().items()
                          if number}
        except pulp.PulpSolverError:
            logger.exception('The runeless solve failed, the rune solve starts without a set')
        finally:
            for column, bound in bounds:
                column.upBound = bound
        return values, time.monotonic() - started

    _FEWEST_RUNES_SECONDS = 10
    _HELD_PREFIXES = ('x_', 'p_', 'stat_point_', 'exo_')

    def _spend_fewest_runes(self):
        """Solves again for the fewest runes at the score, items, points and exos just found; the status, gap and bound stay the first solve's.

        A rune column costs nothing in the objective, so sets that differ only by
        runes tie and CBC returns any of them. The score row gives up at most
        max(1e-6, 1e-9 * |score|), CBC's float noise: stats and runes are integers
        and the setup panel rounds weights to whole numbers, so sets whose scores
        really differ are at least 1 apart. The new set is taken only when it holds
        every row, keeps that score and uses fewer runes.
        """
        problem = self.problem
        names = list(getattr(self, 'dracorune_columns', None) or {}) + list(
            getattr(self, 'transcendence_columns', None) or {})
        columns = [problem.pulp_vars[name] for name in names if name in problem.pulp_vars]
        if not columns or problem.get_status() != 'Optimal':
            return
        used = sum(int(round(column.varValue or 0)) for column in columns)
        owed = sum(int(column.lowBound or 0) for column in columns)
        lp = problem.pulp_lp
        objective = lp.objective
        if not isinstance(objective, pulp.LpAffineExpression):
            return
        best = objective.value()
        if used - owed < 2 or best is None or not self._solution_holds(()):
            return
        margin = max(self._WASTED_RUNE_TOLERANCE, 1e-9 * abs(best))
        variables = lp.variables()
        values = {variable: variable.varValue for variable in variables}
        held = {variable: (variable.lowBound, variable.upBound) for variable in variables
                if variable.name.startswith(self._HELD_PREFIXES) and variable.varValue is not None}
        state = (problem.objective_value, problem.best_bound, problem.start_objective,
                 problem.start_accepted, problem.gap, lp.status, lp.sol_status)
        row = 'fewest_runes_score'
        fewer = False
        try:
            for variable in held:
                variable.lowBound = variable.upBound = round(variable.varValue)
            lp.addConstraint(objective >= best - margin, row)
            lp.setObjective(-pulp.lpSum(columns))
            problem.run({variable.name: value for variable, value in values.items()
                         if value is not None}, time_limit=self._FEWEST_RUNES_SECONDS)
            fewer = (problem.get_status() == 'Optimal'
                     and sum(int(round(column.varValue or 0)) for column in columns) < used)
        except pulp.PulpSolverError:
            logger.exception('The fewest runes pass failed, the first set is kept')
        finally:
            dropped = lp.constraints.pop(row, None)
            if dropped is not None:
                lp.modifiedConstraints = [one for one in lp.modifiedConstraints
                                          if one is not dropped]
            for variable, bounds in held.items():
                variable.lowBound, variable.upBound = bounds
            lp.setObjective(objective)
            (problem.objective_value, problem.best_bound, problem.start_objective,
             problem.start_accepted, problem.gap, lp.status, lp.sol_status) = state
        score = objective.value() if fewer else None
        if score is not None and score >= best - margin and self._solution_holds(()):
            problem.objective_value = max(best, score)
            return
        for variable, value in values.items():
            variable.varValue = value

    def _start_with_passives(self, warm_start):
        """The start with each passive column set from its sources, as a start stored before those columns existed lacks them."""
        if warm_start is None:
            return None
        start = dict(warm_start)
        for spell_id, sources in getattr(self, '_passive_sources', {}).items():
            worn = any(start.get('%s_%s' % (category, key), 0) >= 0.5 for category, key in sources)
            start['%s_%s' % (PASSIVE_PREFIX, spell_id)] = 1 if worn else 0
        return start

    def get_result_string(self):
        if self.problem.get_status() == 'Infeasible':
            return 'Infeasible'
        
        result = ''
        
        lp_vars = self.problem.get_result()
        grouped_vars = {}
        for k, v in lp_vars.items():
            prefix, suffix = k.split('_', 1)
            group = grouped_vars.setdefault(prefix, {})
            group[suffix] = v
                
        result += ', '.join(grouped_vars) + '\n\n'
        
        result += 'Sets:\n'
        for k, v in grouped_vars['ss'].items():
            if v > 0:
                set_id, number_of_pieces = k.rsplit('_', 1)
                set_id = int(set_id)
                number_of_pieces = int(number_of_pieces) - 1
                if number_of_pieces > 1:
                    result += ('%s (%d pieces)\n' % (self.structure.get_set_by_id(set_id).name, number_of_pieces))
        result += '\nStats:\n'
        for stat in self.stats_list:
            result += '%s: %d\n' % (stat.name, grouped_vars['stat'][str(stat.id)])

        result += '\nGear:\n'
        for k, v in grouped_vars['x'].items():
            for _ in range(int(v)):
                result += self.structure.get_item_by_id(int(k)).name + '\n'
        return result
        
    def get_stats(self):
        lp_vars = self.problem.get_result()
        
        stats = {}
        for stat in self.main_stats_list: 
            stats[stat.key] = 0
            for i in range(0,6):
                sanitized_id = str(stat.id).replace(' ', '_').replace('-', '_')
                stats[stat.key] += int(lp_vars['stat_point_statpoint_%d_%s' % (i, sanitized_id)])
                #print '%s: tier %d - %d' % (stat.name, i, lp_vars['stat_point_statpoint_%d_%s' % (i, sanitized_id)])
                #if i < 5:                
                #    print 'y %s: tier %d - %d' % (stat.name, i, lp_vars['stat_point_max_statpointmax_%d_%s' % (i, sanitized_id)])
        return stats
        
    def get_result_minimal(self):
        item_id_list = []
   
        lp_vars = self.problem.get_result()
        grouped_vars = {}
        for k, v in lp_vars.items():
            prefix, suffix = k.split('_', 1)
            group = grouped_vars.setdefault(prefix, {})
            group[suffix] = v
        
        for k, v in grouped_vars['x'].items():
            for _ in range(int(v)):
                item = int(k)
                item_id_list.append(item)
                
        result = ModelResultMinimal.from_item_id_list(item_id_list, self.input, self.get_stats())
        if self._exo_per_item:
            result.exo_assumed = self._assumed_exos(grouped_vars)
        dracorunes, transcendences = self.useful_rune_choices(
            self.chosen_dracorunes(), self.chosen_transcendences())
        if dracorunes:
            result.place_dracorunes(dracorunes)
        picks = self.transcendence_picks(transcendences, item_id_list)
        exos = self.placed_exo_picks(item_id_list) if self._exos_placed else None
        if picks or exos is not None:
            result.place_transcendences(picks, exos)
        return result

    def _assumed_exos(self, grouped_vars):
        """{stat key: exos the solver counted beyond the owned ones worn}."""
        worn = {int(k) for k, v in grouped_vars['x'].items() if v and round(v) > 0}
        carriers = getattr(self, '_exo_carriers', None) or {}
        exos = grouped_vars.get('exo', {})
        assumed = {}
        for stat in self.stats_list:
            if stat.key in self._EXO_STAT_KEYS:
                counted = int(round(exos.get(str(stat.id)) or 0))
                owned = len(carriers.get(stat.key, set()) & worn)
                assumed[stat.key] = max(counted - owned, 0)
        return assumed

    def get_solved_status(self):
        return self.problem.get_status()

    def get_candidate_pool(self):
        """{type name: items the solver could pick}. Call before return_model."""
        pool = {}
        for item in self.items_list:
            level = self.restrictions.level_constraints.get(item.id)
            forbidden = self.restrictions.forbidden_items_constraints.get(item.id)
            if level is None or forbidden is None:
                continue
            # PuLP stores a <= constraint's right hand side negated.
            if -level.constant <= 0 or -forbidden.constant <= 0:
                continue
            type_name = self.structure.get_type_name_by_id(item.type)
            pool[type_name] = pool.get(type_name, 0) + 1
        return pool

    def get_solution_status(self):
        """"Optimal Solution Found" or "Solution Found", see LpProblem2.get_solution_status."""
        return self.problem.get_solution_status()

    def solution_is_proven(self):
        return self.problem.solution_is_proven()

    def search_finished(self):
        return self.problem.search_finished()

    def get_search_state(self):
        """See LpProblem2.get_search_state. Call before return_model."""
        return self.problem.get_search_state()


def effect_terms_without_a_table(structure, weights, level):
    """{item id: objective term} of the item effects the solver counts on a version with no effect table."""
    terms = {}

    def add(_category, item_id, term):
        terms[item_id] = terms.get(item_id, 0) + term

    model = Model.__new__(Model)
    model.structure, model.problem = structure, SimpleNamespace(add_to_of=add)
    model.add_weird_item_weights_to_objective_funcion(weights, level)
    return terms


class ModelInput(object):

    def __init__(self, char_level, base_stats_by_attr, minimum_stats, locked_equips,
                 forbidden_equips, objective_values, options, char_class,
                 stat_points_to_distribute, empty_slot_types=None, stat_overrides=None,
                 modifier_values=None, modifier_overlaps=None, gender=None,
                 char_name=None, item_terms=None, crit_hinges=None, gap=0,
                 maximum_stats=None, range_hinges=None, point_caps=None, aim=None):
        self.char_level = char_level
        self.base_stats_by_attr = base_stats_by_attr
        self.minimum_stats = minimum_stats
        self.locked_equips = locked_equips
        self.forbidden_equips = forbidden_equips
        self.objective_values = objective_values
        self.options = options
        self.char_class = char_class
        self.stat_points_to_distribute = stat_points_to_distribute
        self.empty_slot_types = empty_slot_types or []
        self.stat_overrides = stat_overrides or {}
        # Spell modifiers of the pieces, see Model.modify_spell_modifier_terms
        self.modifier_values = modifier_values or {}
        self.modifier_overlaps = modifier_overlaps or {}
        # Sex (0 male, 1 female) and character name some pieces ask for, None is not checked
        self.gender = gender
        self.char_name = char_name
        # {item id: objective term} added to what the weights give
        self.item_terms = item_terms or {}
        # ((crit breakpoint, drop in the weight above it), ...), see Model.modify_crit_hinges
        self.crit_hinges = tuple(tuple(hinge) for hinge in crit_hinges or ())
        self.gap = gap or 0
        # {stat name: (value, mode)}, see Model.modify_maximum_stats
        self.maximum_stats = dict(maximum_stats or {})
        # ((total range, value), ...), see Model.modify_range_hinges
        self.range_hinges = tuple(tuple(hinge) for hinge in range_hinges or ())
        # {stat key: most characteristic value the distributed points may give}
        self.point_caps = {key: int(cap) for key, cap in (point_caps or {}).items()
                           if cap is not None}
        # What the weights are aimed at, with its key_parts(); the model reads only the weights
        self.aim = aim

    def _point_cap_items(self):
        return tuple(sorted((getattr(self, 'point_caps', None) or {}).items()))

    def _maximum_items(self):
        return sorted((name, tuple(entry))
                      for name, entry in (getattr(self, 'maximum_stats', None) or {}).items())

    def _rune_keys(self):
        """(options without the rune options, the key parts of those that are on, Dracorunes first)."""
        from fashionistapulp.structure import get_current_game_version
        options = getattr(self, 'options', None)
        if not isinstance(options, dict):
            return options, []
        version = get_current_game_version()
        stripped = set()
        parts = []
        if 'dracorunes' in options:
            stripped |= {'dracorunes', DRACORUNE_LOCKS}
            count = dracorune_count(options)
            signature = dracorune_signature(version) if count else None
            if signature is not None:
                part = ['dracorunes', count, signature]
                locks = options.get(DRACORUNE_LOCKS)
                if locks and isinstance(locks, dict):
                    part.append(sorted(locks.items(), key=repr))
                parts.append(part)
        if TRANSCENDENCE_OPTION in options:
            stripped.add(TRANSCENDENCE_OPTION)
            count = transcendence_count(options)
            signature = transcendence_signature(version) if count else None
            if signature is not None:
                parts.append([TRANSCENDENCE_OPTION, count, signature, TRANSCENDENCE_KEY_REVISION])
        if EXO_PLACEMENT_OPTION in options:
            stripped.add(EXO_PLACEMENT_OPTION)
        if version in TRANSCENDENCE_VERSIONS and not get_game_version(version).exo_per_item:
            if exos_global(options):
                parts.append(['exo global', EXO_PLACEMENT_KEY_REVISION])
            elif any(options.get(option) is True for _key, option in EXO_OPTIONS):
                parts.append(['exo placement', EXO_PLACEMENT_KEY_REVISION])
        if stripped:
            options = {key: value for key, value in options.items() if key not in stripped}
        return options, parts

    def _barred_to_the_wearer(self):
        """The pieces the sex and name rule out, None when neither is checked."""
        gender = getattr(self, 'gender', None)
        char_name = getattr(self, 'char_name', None)
        if gender is None and char_name is None:
            return None
        from fashionistapulp.structure import get_structure
        return get_structure().barred_to_the_wearer(gender, char_name)

    def get_old_input(self):
        old_input = {'char_level': self.char_level,
                     'base_stats_by_attr': self.base_stats_by_attr,
                     'minimum_stats': self.minimum_stats,
                     'locked_equips': self.locked_equips,
                     'forbidden_equips': self.forbidden_equips,
                     'objective_values': self.objective_values,
                     'options': self.options,
                     'origin': 'generated'}
        if getattr(self, 'maximum_stats', None):
            old_input['maximum_stats'] = dict(self.maximum_stats)
        return old_input

    def cache_key(self):
        """Same in every process, unlike __hash__ (str hashes are randomised)."""
        from fashionistapulp.structure import get_current_game_version
        minimum_stats = dict(self.minimum_stats or {})
        adv_mins = minimum_stats.pop('adv_mins', None)
        options, rune_parts = self._rune_keys()
        parts = [
            get_current_game_version(),
            self.char_level,
            self.base_stats_by_attr,
            minimum_stats,
            adv_mins,
            self.locked_equips,
            sorted(self.forbidden_equips or [], key=repr),
            self.objective_values,
            options,
            self.char_class,
            self.stat_points_to_distribute,
            sorted(self.empty_slot_types or [], key=repr),
            self.stat_overrides,
        ]
        # Left out when empty so older keys still match
        if getattr(self, 'modifier_values', None):
            parts.append(self.modifier_values)
            parts.append(getattr(self, 'modifier_overlaps', None) or {})
        barred = self._barred_to_the_wearer()
        if barred:
            parts.append(['barred to the wearer', barred])
        item_terms = getattr(self, 'item_terms', None)
        if item_terms:
            parts.append(item_terms)
        crit_hinges = getattr(self, 'crit_hinges', None)
        if crit_hinges:
            parts.append(['crit hinges', crit_hinges])
        range_hinges = getattr(self, 'range_hinges', None)
        if range_hinges:
            parts.append(['range hinges', range_hinges])
        gap = getattr(self, 'gap', 0)
        if gap:
            parts.append(['gap', gap])
        maximums = self._maximum_items()
        if maximums:
            parts.append(['maximums', maximums])
        point_caps = self._point_cap_items()
        if point_caps:
            parts.append(['point caps', point_caps])
        aim = getattr(self, 'aim', None)
        if aim is not None:
            parts.append(['aim', aim.key_parts()])
        parts.extend(rune_parts)
        return _stable_digest(parts)

    def __hash__(self, *args, **kwargs):
        # DatabaseSolutionMemory keys its cache by this hash, so it must include the game version.
        from fashionistapulp.structure import get_current_game_version
        overrides_key = frozenset(
            (item_id, frozenset(stats.items()))
            for item_id, stats in self.stat_overrides.items()
        )
        options, rune_parts = self._rune_keys()
        key = (get_current_game_version(),
               self.char_level,
               freeze(self.base_stats_by_attr),
               frozenset([p for p in list(self.minimum_stats.items()) if p[0] != 'adv_mins']),
               freeze(self.minimum_stats.get('adv_mins')),
               freeze(self.locked_equips),
               frozenset(self.forbidden_equips),
               freeze(self.objective_values),
               freeze(options),
               self.char_class,
               self.stat_points_to_distribute,
               frozenset(self.empty_slot_types),
               overrides_key)
        modifier_values = getattr(self, 'modifier_values', None)
        if modifier_values:
            key += tuple(frozenset((item_id, freeze(per_ap)) for item_id, per_ap in terms.items())
                         for terms in (modifier_values,
                                       getattr(self, 'modifier_overlaps', None) or {}))
        barred = self._barred_to_the_wearer()
        if barred:
            key += (frozenset(barred),)
        item_terms = getattr(self, 'item_terms', None)
        if item_terms:
            key += (freeze(item_terms),)
        crit_hinges = getattr(self, 'crit_hinges', None)
        if crit_hinges:
            key += (('crit hinges', tuple(crit_hinges)),)
        range_hinges = getattr(self, 'range_hinges', None)
        if range_hinges:
            key += (('range hinges', tuple(range_hinges)),)
        gap = getattr(self, 'gap', 0)
        if gap:
            key += (('gap', gap),)
        maximums = self._maximum_items()
        if maximums:
            key += (('maximums', tuple(maximums)),)
        point_caps = self._point_cap_items()
        if point_caps:
            key += (('point caps', point_caps),)
        aim = getattr(self, 'aim', None)
        if aim is not None:
            key += (('aim', aim.key_parts()),)
        for part in rune_parts:
            if part[0] == 'dracorunes':
                key += (('dracorunes', part[1], tuple(part[2]))
                        + tuple(tuple(tuple(pair) for pair in locks) for locks in part[3:]),)
            else:
                key += (tuple(part),)
        return key.__hash__()

def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _canonical(value):
    """value with dicts and sets sorted, for a stable digest."""
    if isinstance(value, dict):
        return ['d', sorted(([_canonical(k), _canonical(v)]
                             for k, v in value.items()), key=repr)]
    if isinstance(value, (set, frozenset)):
        return ['s', sorted((_canonical(v) for v in value), key=repr)]
    if isinstance(value, (list, tuple)):
        return ['l', [_canonical(v) for v in value]]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return ['r', repr(value)]


def _stable_digest(value):
    """Signed 64-bit digest (SolutionMemory keys on a BigIntegerField)."""
    payload = json.dumps(_canonical(value), sort_keys=True,
                         separators=(',', ':'), ensure_ascii=True)
    return int.from_bytes(hashlib.sha256(payload.encode('ascii')).digest()[:8],
                          'big', signed=True)


def freeze(d):
    if d is None:
        return None
    else:
        return frozenset(list(d.items()))
