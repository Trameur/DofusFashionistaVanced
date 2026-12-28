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

from collections import Counter
import logging
from django.utils.translation import gettext as _

from .exo_options import EXO_OPTIONS, exo_count, exo_per_item
from .game_versions import get_game_version, main_game
from .dofus_constants import (ALL_TYPE_NAMES, TYPE_NAME_TO_SLOT, TYPE_NAME_TO_SLOT_NUMBER,
                             BASE_STATS, STAT_KEY_TO_NAME, NEUTRAL,
                             SLOT_NAME_TO_TYPE, slots_for)
from . import weapon_forge
from .dracorune_terms import is_eligible as takes_a_dracorune
from .dracorunes import (load_runes, moves as dracorune_moves, rune_name as dracorune_name,
                         rune_of, variants as dracorune_variants)
from .item_flags import flag_lines
from .spell_text import fold_spell_blocks
from .structure import get_structure, get_current_game_version
from .temporix import as_worn, is_on as temporix_is_on, temporix_only_item_ids
from .translation import get_supported_language
from .transcendence import load_runes as load_transcendence_runes
from .transcendence_terms import copy_takes_rune, dracorune_kind, rune_allowed_on, rune_fits
from .violation import Violation
from fashionistapulp.dofus_constants import (STAT_NAME_TO_KEY,
                                             get_stat_maximum, percent_resist_cap)

RELEVANT_INPUT = ['options', 'base_stats_by_attr', 'char_level', 'origin']

logger = logging.getLogger(__name__)


def exo_points_shown(options, worn_exos):
    """The stat keys the page adds one exo point to on a version without exos per piece."""
    shown = set()
    if options.get('ap_exo') or 'ap' in worn_exos:
        shown.add('ap')
    if ('range_exo' in options and options['range_exo']) or 'range' in worn_exos:
        shown.add('range')
    if options.get('mp_exo') is True or 'mp' in worn_exos:
        shown.add('mp')
    return shown


def sets_equipped_text(cap):
    """"Number of sets equipped < 2" for a cap of 1."""
    return _('Number of sets equipped < %(limit)s') % {'limit': cap + 1}


def or_conditions_text(branches):
    """"AP < 12 or MP < 6": a branch holds when all its gates do, a piece needs one branch."""
    structure = get_structure()

    def gate_text(stat_key, is_max, value):
        label = _(structure.get_stat_by_key(stat_key).name)
        return ('%s < %d' % (label, value + 1) if is_max
                else '%s > %d' % (label, value - 1))

    return (' %s ' % _('or')).join(
        ', '.join(gate_text(*gate) for gate in gates) for gates in branches)


def wisdom_per_ap_mp_dodge_point(game_version):
    """Wisdom behind one point of AP/MP dodge and of AP/MP reduction."""
    return 4 if main_game(game_version) == 'retro' else 10


def characteristic_passives(game_version):
    """(stat, characteristic, points per step, gain) for Dodge, Lock, Prospecting, Pods."""
    if main_game(game_version) == 'touch':
        return (('dodge', 'cha', 10, 1), ('lock', 'agi', 10, 1))
    return (('dodge', 'agi', 10, 1), ('lock', 'agi', 10, 1),
            ('pp', 'cha', 10, 1), ('pod', 'str', 1, 5))


def level_prospecting(game_version, level):
    """Prospecting from the level alone, a third of it on Touch."""
    return level // 3 if main_game(game_version) == 'touch' else 0


class ModelResultMinimal():

    # {stat key: exos to forge}, from a Retro solve; older pickles lack it
    exo_assumed = None
    # Older pickles lack it: their option counted the owned exos worn
    exo_option_tops_owned = False
    # {slot: (item id, variant key)} of the draconized pieces; older pickles lack it
    dracorunes = None
    transcendences = None
    # {slot: (item id, stat key)} of the exos a solve placed; None where the options give the points
    placed_exos = None

    def __init__(self, item_per_slot, input_, stats):
        self.item_per_slot = item_per_slot
        self.input = input_
        self.stats = stats
        self.exo_option_tops_owned = True

    @classmethod
    def from_item_id_list(cls, item_id_list, input_, stats):
        structure = get_structure()
        
        # Determine locked slots that were honored. They might not have been if
        # the locked item is now removed, for example.
        locked_slots = {}
        item_id_list_left = list(item_id_list)
        for locked_slot, locked_id in input_['locked_equips'].items():
            for variation in structure.get_items_by_or_id(locked_id):
                if variation is not None and variation.id in item_id_list_left:
                    item_id_list_left.remove(variation.id)
                    locked_slots[locked_slot] = variation.id
                    break
        
        item_per_slot = {}
        kept_empty = set(input_.get('empty_slots') or ()) - set(locked_slots)
        open_slots = set(slots_for(get_current_game_version())) - kept_empty
        for item_id in item_id_list:
            item = structure.get_item_by_id(item_id)
            if item is None:
                logger.warning('Missing item in structure for item_id=%s', item_id)
                continue
            item_type = structure.get_type_name_by_id(item.type)
        
            # Define slot
            slot = None
            for open_slot in open_slots:
                if locked_slots.get(open_slot, None) == item.id:
                    slot = open_slot
                    break
            if slot is None:
                slot = TYPE_NAME_TO_SLOT[item_type]
                slot_number = TYPE_NAME_TO_SLOT_NUMBER[item_type]
                if slot_number > 1:
                    for i in range(1, slot_number + 1):
                        candidate_slot = "%s%d" % (slot, i)
                        if (candidate_slot in open_slots
                            and not locked_slots.get(candidate_slot, None)):
                            slot = candidate_slot
                            break
                        
            item_per_slot[slot] = item.id
            open_slots.remove(slot)
        return cls(item_per_slot, {k: input_[k] for k in input_ if k in RELEVANT_INPUT}, stats)

    @classmethod
    def from_model_result(cls, model_result):
        item_per_slot = {}
        for slot in slots_for(get_current_game_version()):
            item_found = [i for i in model_result.item_list if i.slot == slot]
            if item_found:
                item_per_slot[slot] = item_found[0].id
            else:
                item_per_slot[slot] = None
                
        input_ = model_result.input
        stats = model_result.get_stats()
        minimal = cls(item_per_slot, {k: input_[k] for k in input_ if k in RELEVANT_INPUT}, stats)
        minimal.exo_assumed = getattr(model_result, 'exo_assumed', None)
        minimal.exo_option_tops_owned = getattr(model_result, 'exo_option_tops_owned', True)
        if getattr(model_result, 'dracorunes', None):
            minimal.dracorunes = model_result.dracorunes
        if getattr(model_result, 'transcendences', None):
            minimal.transcendences = model_result.transcendences
        minimal.placed_exos = getattr(model_result, 'placed_exos', None)
        return minimal

    def place_additions(self, dracorunes, picks, exos, locks):
        """Places what place_dracorunes and place_transcendences take, each addition of locks {option: {slot: value}} on its own slot when every other still finds one."""
        pinned = {name: found if isinstance(found, dict) else {} for name, found in locks.items()}
        pins, last_first = {}, False
        if any(pinned.values()):
            def placed(order):
                self.place_dracorunes(dracorunes, order[0].get('dracorune_locks'), order[1])
                _owner, _entries, unplaced, kept = self._matched(picks, exos, order[0])
                return -len(unplaced), kept
            pins, last_first = max([(pinned, False), (pinned, True), ({}, False)], key=placed)
        self.place_dracorunes(dracorunes, pins.get('dracorune_locks'), last_first)
        if picks or exos is not None:
            self.place_transcendences(picks, exos, pins)

    def place_dracorunes(self, runes, locked=None, last_first=False):
        """runes is [(item id, variant key)] per copy: each takes the slot locked {slot: variant key} gives it, else the next slot of its item, or the last one with last_first."""
        placed = {}
        slots = slots_for(get_current_game_version())
        left = sorted(runes, key=repr)
        for slot, key in sorted((locked or {}).items(), key=repr):
            entry = (self.item_per_slot.get(slot), key)
            if entry in left:
                left.remove(entry)
                placed[slot] = entry
        if last_first:
            slots = slots[::-1]
        for item_id, key in left:
            slot = next((slot for slot in slots
                         if self.item_per_slot.get(slot) == item_id and slot not in placed),
                        None)
            if slot is None:
                logger.warning('No slot holds item %s for its dracorune %s', item_id, key)
                continue
            placed[slot] = (item_id, key)
        self.dracorunes = placed or None

    def place_transcendences(self, picks, exos=None, locks=None):
        """picks is [(ids of the worn members that fit, rune id, stat key)]: each rune takes its own slot holding one of those ids, whose Dracorune leaves the stat alone; exos is [(ids, stat key)], each exo taking its own slot too; an addition of locks keeps its slot; returns the picks and exos left unplaced."""
        owner, entries, unplaced, _kept = self._matched(picks, exos, locks or {})
        for pick in unplaced:
            logger.error('No worn piece can take the %s on %s',
                         'exo' if len(pick) == 2 else 'transcendence rune %s' % pick[1], pick[-1])
        self.transcendences = {slot: (self.item_per_slot[slot], entries[index][1])
                               for slot, index in owner.items() if index < len(picks)} or None
        if exos is not None:
            self.placed_exos = {slot: (self.item_per_slot[slot], entries[index][1])
                                for slot, index in owner.items() if index >= len(picks)}
        return unplaced

    def _matched(self, picks, exos, locks):
        """({slot: index of its entry}, the picks then the exos, those left out, how many locks hold)."""
        ordered = sorted(picks, key=lambda pick: (pick[1], sorted(pick[0])))
        exo_picks = sorted(exos or (), key=lambda pick: (pick[1], sorted(pick[0])))
        slots = slots_for(get_current_game_version())
        held = self.dracorunes or {}
        options = []
        for ids, _rune_id, stat_key in ordered:
            options.append([
                slot for slot in slots
                if self.item_per_slot.get(slot) in ids
                and rune_allowed_on(dracorune_kind(held[slot][1]) if slot in held else None,
                                    stat_key)])
        for ids, _stat_key in exo_picks:
            options.append([slot for slot in slots if self.item_per_slot.get(slot) in ids])
        entries = ordered + exo_picks
        pinned = set()
        for name, first, last in (('transcendence_locks', 0, len(ordered)),
                                  ('exo_locks', len(ordered), len(entries))):
            for slot, value in sorted((locks.get(name) or {}).items(), key=repr):
                index = next((index for index in range(first, last) if index not in pinned
                              and entries[index][1] == value and slot in options[index]), None)
                if index is not None:
                    pinned.add(index)
                    options = [[slot] if number == index else [other for other in found if other != slot]
                               for number, found in enumerate(options)]
        owner = {}

        def augment(index, seen):
            free = next((slot for slot in options[index] if slot not in owner), None)
            if free is not None:
                owner[free] = index
                return True
            for slot in options[index]:
                if slot in seen:
                    continue
                seen.add(slot)
                if slot not in owner or augment(owner[slot], seen):
                    owner[slot] = index
                    return True
            return False

        unplaced = []
        for index, pick in enumerate(entries):
            if not augment(index, set()):
                unplaced.append(pick)
        return owner, entries, unplaced, len(pinned)

    @classmethod
    def generate_empty_solution(cls, input_):
        input_['origin'] = 'from_scratch'
        item_per_slot = {}
        for slot in slots_for(get_current_game_version()):
            item_per_slot[slot] = None
        return cls(item_per_slot,
                   {k: input_[k] for k in input_ if k in RELEVANT_INPUT},
                   None)
    
    def update_base_stats(self, stats, scrolled):
        #if self.input.get('origin', None) == 'from_scratch':
        self.stats = {}
        for stat in stats:
            self.stats[STAT_NAME_TO_KEY[stat]] = stats[stat]
        
        for stat in scrolled:
            self.input.get('base_stats_by_attr')[stat] = scrolled[stat]

# Mount ids are MOUNT_ID_OFFSET + ankama_id, old builds can hold the bare id
MOUNT_ID_OFFSET = 1000000


def get_item_in_slot(structure, item_id, slot):
    """The item a stored build meant for this slot, or None."""
    item = structure.get_item_by_id(item_id)
    if item is not None:
        return item
    if not isinstance(item_id, int):
        return None
    moved = structure.get_item_by_id(item_id + MOUNT_ID_OFFSET)
    if moved is None:
        return None
    if structure.get_type_name_by_id(moved.type) != SLOT_NAME_TO_TYPE.get(slot):
        return None
    return moved


def _readable_runes():
    version = get_current_game_version()
    try:
        return load_runes(version)
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        logger.exception('The runes file of %s cannot be read, its draconized pieces show as base items', version)
        return None


def _dracorune_in_slot(slot, item, wanted, runes):
    """(variant key, runes) when the slot still holds the item its saved rune was on, else None."""
    if wanted is None:
        return None
    try:
        item_id, key = wanted
    except (TypeError, ValueError):
        logger.warning('Unreadable dracorune %r in slot %s, shown without it', wanted, slot)
        return None
    structure = get_structure()
    if (item is None or item.id != item_id or runes is None
            or not takes_a_dracorune(item, structure, runes)):
        logger.warning('Slot %s no longer holds item %s for its dracorune %s, shown without it',
                       slot, item_id, key)
        return None
    return key, runes


def _readable_transcendence_runes():
    """{id: rune} of the current version's transcendence runes, None when its file cannot be read."""
    version = get_current_game_version()
    try:
        return {rune['id']: rune for rune in load_transcendence_runes(version)}
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        logger.exception('The transcendence runes file of %s cannot be read, its transcended pieces show without the rune', version)
        return None


def _transcendence_in_slot(slot, item, wanted, runes, dracorune_key):
    """The saved rune when the slot still holds its item, the version still has the rune and the slot's Dracorune leaves its stat alone, else None."""
    if wanted is None:
        return None
    try:
        item_id, rune_id = wanted
    except (TypeError, ValueError):
        logger.warning('Unreadable transcendence rune %r in slot %s, shown without it', wanted, slot)
        return None
    if item is None or item.id != item_id:
        logger.warning('Slot %s no longer holds item %s for its transcendence rune %s, shown without it',
                       slot, item_id, rune_id)
        return None
    if not runes:
        logger.warning('The version has no transcendence runes, slot %s shown without rune %s',
                       slot, rune_id)
        return None
    try:
        rune = runes.get(rune_id)
    except TypeError:
        rune = None
    if rune is None:
        logger.warning('The transcendence rune %s of slot %s is no longer in the runes file, shown without it',
                       rune_id, slot)
        return None
    try:
        blocked = dracorune_key is not None and not rune_allowed_on(dracorune_kind(dracorune_key),
                                                                    rune['stat_key'])
    except (AttributeError, KeyError, TypeError, ValueError):
        logger.warning('Unreadable dracorune %r in slot %s, its transcendence rune %s shown without it',
                       dracorune_key, slot, rune_id)
        return None
    if blocked:
        logger.warning('The dracorune %s of slot %s now blocks the transcendence rune %s, shown without it',
                       dracorune_key, slot, rune_id)
        return None
    return rune


def model_result_from_minimal(minimal, stat_overrides=None, forge_choice=None):
    structure = get_structure()
    saved_runes = getattr(minimal, 'dracorunes', None) or {}
    runes = _readable_runes() if saved_runes else None
    saved_transcendences = getattr(minimal, 'transcendences', None) or {}
    if not isinstance(saved_transcendences, dict):
        saved_transcendences = {}
    transcendence_runes = (_readable_transcendence_runes()
                           if saved_transcendences else None)
    if hasattr(minimal, 'stats'):
        result = ModelResult(minimal.input, minimal.stats)
    else:
        result = ModelResult(minimal.input)
    result.forge_choice = forge_choice
    result.exo_assumed = getattr(minimal, 'exo_assumed', None)
    result.exo_option_tops_owned = getattr(minimal, 'exo_option_tops_owned', False)
    saved_exos = getattr(minimal, 'placed_exos', None)
    result.exos_are_placed = isinstance(saved_exos, dict)

    for slot, item_id in minimal.item_per_slot.items():
        item = (get_item_in_slot(structure, item_id, slot)
                if item_id is not None else None)
        if item is not None:
            dracorune = _dracorune_in_slot(slot, item, saved_runes.get(slot), runes)
            result.add_item_at_slot(
                item, slot, stat_overrides, dracorune,
                _transcendence_in_slot(slot, item, saved_transcendences.get(slot),
                                       transcendence_runes,
                                       dracorune[0] if dracorune else None))
        else:
            if item_id is not None:
                logger.warning('Missing item in structure for slot=%s item_id=%s', slot, item_id)
            result.add_item_at_slot(None, slot)
    open_slots = []
    for slot in result.open_slots:
        open_slots.append(slot)
    for slot in open_slots:
        result.add_item_at_slot(None, slot)
    if result.exos_are_placed:
        _place_saved_exos(result, saved_exos)
    result.calculate_stats()
    return result


def _place_saved_exos(result, saved):
    """Puts each saved exo back on its piece when its slot still holds it and the piece still has no line of its stat."""
    for result_item in result.item_list:
        entry = saved.get(result_item.slot) if result_item.item_added else None
        if entry is None:
            continue
        try:
            item_id, stat_key = entry
        except (TypeError, ValueError):
            logger.warning('Unreadable exo %r in slot %s, shown without it', entry, result_item.slot)
            continue
        if (item_id != result_item.id or stat_key not in ('ap', 'mp', 'range')
                or result_item.stats.get(stat_key, 0) > 0):
            logger.warning('Slot %s can no longer carry the %s exo of item %s, shown without it',
                           result_item.slot, stat_key, item_id)
            continue
        result_item.assumed_exo = stat_key

class ModelResult():

    exo_assumed = None
    exo_option_tops_owned = True
    # True when each exo point is the one a worn piece carries, see placed_exos
    exos_are_placed = False
    forge_choice = None
    # {stat key: its cap and what the total loses to it}, set by get_stats_total
    stat_caps = None
    # {stat key: exo points worn}, on exo_per_item versions
    exo_points = None
    # The character wearing it; None leaves level, class, sex and name unchecked
    wearer = None

    def __init__(self, input_, stats=None):
        self.input = input_        
        
        self.items = {}
        for type_name in ALL_TYPE_NAMES:
            self.items[type_name] = []
        self.item_list = []
        self.open_slots = set(slots_for(get_current_game_version()))
        
        self.sets = []
        self.one_piece_sets = []
        
        self.stats = stats
                
        self.stats_base = None
        self.stats_gear = None
        self.stats_total = None

    def _worn(self, item, stat_overrides):
        """The piece as this build wears it: shiny on a TemporiX build."""
        options = (self.input or {}).get('options') if isinstance(
            self.input, dict) else None
        # stat_overrides is the whole build's {item id: rolls}
        overridden = (item is not None and bool(stat_overrides)
                      and item.id in stat_overrides)
        return as_worn(item, get_structure(), options, overridden=overridden)

    def add_item_at_slot(self, item, slot, stat_overrides=None, dracorune=None,
                         transcendence=None):
        """dracorune is (variant key, runes data) for a draconized piece, transcendence the rune dict of a transcended one."""
        self._add_result_item_at_slot(
            slot, ModelResultItem(self._worn(item, stat_overrides),
                                  stat_overrides, dracorune, transcendence))

    @property
    def dracorunes(self):
        """{slot: (item id, variant key)} of the draconized pieces worn, or None."""
        runes = {result_item.slot: (result_item.id, result_item.dracorune['key'])
                 for result_item in self.item_list
                 if result_item.item_added and result_item.dracorune}
        return runes or None
        
    @property
    def transcendences(self):
        """{slot: (item id, rune id)} of the transcended pieces worn, or None."""
        runes = {result_item.slot: (result_item.id, result_item.transcendence_rune['id'])
                 for result_item in self.item_list
                 if result_item.item_added and result_item.transcendence_rune}
        return runes or None

    @property
    def placed_exos(self):
        """{slot: (item id, stat key)} of the exos placed on the pieces worn, None where the exo options give the points."""
        if not self.exos_are_placed:
            return None
        return {result_item.slot: (result_item.id, result_item.assumed_exo)
                for result_item in self.item_list
                if result_item.item_added and result_item.assumed_exo}

    def _add_result_item_at_slot(self, slot, result_item):
        result_item.set_slot(slot)
        self.open_slots.discard(slot)

        self.items.setdefault(self._display_type(slot, result_item),
                              []).append(result_item)
        self.item_list.append(result_item)

    @staticmethod
    def _display_type(slot, result_item):
        """The piece's own type, not its slot's (saved builds can mismatch)."""
        if getattr(result_item, 'item_added', False):
            type_name = getattr(result_item, 'type', None)
            if type_name in ALL_TYPE_NAMES:
                return type_name
        return SLOT_NAME_TO_TYPE[slot]

    def _add_set(self, item_set, number_of_items):
        self.sets.append(ModelResultSet(item_set, number_of_items))
        
    def add_all_sets(self, built=None):
        """Reads the sets worn; built keeps the ones already read, by set and number of pieces."""
        self.sets = []
        self.one_piece_sets = []
        structure = get_structure()
        items_of_set = Counter()
        for item in self.item_list:
            if item.item_added:
                items_of_set[item.set] += 1
        for set_number, number_of_items in items_of_set.items():
            if set_number and number_of_items > 1:
                known = built.get((set_number, number_of_items)) if built is not None else None
                if known is not None:
                    self.sets.append(known)
                    continue
                self._add_set(structure.get_set_by_id(set_number), number_of_items)
                if built is not None:
                    built[set_number, number_of_items] = self.sets[-1]
            elif set_number:
                item_set = structure.get_set_by_id(set_number)
                if item_set is not None and item_set.bonus_per_num_items.get(1):
                    self.one_piece_sets.append(ModelResultSet(item_set, 1))
        
    def get_stats(self):
        return self.stats        
        
    def get_stats_base(self):
        if self.stats_base is None:
            if self.stats:
                self.stats_base = {k: self.stats[k]
                                   + self.input['base_stats_by_attr'][STAT_KEY_TO_NAME[k]]
                                   for k in BASE_STATS}
            else:
                self.stats_base = {k: self.input['base_stats_by_attr'][STAT_KEY_TO_NAME[k]]
                                   for k in BASE_STATS}
        return self.stats_base
        
    def get_stats_gear(self):
        if self.stats_gear is None:
            self.stats_gear = {}
            for stat in get_structure().get_stats_list():
                self.stats_gear[stat.key] = 0
            for result_item in self.item_list:
                if result_item.item_added:
                    for stat_key, stat_value in result_item.stats.items():
                        self.stats_gear[stat_key] += stat_value
            for result_set in self.sets + self.one_piece_sets:
                for stat_key, stat_value in result_set.get_bonus().items():
                    self.stats_gear[stat_key] += stat_value
            if exo_per_item(get_current_game_version()):
                for key, points in self._count_exos_per_piece().items():
                    self.stats_gear[key] += points
                return self.stats_gear
            for key in self.exo_keys_counted():
                self.stats_gear[key] += 1
        return self.stats_gear

    def exo_keys_counted(self):
        """The stats given one exo point for the whole build, by an option or a worn piece."""
        worn_exos = set()
        for result_item in self.item_list:
            if result_item.item_added:
                worn_exos.update(getattr(result_item, 'exo_overrides', {}))
                if self.exos_are_placed and result_item.assumed_exo:
                    worn_exos.add(result_item.assumed_exo)
        shown = (worn_exos if self.exos_are_placed
                 else exo_points_shown(self.input['options'], worn_exos))
        return shown - ({'mp'} if self.wears_the_exo_gelano() else set())

    def exo_holders(self):
        """{stat key: the worn piece its one exo point is on}: the exo Gelano, a placed exo, then a piece without a malus first."""
        ranked = {}
        for result_item in self.item_list:
            if not result_item.item_added:
                continue
            for key in getattr(result_item, 'exo_overrides', {}):
                ranked.setdefault(key, []).append(
                    (2 if result_item.stats.get(key, 0) < 0 else 1, result_item))
            if self.exos_are_placed and result_item.assumed_exo:
                ranked.setdefault(result_item.assumed_exo, []).append((0, result_item))
        holders = {key: min(found, key=lambda entry: entry[0])[1] for key, found in ranked.items()}
        if self.wears_the_exo_gelano():
            gelano = get_structure().get_item_by_name('Gelano (#1)')
            holders['mp'] = next(result_item for result_item in self.item_list
                                 if result_item.item_added and result_item.id == gelano.id)
        return holders

    def typed_exos(self, result_item):
        """The exo points typed on a worn piece, without those another piece or an option keeps from its malus."""
        typed = getattr(result_item, 'exo_overrides', None) or {}
        if not typed or exo_per_item(get_current_game_version()):
            return typed
        holders = self.exo_holders()
        by_option = set() if self.exos_are_placed else exo_points_shown(self.input['options'], ())
        return {key: value for key, value in typed.items()
                if result_item.stats.get(key, 0) >= 0
                or (key not in by_option and holders[key] is result_item)}

    def shown_overrides(self, stat_overrides):
        """stat_overrides {item id: {stat id: value}} without the exo points typed_exos leaves out or a placed exo already gives, the others one point above the piece's own value."""
        shown = {item_id: dict(rolls) for item_id, rolls in stat_overrides.items()}
        kept = {(result_item.id, key) for result_item in self.item_list if result_item.item_added
                for key in self.typed_exos(result_item)
                if not (self.exos_are_placed and result_item.assumed_exo == key)}
        structure = get_structure()
        for result_item in self.item_list:
            for key in (getattr(result_item, 'exo_overrides', None) or {}) if result_item.item_added else ():
                rolls = shown.get(result_item.id, {})
                stat_id = structure.get_stat_by_key(key).id
                if (result_item.id, key) not in kept:
                    rolls.pop(stat_id, None)
                elif stat_id in rolls:
                    rolls[stat_id] = min(rolls[stat_id], result_item.stats.get(key, 0) + 1)
        return shown

    def wears_the_exo_gelano(self):
        """Whether the build takes its one MP exo from Gelano (#1) and wears it."""
        if (self.input.get('options') or {}).get('mp_exo') != 'gelano':
            return False
        gelano = get_structure().get_item_by_name('Gelano (#1)')
        return gelano is not None and any(item.item_added and item.id == gelano.id
                                          for item in self.item_list)

    def _count_exos_per_piece(self):
        """One point per exo a worn piece holds, owned or assumed."""
        self.place_assumed_exos()
        self.exo_points = {key: 0 for key, _option in EXO_OPTIONS}
        for result_item in self.item_list:
            if not result_item.item_added:
                continue
            for key in getattr(result_item, 'exo_overrides', {}):
                self.exo_points[key] += 1
            if result_item.assumed_exo:
                self.exo_points[result_item.assumed_exo] += 1
        return self.exo_points

    def place_assumed_exos(self):
        """Puts each exo to forge on a free forgeable piece, AP first, in slot order."""
        options = self.input['options']
        if self.exo_assumed is not None:
            targets = [(key, self.exo_assumed.get(key, 0)) for key, _option in EXO_OPTIONS]
        else:
            owned = Counter()
            if not self.exo_option_tops_owned:
                for result_item in self.item_list:
                    if result_item.item_added:
                        owned.update(getattr(result_item, 'exo_overrides', {}).keys())
            targets = [(key, max(exo_count(options.get(option)) - owned[key], 0))
                       for key, option in EXO_OPTIONS]
        for result_item in self.item_list:
            result_item.assumed_exo = None
        structure = get_structure()
        by_slot = {result_item.slot: result_item for result_item in self.item_list
                   if result_item.item_added}
        free = []
        for slot in slots_for(get_current_game_version()):
            result_item = by_slot.get(slot)
            item = structure.get_item_by_id(result_item.id) if result_item else None
            if (item is not None and item.forgeable
                    and not getattr(result_item, 'exo_overrides', None)
                    and not result_item.holds_an_over()):
                free.append(result_item)
        for key, count in targets:
            for _ in range(count):
                if not free:
                    return
                free.pop(0).assumed_exo = key
        
    def get_stats_total(self): 
        if self.stats_total is None:
            self.stats_total = self.get_stats_gear().copy()
            structure = get_structure()
            main_stats = structure.get_main_stats_list()
            for stat in structure.get_stats_list():
                self.stats_total[stat.key] += self.input['base_stats_by_attr'].get(stat.name, 0)
                if stat in main_stats:
                    if hasattr(self, 'stats') and self.stats is not None:
                        self.stats_total[stat.key] += self.stats.get(stat.key, 0)
            version = get_current_game_version()
            wisdom_share = (self.stats_total['wis']
                            // wisdom_per_ap_mp_dodge_point(version))
            self.stats_total['apres'] += wisdom_share
            self.stats_total['mpres'] += wisdom_share
            self.stats_total['apred'] += wisdom_share
            self.stats_total['mpred'] += wisdom_share
            for stat_key, from_key, per, gain in characteristic_passives(version):
                self.stats_total[stat_key] += self.stats_total[from_key] // per * gain
            self.stats_total['pp'] += level_prospecting(version,
                                                        self.input['char_level'])
            self.stats_total['init'] += (self.stats_total['str']
                                         + self.stats_total['int']
                                         + self.stats_total['cha']
                                         + self.stats_total['agi'])
            self.stats_total['hp'] = self.stats_total['vit'] + self.input['char_level'] * 5 + 50 + self.stats_total['hp']
            caps = {}
            # Raw caps, Retro has no AP/MP/Range cap; the game's % resist cap is in model.py
            for stat_name, cap in get_stat_maximum(
                    version, temporix=temporix_is_on(
                        self.input.get('options'), version)).items():
                caps[STAT_NAME_TO_KEY.get(stat_name)] = cap
            # Apply active set caps (e.g. 6-piece Cire Momore caps MP/Summon/Range)
            for result_set in self.sets:
                for stat_key, _stat_name, max_cap in result_set.get_max_caps():
                    caps[stat_key] = min(caps.get(stat_key, max_cap), max_cap)
            for result_item in self.item_list:
                if not result_item.item_added:
                    continue
                for stat_key, _stat_name, max_cap in result_item.get_max_caps():
                    caps[stat_key] = min(caps.get(stat_key, max_cap), max_cap)
            self.stat_caps = {}
            for stat_key, cap in caps.items():
                if stat_key in self.stats_total:
                    total = self.stats_total[stat_key]
                    self.stats_total[stat_key] = min(total, cap)
                    self.stat_caps[stat_key] = {'cap': cap, 'over': max(total - cap, 0)}
        return self.stats_total
        
    def place_item(self, item, slot, stat_overrides=None, dracorune=None):
        """Wears item in slot and leaves the sets and the stats as they were, see switch_item."""
        result_item = ModelResultItem(self._worn(item, stat_overrides),
                                      stat_overrides, dracorune)
        result_item.set_slot(slot)
        to_remove = None
        for candidate_item in self.item_list:
            if candidate_item.slot == slot:
                to_remove = candidate_item
                break
        self.items[SLOT_NAME_TO_TYPE.get(slot)].remove(to_remove)
        self.items.setdefault(SLOT_NAME_TO_TYPE.get(slot), []).append(result_item)
        self.item_list.remove(to_remove)
        self.item_list.append(result_item)
        return result_item

    def switch_item(self, item, slot, stat_overrides=None, dracorune=None):
        """Wears item in slot; dracorune is (variant key, runes data) to wear it draconized."""
        result_item = self.place_item(item, slot, stat_overrides, dracorune)
        s = get_structure()
        type_name = SLOT_NAME_TO_TYPE.get(slot)
        setless_ring = type_name == 'Ring' and item is not None and not item.set
        if setless_ring or not self._get_repeat_violations(s.get_type_id_by_name(type_name)):
            self.calculate_stats()
        return result_item
    
    def _get_stat_violations(self):
        violations = []
        for item in self.item_list:
            vlist = self._check_items_stat_conditions(item)
            for vio in vlist:
                violations.append(vio)
        return violations
    
#     def _get_item_shield_violation(self, item_result):
#         violations = []
# 
#         if not item_result.item_added:
#             return violations
#         
#         violates = False
#         if item_result.type == 'Weapon':
#             shield = self.items['Shield'][0]
#             if shield.item_added:
#                 if not item_result.is_one_handed:
#                     violates = True
#                     
#         if item_result.type == 'Shield':
#             weapon = self.items['Weapon'][0]
#             if weapon.item_added:
#                 if not weapon.is_one_handed:
#                     violates = True
#         
#         if violates:
#             violation = Violation()
#             violation.item_name = item_result.localized_name
#             violation.stat_name = _("Can't equip a two handed weapon and a shield.")
#             violation.condition_type = 'shield'
#             violation.is_red = True
#             violation.cant_equip = False
#             violations.append(violation)
#         return violations
    def _create_removed_item_violation(self, item):    
        violation = Violation()
        violation.item_name = item.localized_name
        violation.is_red = True
        violation.condition_type = 'removed'
        return violation
                    
    def _check_items_stat_conditions(self, item_result):  
        violations = []
        s = get_structure()  
        if not item_result.item_added:
            return violations
        if item_result.min_stats_to_equip:
            for stat_key, value in item_result.min_stats_to_equip.items():
                if self.stats_total[stat_key] < value:
                    stat_name = _(s.get_stat_by_key(stat_key).name)
                    violation = Violation()
                    violation.item_name = item_result.localized_name
                    violation.stat_name = stat_name
                    violation.stat_value = value
                    violation.is_red = True
                    violation.condition_type = 'min'
                    violation.cant_equip = False
                    violations.append(violation)
                    
        if item_result.max_stats_to_equip:
            for stat_key, value in item_result.max_stats_to_equip.items():
                if self.stats_total[stat_key] > value:
                    stat_name = _(s.get_stat_by_key(stat_key).name)
                    violation = Violation()
                    violation.item_name = item_result.localized_name
                    violation.stat_name = stat_name
                    violation.stat_value = value
                    violation.is_red = True
                    violation.condition_type = 'max'
                    violation.cant_equip = False
                    violations.append(violation)
        return violations
        
    def _worn_only_once(self, item_name):
        s = get_structure()
        item = s.get_item_by_name(item_name)
        type_name = s.get_type_name_by_id(item.type)
        return bool(type_name in ('Dofus', 'Emblem') or item.set
                    or type_name == 'Ring' and not get_game_version(s.game_version).rings_can_double)

    def _same_pieces(self, item_type_id):
        """[(name, pieces)] of the pieces of a type worn more than once, the branches of an OR item together."""
        s = get_structure()
        by_name = {}
        for item in self.items.get(s.get_type_name_by_id(item_type_id), ()):
            if item.item_added:
                by_name.setdefault(s.get_or_item_name(item.name), []).append(item)
        return [(name, pieces) for name, pieces in by_name.items() if len(pieces) > 1]

    def _get_repeat_violations(self, item_type_id, of=None):
        violations = []
        for name, pieces in self._same_pieces(item_type_id):
            if of is not None and get_structure().get_or_item_name(of.name) != name:
                continue
            if self._worn_only_once(pieces[0].name):
                violation = Violation()
                violation.is_red = True
                violation.item_name = pieces[0].localized_name
                violation.condition_type = 'repeated'
                violation.cant_equip = True
                violations.append(violation)
        return violations

    def refused_in(self, slot):
        """A function telling whether the pieces worn in the other slots make the game refuse an item in this one."""
        s = get_structure()
        others = [worn for worn in self.item_list if worn.item_added and worn.slot != slot]
        taken = {s.get_or_item_name(worn.name) for worn in others
                 if worn.type == SLOT_NAME_TO_TYPE.get(slot) and self._worn_only_once(worn.name)}
        prysmaradite = any(worn.weird_conditions['prysmaradite'] for worn in others)
        return lambda item: (s.get_or_item_name(item.name) in taken
                             or bool(prysmaradite and item.weird_conditions['prysmaradite']))

    def _get_min_violations(self, min_stats):
        violations = []
        s = get_structure()
        for stat_key, min_val in min_stats.items():
            if stat_key != 'adv_mins':
                if self.stats_total[stat_key] < min_val:
                    stat_name = _(s.get_stat_by_key(stat_key).name)
                    violation = Violation()
                    violation.item_name = _('project')
                    violation.stat_name = stat_name
                    violation.stat_value = min_val
                    violation.condition_type = 'min_eq'
                    violation.cant_equip = False
                    violations.append(violation)
            else: 
                composite_mins = s.get_adv_mins() 
                for stat in composite_mins:
                    stat_found = stat['key'] in min_val or stat['name'] in min_val
                    if stat_found:
                        required_min = min_val.get(stat['key'], min_val.get(stat['name']))
                        char_stat = 0
                        debug_info = []
                        for attribute in stat['stats']:
                            val = self.stats_total[STAT_NAME_TO_KEY[attribute]]
                            original_val = val
                            if attribute.strip().startswith('%') and attribute.strip().endswith('Resist'):
                                val = min(val, percent_resist_cap(s.game_version))
                                if original_val != val:
                                    debug_info.append(f"{_(attribute)}: {original_val}→{val}")
                            char_stat += val
                        if char_stat < required_min:
                            violation = Violation()
                            violation.item_name = _('project')
                            stat_name = stat['local_name']
                            if debug_info:
                                stat_name = _('%(stat)s (capped: %(values)s)') % {
                                    'stat': stat_name, 'values': ', '.join(debug_info)}
                            violation.stat_name = stat_name
                            violation.stat_value = required_min
                            violation.condition_type = 'min_eq'
                            violation.cant_equip = False
                            violations.append(violation)
        return violations

    def _get_removed_item_violations(self):
        violations = []
        for item in self.item_list:
            if item.item_added:  
                if item.removed:
                    violation = Violation()
                    violation.item_name = item.localized_name
                    violation.condition_type = 'removed'
                    violation.is_red = True
                    violation.cant_equip = False
                    violations.append(violation)
        return violations

    def _get_weird_violations(self):
        violations = []

        for item in self.item_list:
            if item.item_added:
                if item.weird_conditions['light_set']:
                    cap = item.weird_conditions['light_set']
                    cap = 2 if cap is True else cap
                    if not self.check_if_set_is_light(cap):
                        violation = Violation()
                        violation.item_name = item.localized_name
                        violation.stat_name = (_("Set bonus < 2") if cap <= 1
                                               else _("Set bonus < 3"))
                        violation.condition_type = 'weird_light_set'
                        violation.is_red = True
                        violation.cant_equip = False
                        violations.append(violation)

        for item in self.item_list:
            if item.item_added:
                violation = self._sets_equipped_violation(item)
                if violation is not None:
                    violations.append(violation)

        is_prysmaradite = self.check_if_prysmaradite()
        if not is_prysmaradite:
            for item in self.item_list:
                if item.item_added and item.weird_conditions['prysmaradite']:
                    violation = Violation()
                    violation.is_red = True
                    violation.item_name = item.localized_name
                    violation.stat_name = _("Prysmaradite < 1")
                    violation.condition_type = 'weird_prysmaradite'
                    violation.cant_equip = True
                    violations.append(violation)

        return violations
    
#     def _get_shield_violation(self):
#         violations = []
# 
#         weapon_two_handed = False
#         has_shield = False
#         for item in self.item_list:
#             if item.item_added:
#                 if item.type == 'Shield':
#                     has_shield = True
#                 elif item.type == 'Weapon':
#                     if not item.is_one_handed:
#                         weapon_two_handed = True
#         if weapon_two_handed and has_shield:
#             violation = Violation()
#             violation.item_name = item.localized_name
#             violation.stat_name = _("Can't equip a two handed weapon and a shield.")
#             violation.condition_type = 'shield'
#             violation.is_red = True
#             violation.cant_equip = False
#             violations.append(violation)
#         return violations
    
    def check_if_set_is_light(self, cap=2):
        if any(item_set.number_of_items > 3 for item_set in self.sets):
            return False
        return sum(item_set.number_of_items - 1 for item_set in self.sets) <= cap
    
    def check_sets_equipped(self, cap):
        """Whether at most cap sets have two pieces or more worn."""
        return len(self.sets) <= cap

    def _or_conditions_violation(self, item):
        """The piece's OR conditions when no branch holds, else None."""
        branches = getattr(item, 'or_conditions', None)
        if not branches:
            return None
        totals = self.get_stats_total()
        for gates in branches:
            if all(totals[stat_key] <= value if is_max else totals[stat_key] >= value
                   for stat_key, is_max, value in gates):
                return None
        violation = Violation()
        violation.item_name = item.localized_name
        violation.stat_name = or_conditions_text(branches)
        violation.condition_type = 'or'
        violation.is_red = True
        violation.cant_equip = False
        return violation

    def not_on_its_servers(self, item):
        """Whether a TemporiX-only piece is worn outside TemporiX mode."""
        structure = get_structure()
        return (item.id in temporix_only_item_ids(structure)
                and not temporix_is_on(self.input.get('options'), structure.game_version))

    def _sets_equipped_violation(self, item):
        cap = (getattr(item, 'weird_conditions', None) or {}).get('sets_equipped')
        if not cap or self.check_sets_equipped(cap):
            return None
        violation = Violation()
        violation.item_name = item.localized_name
        violation.stat_name = sets_equipped_text(cap)
        violation.condition_type = 'weird_light_set'
        violation.is_red = True
        violation.cant_equip = False
        return violation

    def check_if_prysmaradite(self):
        prysmaradite_count = sum(1 for item in self.item_list if item.item_added and item.weird_conditions['prysmaradite'])
        return prysmaradite_count <= 1


    def get_all_project_violations(self, item_type_id, min_stats):
        return (self._get_repeat_violations(item_type_id)
                + self._get_stat_violations()
                + self._get_min_violations(min_stats)
                + self._get_weird_violations()
                + self._get_removed_item_violations())
#                + self._get_shield_violation())
    
    def get_violations_on_item(self, item):
        violations = []
        if item.removed:
            violations.append(self._create_removed_item_violation(item))
        if self.not_on_its_servers(item):
            violation = Violation()
            violation.item_name = item.localized_name
            violation.stat_name = _('TemporiX only')
            violation.condition_type = 'temporix'
            violation.is_red = True
            violation.cant_equip = True
            violations.append(violation)
        for vio in self._check_items_stat_conditions(item):
            violations.append(vio)
        violation = self._or_conditions_violation(item)
        if violation is not None:
            violations.append(violation)
        if item.weird_conditions['light_set']:
            cap = item.weird_conditions['light_set']
            cap = 2 if cap is True else cap
            if not self.check_if_set_is_light(cap):
                violation = Violation()
                violation.item_name = item.localized_name
                violation.stat_name = (_("Set bonus < 2") if cap <= 1
                                       else _("Set bonus < 3"))
                violation.condition_type = 'weird_light_set'
                violation.is_red = True
                violation.cant_equip = False
                violations.append(violation)
        violation = self._sets_equipped_violation(item)
        if violation is not None:
            violations.append(violation)
        if item.weird_conditions['prysmaradite']:
            if not self.check_if_prysmaradite():
                violation = Violation()
                violation.item_name = item.localized_name
                violation.stat_name = _("Prysmaradite < 1")
                violation.condition_type = 'weird_prysmaradite'
                violation.is_red = True
                violation.cant_equip = True
                violations.append(violation)
        if self.wearer is not None:
            worn_ids = {worn.id for worn in self.item_list if worn.item_added}
            violations.extend(self.wearer.violations_on(item, worn_ids))
        item_type_id = get_structure().get_type_id_by_name(item.type)
        violations.extend(self._get_repeat_violations(item_type_id, of=item))
#        shield = self._get_item_shield_violation(item)
#         for vio in shield:
#             if vio.item_name == item.name:
#                 violations.append(vio)
        return violations
    
    def calculate_stats(self):
        self.sets = []
        self.stats_gear = None
        self.stats_total = None
        
        self.add_all_sets()
        self.get_stats_gear()
        self.get_stats_total()
        if self.items['Weapon'] and self.items['Weapon'][0].item_added:
            self.items['Weapon'][0].mage_weapon_smartly(self.get_stats_total(),
                                                        self.forge_choice)


class ModelResultItem():

    or_conditions = ()
    assumed_exo = None
    forge_base = None
    conversions = None
    steal_element = None
    heal_element = None
    forge_key = ()
    forge_explicit = False
    dracorune = None
    undraconized_stats = None
    transcendence_rune = None
    untranscended_stats = None
    weapon_range = None

    def __init__(self, item, stat_overrides=None, dracorune=None, transcendence=None):
        # Legacy pickles can be missing the newer weapon fields.
        self.is_mageable = False
        if item:
            structure = get_structure()
            self.item_added = True
            self.id = item.id
            self.name = item.name
            self.or_name = (item.or_name if item.or_name else item.name)
            self.type = structure.get_type_name_by_id(item.type)
            self.level = item.level
            self.set = item.set
            self.ankama_id = item.ankama_id
            self.ankama_type = item.ankama_type
            or_item = structure.get_or_item_by_name(item.name)
            if or_item:
                any_or_item = or_item[0]
                self.removed = any_or_item.removed
            else:
                self.removed = item.removed
#            self.is_one_handed = item.is_one_handed
            self.slot = None
            if get_supported_language() in item.localized_names:
                self.localized_name = item.localized_names[get_supported_language()]
            else:
                self.localized_name = or_item[0].localized_names[get_supported_language()]
            # Several set pieces share a name (the four retro wedding rings)
            self.localized_set_name = None
            if item.set is not None:
                item_set = structure.get_set_by_id(item.set)
                if item_set is not None:
                    self.localized_set_name = (
                        item_set.localized_names.get(get_supported_language())
                        or item_set.name)

            self.weird_conditions = item.weird_conditions
            self.classes = tuple(getattr(item, 'classes', ()))
            self.spell_conditions = tuple(getattr(item, 'spell_conditions', ()))
            self.unusable = bool(getattr(item, 'unusable', False))
            self.max_level = getattr(item, 'max_level', None)
            self.not_worn_with = tuple(getattr(item, 'not_worn_with', ()))
            self.own_not_worn_with = tuple(getattr(item, 'own_not_worn_with', ()))
            self.sexes = tuple(getattr(item, 'sexes', ()))
            self.names = tuple(getattr(item, 'names', ()))
            # Shiny TemporiX copy: same name, golden slot in game
            self.shiny = bool(getattr(item, 'shiny', False))
    
            self.stats = {}
            self.base_stats = {}
            # A stat listed twice stacks (retro Minotot Sceptre)
            self.stat_ranges = {}
            item_ranges = getattr(item, 'stat_ranges', {}) or {}
            for stat_id, stat_value in item.stats:
                stat = structure.get_stat_by_id(stat_id)
                self.stats[stat.key] = self.stats.get(stat.key, 0) + stat_value
                self.base_stats[stat.key] = self.base_stats.get(stat.key, 0) + stat_value
                low, high = item_ranges.get(stat_id, (stat_value, stat_value))
                previous_low, previous_high = self.stat_ranges.get(stat.key, (0, 0))
                self.stat_ranges[stat.key] = (previous_low + low, previous_high + high)
            self.stat_ranges = {key: bounds
                                for key, bounds in self.stat_ranges.items()
                                if bounds[0] != bounds[1]}

            _EXO_KEYS = {'ap', 'mp', 'range'}
            self.exo_overrides = {}
            if stat_overrides and item.id in stat_overrides:
                for stat_id, override_val in stat_overrides[item.id].items():
                    stat = structure.get_stat_by_id(stat_id)
                    if stat:
                        if stat.key in _EXO_KEYS and override_val > self.stats.get(stat.key, 0):
                            # get_stats_gear() adds the exo +1 itself
                            self.exo_overrides[stat.key] = override_val
                        else:
                            self.stats[stat.key] = override_val
            if transcendence is not None:
                self._transcend(transcendence, getattr(item, 'weapon_key', None))
            if dracorune is not None:
                self._draconize(*dracorune)

            self.min_stats_to_equip = {}
            for stat_id, stat_value in item.min_stats_to_equip:
                self.min_stats_to_equip[structure.get_stat_by_id(stat_id).key] = stat_value
            self.max_stats_to_equip = {}
            for stat_id, stat_value in item.max_stats_to_equip:
                self.max_stats_to_equip[structure.get_stat_by_id(stat_id).key] = stat_value
            self.or_conditions = tuple(
                tuple((structure.get_stat_by_id(stat_id).key, is_max, value)
                      for stat_id, is_max, value in gates)
                for gates in getattr(item, 'or_conditions', None) or ())
            self.max_caps = tuple(
                (structure.get_stat_by_id(stat_id).key, structure.get_stat_by_id(stat_id).name, max_value)
                for stat_id, max_value in getattr(item, 'max_caps', None) or ()
                if structure.get_stat_by_id(stat_id) is not None)
            
    
            localized_extras = item.localized_extras.get(get_supported_language())
            if localized_extras is None:
                localized_extras = ['[!] ' + line for line in item.localized_extras.get('en', [])]
            translated_flags = flag_lines(getattr(item, 'flags', []))
            localized_extras, folded = fold_spell_blocks(localized_extras)
            self.extras = translated_flags + [(line, None) for line in localized_extras]
            # An extra line names a spell without saying what it does.
            self.spell_tooltips = dict(
                getattr(item, 'spell_tooltips', {}).get(get_supported_language()) or {},
                **folded)
    
            if self.type == 'Weapon':
                # Retro and Touch weapons can share a name
                weapon = (structure.get_weapon_for_item(item)
                          or structure.get_weapon_by_name(self.name))
                if weapon is not None:
                    self.is_mageable = weapon.is_mageable
                    self.non_crit_hits = weapon.non_crit_hits
                    self.crit_hits = weapon.crit_hits
                    self.crit_bonus = weapon.crit_bonus
                    self.crit_chance = weapon.crit_chance_percent
                    self.ap = weapon.ap
                    self.uses_per_turn = weapon.uses_per_turn
                    self.weapon_range = getattr(weapon, 'range', None)
                    weapon_type = structure.get_weapon_type_by_id(weapon.weapon_type)
                    self.weapon_type = weapon_type.name if weapon_type is not None else "DefaultName"
                else:
                    logger.warning('Missing weapon metadata for item_id=%s item_name=%s', self.id, self.name)
        else:
            self.name = 'NoItem'
            self.id = None
            self.localized_name = None
            self.item_added = False
            # evolve_result_item reads .slot and .file even for an empty slot
            self.slot = None
            self.file = None
            
    def _transcend(self, rune, weapon_key):
        """Adds the rune's bonus to its line, or returns False when this worn piece cannot take it."""
        stat_key = rune['stat_key']
        if (not copy_takes_rune(self.type, weapon_key, overed=self.holds_an_over(),
                                exo_carrier=bool(self.exo_overrides))
                or not rune_fits(rune, self.stats.get(stat_key))):
            logger.warning('Item %s no longer takes the transcendence rune %s, shown without it',
                           self.id, rune['id'])
            return False
        bonus = rune['bonus']
        self.untranscended_stats = dict(self.stats)
        self.stats[stat_key] = self.stats.get(stat_key, 0) + bonus
        self.base_stats[stat_key] = self.base_stats.get(stat_key, 0) + bonus
        if stat_key in self.stat_ranges:
            low, high = self.stat_ranges[stat_key]
            self.stat_ranges[stat_key] = (low + bonus, high + bonus)
        self.transcendence_rune = {'id': rune['id'],
                                   'stat_key': stat_key,
                                   'bonus': bonus,
                                   'names': dict(rune.get('names') or {}),
                                   'notice': dict(rune.get('notice') or {}),
                                   'beta_only': bool(rune.get('beta_only')),
                                   'icon_id': rune.get('icon_id')}
        return True

    def _draconize(self, key, runes):
        """Wears the rune's variant key on the lines, or keeps the base item when the lines no longer give it."""
        try:
            worn = dict(dracorune_variants(list(self.stats.items()), runes)).get(key)
            base = dict(dracorune_variants(list(self.base_stats.items()), runes)).get(key)
        except (KeyError, TypeError, ValueError):
            logger.exception('The dracorune %s of item %s cannot be read', key, self.id)
            return
        if worn is None:
            logger.warning('Item %s no longer takes the dracorune %s, shown without it', self.id, key)
            return
        before = self.stats
        self.undraconized_stats = dict(before)
        self.stats = dict(worn)
        self.base_stats = dict(base) if base is not None else dict(worn)
        moved = dracorune_moves(key)
        ranges = {}
        for line, bounds in self.stat_ranges.items():
            target = moved.get(line, line)
            if ((target == line or target not in before)
                    and self.stats.get(target) == before.get(line)):
                ranges[target] = bounds
        self.stat_ranges = ranges
        rune = rune_of(key, runes)
        self.dracorune = {'key': key,
                          'item_id': rune.get('item_id') if rune else None,
                          'name': dracorune_name(rune, get_supported_language())}

    def get_max_caps(self):
        """[(stat key, stat name, max value)] the game caps while this piece is worn."""
        return getattr(self, 'max_caps', None) or ()

    def holds_an_over(self):
        """A recorded roll above the catalogue on a stat other than AP, MP or Range."""
        exo_keys = {key for key, _option in EXO_OPTIONS}
        base = getattr(self, 'base_stats', {})
        return any(value > base.get(key, 0)
                   for key, value in getattr(self, 'stats', {}).items()
                   if key not in exo_keys)

    def set_slot(self, slot):
        self.slot = slot
        if not self.localized_name:
            self.localized_name = _(SLOT_NAME_TO_TYPE[slot])
        
    def mage_weapon_smartly(self, char_stats, forge_choice=None):
        if getattr(self, 'non_crit_hits', None) is None:
            return
        if self.forge_base is None:
            self.forge_base = self.non_crit_hits[NEUTRAL]
        version = get_current_game_version()
        chosen = weapon_forge.choose(version, getattr(self, 'ankama_id', None),
                                     self.forge_base, char_stats, forge_choice)
        self.conversions = chosen
        self.forge_explicit = bool(forge_choice)
        self.forge_key = tuple(sorted(chosen.items()))
        self.steal_element = chosen.get('steal', (None,))[0]
        self.heal_element = chosen.get('heal', (None,))[0]
        self.is_mageable = 'damage' in chosen
        if not chosen:
            return
        crit_bonus = (getattr(self, 'crit_bonus', None)
                      if getattr(self, 'crit_hits', None) is not None else None)
        self.non_crit_hits, self.crit_hits = weapon_forge.compose_tabs(
            version, self.forge_base, crit_bonus, chosen)
        if self.is_mageable:
            self.element_maged = chosen['damage'][0]


class ModelResultSet():

    def __init__(self, item_set, number_of_items):
        structure = get_structure()
        self.id = item_set.id
        self.name = item_set.name
        self.total_number_of_items = structure.get_number_of_items_in_set_by_id(item_set.id)
        self.number_of_items = number_of_items
        self.bonus_per_num_items = item_set.bonus_per_num_items
        self.raw_max_caps = item_set.max_caps  # list of (num_items, stat_id, max_value)
        self.localized_extras = getattr(item_set, 'localized_extras', None) or {}
        self.items = []
        for item_id in item_set.items:
            item = structure.get_item_by_id(item_id)
            self.items.append(ModelResultItem(item))
        self.localized_name = item_set.localized_names[get_supported_language()]

    def get_bonus(self):
        # Many Retro sets have no bonus for some piece counts
        return self.bonus_per_num_items.get(self.number_of_items, {})

    def get_extras(self):
        """(lines, {spell name: what it does}) of the special spells this many pieces grant."""
        by_language = (getattr(self, 'localized_extras', None) or {}).get(self.number_of_items) or {}
        lines = by_language.get(get_supported_language())
        if lines is None:
            lines = ['[!] ' + line for line in by_language.get('en', [])]
        return fold_spell_blocks(lines)

    def get_max_caps(self):
        structure = get_structure()
        caps = []
        for num_items, stat_id, max_value in self.raw_max_caps:
            if num_items == self.number_of_items:
                stat = structure.get_stat_by_id(stat_id)
                if stat:
                    caps.append((stat.key, stat.name, max_value))
        return caps


class ModelResultStat():
    
    def __init__(self, stat, value):
        self.stat = stat
        self.value = value
