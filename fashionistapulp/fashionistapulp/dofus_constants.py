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

from copy import copy

from .game_versions import main_game


CHARACTER_CLASSES = sorted(['Eniripsa', 'Iop', 'Xelor', 'Osamodas', 'Feca',
                     'Sacrier', 'Ecaflip', 'Enutrof', 'Sram', 'Sadida',
                     'Cra', 'Pandawa', 'Rogue', 'Masqueraider', 'Foggernaut',
                     'Eliotrope', 'Huppermage', 'Ouginak', 'Forgelance',
                     'Bellaphone'])

TYPE_NAME_TO_SLOT = {
    'Weapon': 'weapon',
    'Shield': 'shield',
    'Hat': 'hat',
    'Cloak': 'cloak',
    'Amulet': 'amulet',
    'Ring': 'ring',
    'Belt': 'belt',
    'Boots': 'boots',
    'Dofus': 'dofus',
    'Pet': 'pet',
    'Emblem': 'emblem',
}

SLOT_NAME_TO_TYPE = {
    'weapon': 'Weapon',
    'shield': 'Shield',
    'hat': 'Hat',
    'cloak': 'Cloak',
    'amulet': 'Amulet',
    'ring1': 'Ring',
    'ring2': 'Ring',
    'belt': 'Belt',
    'boots': 'Boots',
    'dofus1': 'Dofus',
    'dofus2': 'Dofus',
    'dofus3': 'Dofus',
    'dofus4': 'Dofus',
    'dofus5': 'Dofus',
    'dofus6': 'Dofus',
    'pet': 'Pet',
    'emblem1': 'Emblem',
    'emblem2': 'Emblem',
}

TYPE_NAME_TO_SLOT_NUMBER = {
    'Weapon': 1,
    'Shield': 1,
    'Hat': 1,
    'Cloak': 1,
    'Amulet': 1,
    'Ring': 2,
    'Belt': 1,
    'Boots': 1,
    'Dofus': 6,
    'Pet': 1,
    'Emblem': 2,
}

# Worn only where GameVersion.extra_slot_types lists them
EXTRA_TYPE_NAMES = ('Emblem',)

ALL_TYPE_NAMES = list(TYPE_NAME_TO_SLOT.keys())

TYPE_NAMES = [type_name for type_name in ALL_TYPE_NAMES
              if type_name not in EXTRA_TYPE_NAMES]


def _slots_of(type_names):
    slots = []
    for type_name in type_names:
        slot_number = TYPE_NAME_TO_SLOT_NUMBER[type_name]
        slot_name = TYPE_NAME_TO_SLOT[type_name]
        if slot_number > 1:
            for i in range(1, slot_number + 1):
                slots.append("%s%d" % (slot_name, i))
        else:
            slots.append(slot_name)
    return slots


SLOTS = _slots_of(TYPE_NAMES)


def type_names_for(game_version):
    """The item types a version wears, TYPE_NAMES plus its extra ones."""
    from .game_versions import get_game_version
    extra = get_game_version(game_version or 'dofus3').extra_slot_types
    return TYPE_NAMES + [type_name for type_name in ALL_TYPE_NAMES
                         if type_name in extra]


def slots_for(game_version):
    """The slots a version's character has, SLOTS first."""
    return _slots_of(type_names_for(game_version))


STAT_NAME_TO_KEY = {
    'Power': 'pow',
    'Damage': 'dam',
    'Heals': 'heals',
    'AP': 'ap',
    'MP': 'mp',
    'Critical Hits': 'ch',
    'Agility': 'agi',
    'Strength': 'str',
    'Neutral Damage': 'neutdam',
    'Earth Damage': 'earthdam',
    'Intelligence': 'int',
    'Fire Damage': 'firedam',
    'Air Damage': 'airdam',
    'Chance': 'cha',
    'Water Damage': 'waterdam',
    'Vitality': 'vit',
    'Initiative': 'init',
    'Summon': 'summon',
    'Range': 'range',
    'Wisdom': 'wis',
    'Neutral Resist': 'neutres',
    'Water Resist': 'waterres',
    'Air Resist': 'airres',
    'Fire Resist': 'fireres',
    'Earth Resist': 'earthres',
    '% Neutral Resist': 'neutresper',
    '% Air Resist': 'airresper',
    '% Fire Resist': 'fireresper',
    '% Water Resist': 'waterresper',
    '% Earth Resist': 'earthresper',
    'Neutral Resist in PVP': 'pvpneutres',
    'Water Resist in PVP': 'pvpwaterres',
    'Air Resist in PVP': 'pvpairres',
    'Fire Resist in PVP': 'pvpfireres',
    'Earth Resist in PVP': 'pvpearthres',
    '% Neutral Resist in PVP': 'pvpneutresper',
    '% Air Resist in PVP': 'pvpairresper',
    '% Fire Resist in PVP': 'pvpfireresper',
    '% Water Resist in PVP': 'pvpwaterresper',
    '% Earth Resist in PVP': 'pvpearthresper',
    'Prospecting': 'pp',
    'Pods': 'pod',
    'AP Reduction': 'apred',
    'MP Reduction': 'mpred',
    'Lock': 'lock',
    'Dodge': 'dodge',
    'Reflects': 'ref',
    'Pushback Damage': 'pshdam',
    'Trap Damage': 'trapdam',
    '% Trap Damage': 'trapdamper',
    'Critical Resist': 'crires',
    'Pushback Resist': 'pshres',
    'MP Loss Resist': 'mpres',
    'AP Loss Resist': 'apres',
    'Critical Damage': 'cridam',
    'Critical Failure': 'cf',
    '% Melee Damage': 'permedam',
    '% Ranged Damage': 'perrandam',
    '% Weapon Damage': 'perweadam',
    '% Spell Damage': 'perspedam',
    '% Melee Resist': 'respermee',
    '% Ranged Resist': 'resperran',
    'HP': 'hp',
    '% Weapon Resist': 'resperwea'
}

STAT_ORDER = {
    'hp': 0,
    'vit': 1,
    'str': 2,
    'int': 3,
    'cha': 4,
    'agi': 5,
    'wis': 6,
    'pow': 7,
    
    'ch': 11,
    'ap': 12,
    'mp': 13,
    'range': 14,
    'summon': 15,
    'init': 16,
    'pod': 17,
    'pp': 18,
    
    'dam': 21,
    'neutdam': 22,
    'earthdam': 23,
    'firedam': 24,
    'waterdam': 25,
    'airdam': 26,

    'heals': 31,
    
    'neutres': 71,
    'earthres': 72,
    'fireres': 73,
    'waterres': 74,
    'airres': 75,
    'crires': 76,
    'pshres': 77,
    'neutresper': 81,
    'earthresper': 82,
    'fireresper': 83,
    'waterresper': 84,
    'airresper': 85,
    
    'pvpneutres': 134,
    'pvpearthres': 135,
    'pvpfireres': 136,
    'pvpwaterres': 137,
    'pvpairres': 138,
    'pvpneutresper': 139,
    'pvpearthresper': 140,
    'pvpfireresper': 141,
    'pvpwaterresper': 142,
    'pvpairresper': 143,
    
    'lock': 91,
    'dodge': 92,
    'apred': 93,
    'mpred': 94,
    'apres': 95,
    'mpres': 96,
    
    'pshdam': 101,
    'cridam': 102,   
    'trapdam': 103,
    'trapdamper': 104, 
    'cf': 111,
    'ref': 112,
    
    'pvpcrires': 120,
    'pvppshres': 121,
    
    'permedam': 127,
    'perrandam': 128,
    'perweadam': 129,
    'perspedam': 130,
    'respermee': 131,
    'resperran': 132,
    'resperwea': 133,
}

def percent_resist_cap(game_version):
    """The game's cap on a player's % resistance per element; Touch lowered it to 35 in 1.59."""
    return 35 if main_game(game_version) == 'touch' else 50


# Build total caps per version. Retro has no AP/MP/Range limit; gear Range stops at 6
def get_stat_maximum(game_version, temporix=False):
    resist = percent_resist_cap(game_version) + 3
    caps = {
        'Summon': 10,  # no real cap, loose LP bound
        '% Neutral Resist': resist,
        '% Air Resist': resist,
        '% Fire Resist': resist,
        '% Water Resist': resist,
        '% Earth Resist': resist,
    }
    if main_game(game_version) != 'retro':
        caps['AP'] = 12
        caps['MP'] = 6
        caps['Range'] = 6
    if temporix:
        # TemporiX: no AP, MP, Range or summon limits, resist caps unchanged
        for stat_name in ('AP', 'MP', 'Range', 'Summon'):
            caps.pop(stat_name, None)
    return caps

STAT_KEY_TO_NAME = {v: k for k, v in STAT_NAME_TO_KEY.items()}

# Stats still in projects (weights, minimums) but not used anymore.
# Adding them here prevents crashes with legacy projects that still have them.
# If a migration is done to remove them from all projects, they can be cleaned
# up from DEPRECATED_STATS.
DEPRECATED_STATS = {
    'besteldam': None,  # accidentally added during dev, not a real stat
#     'Neutral Resist in PVP': 'pvpneutres',
#     'Water Resist in PVP': 'pvpwaterres',
#     'Air Resist in PVP': 'pvpairres',
#     'Fire Resist in PVP': 'pvpfireres',
#     'Earth Resist in PVP': 'pvpearthres',
#     '% Neutral Resist in PVP': 'pvpneutresper',
#     '% Air Resist in PVP': 'pvpairresper',
#     '% Fire Resist in PVP': 'pvpfireresper',
#     '% Water Resist in PVP': 'pvpwaterresper',
#     '% Earth Resist in PVP': 'pvpearthresper',
#    'pvpneutres',
#    'pvpearthres',
#    'pvpfireres',
#    'pvpwaterres',
#    'pvpairres',
#    'pvpneutresper',
#    'pvpearthresper',
#    'pvpfireresper',
#    'pvpwaterresper',
#    'pvpairresper',
}

NON_STAT_WEIGHT_KEYS = ('meleeness', 'ap_before_floor', 'ch_before_floor')

BASE_STATS = ['vit', 'wis', 'str', 'int', 'cha', 'agi']
MAIN_STATS = ['str', 'int', 'cha', 'agi']

STATS_NAMES = [(STAT_KEY_TO_NAME[stat_key], stat_key) for stat_key in BASE_STATS]

AIR = 'air'
FIRE = 'fire'
WATER = 'water'
NEUTRAL = 'neut'
EARTH = 'earth'
DAMAGE_TYPE_TO_MAIN_STAT = {
    NEUTRAL: 'str',
    EARTH: 'str',
    FIRE: 'int',
    WATER: 'cha',
    AIR: 'agi'
}
DAMAGE_TYPES = [NEUTRAL, EARTH, FIRE, WATER, AIR]
ELEMENT_KEY_TO_NAME = {
    'neut': 'Neutral',
    'earth': 'Earth',
    'fire': 'Fire',
    'water': 'Water',
    'air': 'Air'
}
ELEMENT_NAME_TO_KEY = {v: k for k, v in ELEMENT_KEY_TO_NAME.items()}

WEIRD_CONDITION_FROM_ID = {1: 'light_set', 2: 'prysmaradite', 3: 'light_set',
                           4: 'sets_equipped'}
# light_set: id 1 "Set bonus < 3", id 3 "Set bonus < 2"
LIGHT_SET_LIMIT_FROM_ID = {1: 2, 3: 1}
# sets_equipped: id 4 "Sets equipped < 2", a set counts once two of its pieces are worn
SETS_EQUIPPED_LIMIT_FROM_ID = {4: 1}
# Write ids: id 3 only comes from the scraper
WEIRD_CONDITION_TO_ID = {'light_set': 1, 'prysmaradite': 2, 'sets_equipped': 4}
WEIRD_CONDITIONS = ['light_set', 'prysmaradite']

class Spell:
    def __init__(self, name, level_req, effects, aggregates=[],
                 is_linked=None, stacks=1, special=None, buff_scaling=None,
                 spell_id=None, casting=None, conditional=None,
                 delayed=None, delayed_crit=None, stacks_on_recast=False, caster_states=None,
                 recast_needs_prey=False, waiting_buffs=None):
        self.name = name
        self.level_req = level_req
        self.effects = effects
        self.aggregates = aggregates
        self.stacks = stacks
        self.digest = None
        self.is_linked = is_linked
        self.special = special
        self.buff_scaling = buff_scaling
        # Ankama spell id, None for the hand-written specs
        self.spell_id = spell_id
        # {'ap': [...], 'per_turn': [...], ...}, one value per spell level.
        self.casting = casting
        # {row index: trigger}, rows that land only if something happens (Noa: pushback)
        self.conditional = conditional or {}
        # {row index: turn_begin/turn_end}, certain but late, still counted
        self.delayed = delayed or {}
        # Crit rows can differ, so their own map when they do
        self.delayed_crit = delayed_crit if delayed_crit is not None else None
        self.waiting_buffs = waiting_buffs or {}
        self.stacks_on_recast = stacks_on_recast
        self.recast_needs_prey = recast_needs_prey
        # {'needs'/'forbids'/'gives'/'takes': [[state, ...] per spell level]}, the caster's states
        self.caster_states = caster_states or {}

    def ap_cost(self, level_index=-1):
        """AP a cast costs at that spell level, or None if it is not known."""
        if not self.casting:
            return None
        costs = self.casting['ap']
        return costs[level_index] if -len(costs) <= level_index < len(costs) else None

    def get_effects_digest(self):
        if self.digest is None:
            self.digest = self.build_effects_digest()
        return self.digest
        
    def build_effects_digest(self):
        levels = len(self.level_req)
        e = self.effects
        non_crit = [[] for _ in range(levels)]
        for dam_entry in range(len(e.elements)):
            non_crit_range = (e.non_crit_ranges[dam_entry]
                              if (e.non_crit_ranges is not None
                                  and len(e.non_crit_ranges) > dam_entry)
                              else None)
            if non_crit_range:
                element = e.elements[dam_entry]
                steals = (e.steals[dam_entry] if e.steals is not None else False)
                heals = (e.heals[dam_entry] if e.heals is not None else False)
                for level in range(levels):
                    non_crit[level].append(DamageDigest(non_crit_range[level].min_dam,
                                                        non_crit_range[level].max_dam,
                                                        element,
                                                        steals,
                                                        heals))
        crit = [[] for _ in range(levels)]
        for dam_entry in range(len(e.crit_elements)):
            crit_range = (e.crit_ranges[dam_entry]
                          if (e.crit_ranges is not None
                              and len(e.crit_ranges) > dam_entry)
                          else None)
            if crit_range:
                element = e.crit_elements[dam_entry]
                steals = (e.steals[dam_entry] if e.steals is not None else False)
                heals = (e.heals[dam_entry] if e.heals is not None else False)
                for level in range(levels):
                    crit[level].append(DamageDigest(crit_range[level].min_dam,
                                                  crit_range[level].max_dam,
                                                  element,
                                                  steals,
                                                  heals))
        
        return EffectsDigest(non_crit, crit, self.aggregates)

class Effects:
    def __init__(self, non_crit_ranges, crit_ranges, elements, crit_elements=None, 
                 steals=None, heals=None):
        self.non_crit_ranges = [[Range(r) for r in l] for l in non_crit_ranges]
        self.crit_ranges = ([[Range(r) for r in l] for l in crit_ranges]
                            if crit_ranges is not None
                            else None)
        self.elements = elements
        self.crit_elements = crit_elements if crit_elements else elements
        self.steals = steals
        self.heals = heals

class Range:
    def __init__(self, min_max_dam):
        min_max_dam_string = min_max_dam.split('-')
        if len(min_max_dam_string) == 1:
            self.min_dam = self.max_dam = int(min_max_dam_string[0])
        else:
            self.min_dam = int(min_max_dam_string[0])
            self.max_dam = int(min_max_dam_string[1])

class EffectsDigest:
    def __init__(self, non_crit_dams, crit_dams, aggregates=[]):
        self.hit_number = len(non_crit_dams[0])
        self.non_crit_dams = non_crit_dams
        self.crit_dams = crit_dams
        self.aggregates = aggregates

class BaseDamage:
    def __init__(self, min_dam, max_dam, element, steals=False, heals=False):
        self.min_dam = min_dam
        self.max_dam = max_dam
        self.element = element
        self.steals = steals
        self.heals = heals

    def __repr__(self):
        return '%d-%d (%s)' % (self.min_dam,
                               self.max_dam,
                               self.element)    
        #return '%s%d-%d (%s)' % (('%s ' % self.hit_name) if self.hit_name else '',
        #                           self.min_dam,
        #                           self.max_dam,
        #                           self.element)  
                                            
    def average(self):
        return (self.min_dam + self.max_dam) / 2.0
        
    def copy_with_element(self, element):
        new_instance = copy(self)
        new_instance.element = element
        return new_instance

class DamageDigest(BaseDamage):
    pass

def create_duster_values(base, base_per_tofu, max_tofus):
    spell = []
    for i in range(max_tofus + 1):
        inner_spell = []
        for values in base:
            dam = '%d-%d' % (values[0] + base_per_tofu * i, 
                             values[1] + base_per_tofu * i)
            inner_spell.append(dam)
        spell.append(inner_spell)
    return spell

def create_stacking_values(base, bonus, times):
    spell = []
    for i in range(times):
        inner_spell = []
        for values in base:
            dam = '%d-%d' % (values[0] + bonus * i, 
                             values[1] + bonus * i)
            inner_spell.append(dam)
        spell.append(inner_spell)
    return spell

def create_level_based_stacking_values(base, bonus, times):
    spell = []
    for i in range(times):
        inner_spell = []
        for j in range(len(base)):
            dam = '%d-%d' % (base[j][0] + bonus[j] * i, 
                             base[j][1] + bonus[j] * i)
            inner_spell.append(dam)
        spell.append(inner_spell)
    return spell

CHARGED_LABELS = [
    'Not charged',
    'Charged once',
    'Charged twice',
] + ['Charged %d times' % n for n in range(3, 20)]

BOMB_LABELS = [
    '',
    '1 bomb',
] + ['%d bombs' % n for n in range(2, 20)]

TREE_LABELS = [
    '',
    '1 tree',
] + ['%d trees' % n for n in range(2, 20)]

TRAP_LABELS = [
    '',
    '1 trap',
] + ['%d traps' % n for n in range(2, 20)]

REBOUND_LABELS = [
    '',
    '1 rebound',
] + ['%d rebounds' % n for n in range(2, 20)]


# AUTO-GENERATED DAMAGE_SPELLS START
# The block below is overwritten by itemscraper/generate_damage_spells.py.
# Do not edit it manually.
DAMAGE_SPELLS = {
    'default': [
        Spell('Burnt Pie', [30, 97, 164], Effects(
            [['5-7', '6-8', '8-10'],
             ['5-7', '6-8', '8-10'],
             ['5-7', '6-8', '8-10'],
             ['5-7', '6-8', '8-10']],
            [['8-10', '9-11', '11-13'],
             ['8-10', '9-11', '11-13'],
             ['8-10', '9-11', '11-13'],
             ['8-10', '9-11', '11-13']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in worst element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Leek Pie'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=24006),
        Spell('Leek Pie', [97, 164], Effects(
            [['6-8', '8-10'], ['6-8', '8-10'], ['6-8', '8-10'], ['6-8', '8-10']],
            [['9-11', '11-13'], ['9-11', '11-13'], ['9-11', '11-13'], ['9-11', '11-13']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Burnt Pie'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [5, 5]}, spell_id=350),
        Spell("Grunob's Lightning Strike", [20, 87, 154], Effects(
            [['14-16', '18-20', '22-25']],
            [['17-19', '21-24', '26-30']],
            [FIRE],
        ), is_linked=(1, "Grunob's Lesson"), casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=369),
        Spell("Grunob's Lesson", [87, 154], Effects(
            [['17-19', '21-23']],
            [['20-22', '25-28']],
            [FIRE],
        ), is_linked=(2, "Grunob's Lightning Strike"), casting={'ap': [3, 3], 'cooldown': [2, 2], 'crit': [10, 10]}, spell_id=24017),
        Spell('Kannibubble', [40, 107, 174], Effects(
            [['13-15', '17-19', '21-23']],
            [['16-18', '20-22', '25-28']],
            [WATER],
        ), is_linked=(1, 'Kanniboil'), casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=24015),
        Spell('Kanniboil', [107, 174], Effects(
            [['18-20', '22-25'], ['5', '10']],
            [['21-24', '26-30'], ['5', '10']],
            [WATER, 'buff_ch'],
        ), is_linked=(2, 'Kannibubble'), casting={'ap': [3, 3], 'cooldown': [2, 2], 'crit': [10, 10]}, spell_id=24016),
        Spell('Mantiscroc', [60, 127, 194], Effects(
            [['16-18', '20-22', '22-24']],
            [['19-21', '24-26', '26-29']],
            [EARTH],
        ), is_linked=(1, 'Dart Mocles'), casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=24011),
        Spell('Dart Mocles', [127, 194], Effects(
            [['22-24', '24-27']],
            [['26-29', '29-32']],
            [EARTH],
        ), is_linked=(2, 'Mantiscroc'), casting={'ap': [3, 3], 'cooldown': [2, 2], 'crit': [10, 10]}, spell_id=24013),
        Spell('Moon Hammer', [80, 147], Effects(
            [['17-19', '21-23']],
            [['20-22', '25-28']],
            [AIR],
        ), stacks=2, is_linked=(1, 'Darkli Moon Hammer'), casting={'ap': [3, 3], 'cooldown': [2, 2], 'crit': [10, 10]}, spell_id=366),
        Spell('Darkli Moon Hammer', [80, 147], Effects(
            [['15-18', '19-22']],
            [['19-22', '23-26']],
            [AIR],
        ), stacks=4, is_linked=(2, 'Moon Hammer'), casting={'ap': [3, 3], 'cooldown': [2, 2], 'crit': [10, 10]}, spell_id=24010),
        Spell('Perfidious Boomerang', [100, 200], Effects(
            [['21-23', '26-29'],
             ['21-23', '26-29'],
             ['21-23', '26-29'],
             ['21-23', '26-29'],
             ['100', '160'],
             ['100', '160'],
             ['100', '160'],
             ['100', '160']],
            [['25-28', '31-35'],
             ['25-28', '31-35'],
             ['25-28', '31-35'],
             ['25-28', '31-35'],
             ['120', '180'],
             ['120', '180'],
             ['120', '180'],
             ['120', '180']],
            [EARTH, FIRE, WATER, AIR, 'buff_str', 'buff_int', 'buff_cha', 'buff_agi'],
            steals=[True, True, True, True, False, False, False, False],
        ), aggregates=[('Hit in one random element', [0, 4]),
 ('', [1, 5]),
 ('', [2, 6]),
 ('', [3, 7])], is_linked=(1, 'Diamondine Boomerang'), casting={'ap': [3, 3], 'cooldown': [3, 3], 'crit': [5, 5]}, spell_id=364),
        Spell('Diamondine Boomerang', [100, 200], Effects(
            [['21-23', '26-29'], ['21-23', '26-29'], ['21-23', '26-29'], ['21-23', '26-29']],
            [['25-28', '31-35'], ['25-28', '31-35'], ['25-28', '31-35'], ['25-28', '31-35']],
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('Hit in one random element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Perfidious Boomerang'), casting={'ap': [3, 3], 'cooldown': [3, 3], 'crit': [5, 5]}, spell_id=24007),
        Spell('Weapon Skill', [1], Effects(
            [['300']],
            [['350']],
            ['buff_pow_weapon'],
        ), spell_id=3506),
        Spell('Ebony Dofus', [180], Effects(
            [['16'], ['16'], ['16'], ['16'], ['16']],
            None,
            [WATER, FIRE, AIR, EARTH, NEUTRAL],
        ), aggregates=[('Poison in the element of the attack', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('', [4])], stacks=2, spell_id=18645, conditional={0: 'melee_and_ranged', 1: 'melee_and_ranged', 2: 'melee_and_ranged', 3: 'melee_and_ranged', 4: 'melee_and_ranged'}, delayed={0: 'turn_begin', 1: 'turn_begin', 2: 'turn_begin', 3: 'turn_begin', 4: 'turn_begin'}),
        Spell("Crocobur's Appetite", [1], Effects(
            [['16-20']],
            None,
            [NEUTRAL],
            steals=[True],
        ), casting={'ap': [1]}, spell_id=10817),
        Spell('Pestilential Fog', [1, 1, 1], Effects(
            [['0-0', '18', '18'],
             ['0-0', '18', '18'],
             ['0-0', '18', '18'],
             ['0-0', '18', '18']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [1, 1, 1]}, spell_id=18898, delayed={0: 'turn_begin', 1: 'turn_begin', 2: 'turn_begin', 3: 'turn_begin'}),
        Spell('Scurvion Toxicity', [200, 200, 200], Effects(
            [['0-0', '8', '8'], ['0-0', '8', '8'], ['0-0', '8', '8'], ['0-0', '8', '8']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [1, 1, 1]}, spell_id=12505),
    ],
    'Cra': [
        Spell('Retreat Arrow', [1, 66, 132], Effects(
            [['15-17', '20-22', '25-28']],
            [['18-20', '23-26', '30-34']],
            [AIR],
        ), is_linked=(1, 'Radiant Arrow'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=32426),
        Spell('Lashing Arrow', [25, 92, 159], Effects(
            [['9-11', '12-14', '15-18']],
            [['12-14', '15-18', '19-23']],
            [AIR],
        ), is_linked=(1, 'Assailing Arrow'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=32427),
        Spell('Dispersing Arrow', [40, 107, 174], Effects(
            [['13-15', '17-19', '21-24']],
            [['16-18', '20-23', '25-29']],
            [AIR],
        ), is_linked=(1, 'Burning Arrows'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=32428),
        Spell('Piercing Arrow', [80, 147], Effects(
            [['31-34', '38-42'], ['35-39', '44-48']],
            [['37-40', '46-50'], ['42-46', '53-58']],
            [AIR, AIR],
        ), aggregates=[('Target without shield points', [0]), ('Target with shield points', [1])], is_linked=(1, 'Boomerang Arrow'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=32429),
        Spell('Raining Arrows', [160], Effects(
            [['21-23'], ['21-23']],
            [['25-28'], ['25-28']],
            [AIR, AIR],
        ), is_linked=(2, "Bat's Eye"), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=32431, delayed={1: 'later_turn'}),
        Spell('Boomerang Arrow', [190], Effects(
            [['26-29'], ['26-29']],
            [['31-35'], ['31-35']],
            [AIR, AIR],
            steals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Piercing Arrow'), casting={'ap': [3], 'per_turn': [2], 'per_target': [1], 'crit': [10]}, spell_id=32432),
        Spell('Persecuting Arrow', [130, 197], Effects(
            [['30-34', '34-38'], ['30-34', '34-38']],
            [['36-41', '41-46'], ['36-41', '41-46']],
            [AIR, AIR],
            steals=[True, False],
        ), is_linked=(2, 'Abolition Arrow'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [15, 15]}, spell_id=32433, conditional={1: 'out_of_sight'}),
        Spell('Frozen Arrow', [1, 67, 133], Effects(
            [['12-14', '16-19', '21-24'],
             ['15-17', '20-23', '26-29'],
             ['18-20', '24-27', '31-34']],
            [['15-17', '20-23', '25-29'],
             ['18-20', '24-27', '30-34'],
             ['21-23', '28-31', '35-39']],
            [WATER, WATER, WATER],
        ), aggregates=[('Stack 0', [0]), ('Stack 1', [1]), ('Stack 2', [2])], is_linked=(1, 'Plaguing Arrow'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=32435, stacks_on_recast=True),
        Spell('Immobilising Arrow', [30, 97, 164], Effects(
            [['7-9', '9-11', '11-13'],
             ['9-11', '11-13', '13-15'],
             ['11-13', '13-15', '15-17'],
             ['13-15', '15-17', '17-19'],
             ['15-17', '17-19', '19-21']],
            [['10-12', '12-14', '14-16'],
             ['12-14', '14-16', '16-18'],
             ['14-16', '16-18', '18-20'],
             ['16-18', '18-20', '20-22'],
             ['18-20', '20-22', '22-24']],
            [WATER, WATER, WATER, WATER, WATER],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Tyrannical Arrow'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=32436, stacks_on_recast=True),
        Spell("Bat's Eye", [50, 117, 184], Effects(
            [['12-14', '16-19', '19-22']],
            [['15-18', '19-22', '23-26']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Raining Arrows'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=32437),
        Spell('Atonement Arrow', [75, 142], Effects(
            [['28-30', '35-37'], ['57-59', '71-73'], ['57-59', '71-73']],
            [['34-36', '42-44'], ['63-65', '78-80'], ['63-65', '78-80']],
            [WATER, WATER, WATER],
        ), is_linked=(1, 'Redemption Arrow'), casting={'ap': [4, 4], 'cooldown': [2, 2], 'crit': [25, 25]}, spell_id=32438, conditional={1: 'later_cast_2_turns', 2: 'later_cast_4_turns'}),
        Spell('Slow-Down Arrow', [125, 192], Effects(
            [['27-29', '31-33']],
            [['32-35', '37-40']],
            [WATER],
        ), is_linked=(2, 'Exploding Arrow'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=32439),
        Spell('Paralysing Arrow', [165], Effects(
            [['30-32']],
            [['36-38']],
            [WATER],
        ), is_linked=(2, 'Eye for Eye'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=32441),
        Spell('Redemption Arrow', [185], Effects(
            [['26-29'], ['32-35'], ['38-41'], ['44-47'], ['50-53'], ['56-59'], ['62-65']],
            [['31-35'], ['37-41'], ['43-47'], ['49-53'], ['55-59'], ['61-65'], ['67-71']],
            [WATER, WATER, WATER, WATER, WATER, WATER, WATER],
            steals=[True, True, True, True, True, True, True],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4]),
 ('Stack 5', [5]),
 ('Stack 6', [6])], stacks=6, is_linked=(2, 'Atonement Arrow'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=32442),
        Spell('Barricade Arrow', [1, 68, 134], Effects(
            [['14-16', '19-21', '24-27']],
            [['17-19', '22-25', '29-32']],
            [FIRE],
        ), is_linked=(1, 'Destructive Bolts'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=32443),
        Spell('Exploding Arrow', [15, 82, 149], Effects(
            [['9-11', '11-14', '14-17'], ['9-11', '11-14', '14-17']],
            [['12-14', '15-18', '18-21'], ['12-14', '15-18', '18-21']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(1, 'Slow-Down Arrow'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=32444),
        Spell('Explosive Arrow', [45, 112, 179], Effects(
            [['18-20', '24-26', '29-31']],
            [['22-24', '29-31', '35-37']],
            [FIRE],
        ), is_linked=(1, 'Slaughtering Arrow'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=32445),
        Spell('Devouring Arrow', [85, 152], Effects(
            [['9-11', '11-13'],
             ['9-11', '11-13'],
             ['19-22', '23-27'],
             ['27-31', '34-38'],
             ['27-31', '34-38'],
             ['27-31', '34-38'],
             ['27-31', '34-38'],
             ['42-46', '52-56'],
             ['42-46', '52-56'],
             ['56-60', '70-74'],
             ['56-60', '70-74'],
             ['56-60', '70-74']],
            [['12-14', '14-16'],
             ['12-14', '14-16'],
             ['23-26', '28-32'],
             ['33-37', '41-46'],
             ['33-37', '41-46'],
             ['33-37', '41-46'],
             ['33-37', '41-46'],
             ['50-54', '62-67'],
             ['50-54', '62-67'],
             ['68-72', '84-89'],
             ['68-72', '84-89'],
             ['68-72', '84-89']],
            [FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE],
            steals=[True, True, True, True, True, False, False, False, False, False, False, False],
        ), aggregates=[('', [0]),
 ('Stack 0', [1, 5]),
 ('Stack 1', [2, 7]),
 ('Stack 2', [3, 9]),
 ('Stack 3', [4, 10]),
 ('', [6]),
 ('', [8]),
 ('', [11])], stacks=3, is_linked=(1, 'Fulminating Arrow'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=32446, conditional={0: 'on_ally', 6: 'initial_enemy', 8: 'initial_enemy', 11: 'initial_enemy'}, delayed={5: 'later_turn', 7: 'later_turn', 9: 'later_turn', 10: 'later_turn'}, stacks_on_recast=True),
        Spell('Burning Arrows', [150], Effects(
            [['34-38']],
            [['41-46']],
            [FIRE],
        ), is_linked=(2, 'Dispersing Arrow'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=32447),
        Spell('Tyrannical Arrow', [140], Effects(
            [['28-32'], ['20-22'], ['28-32']],
            [['34-38'], ['24-26'], ['34-38']],
            [FIRE, FIRE, FIRE],
        ), is_linked=(2, 'Immobilising Arrow'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=32448, conditional={2: 'pushback'}, delayed={1: 'turn_end'}),
        Spell('Radiant Arrow', [95, 162], Effects(
            [['18-20', '22-25']],
            [['21-24', '26-30']],
            [FIRE],
            steals=[True],
        ), is_linked=(2, 'Retreat Arrow'), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [15, 15]}, spell_id=32449),
        Spell('Fulminating Arrow', [195], Effects(
            [['26-29'], ['41-44'], ['56-59'], ['71-74'], ['86-89']],
            [['31-35'], ['46-50'], ['61-65'], ['76-80'], ['91-95']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(2, 'Devouring Arrow'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=32450),
        Spell('Abolition Arrow', [20, 87, 154], Effects(
            [['5-7', '7-9', '9-11'],
             ['5-7', '7-9', '9-11'],
             ['5-7', '7-9', '9-11'],
             ['11-14', '14-18', '18-22'],
             ['11-14', '14-18', '18-22'],
             ['11-14', '14-18', '18-22']],
            [['8-10', '10-12', '12-14'],
             ['8-10', '10-12', '12-14'],
             ['8-10', '10-12', '12-14'],
             ['15-18', '19-23', '23-27'],
             ['15-18', '19-23', '23-27'],
             ['15-18', '19-23', '23-27']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH],
            steals=[True, True, True, True, True, True],
        ), aggregates=[('Target without shield points', [0]), ('Target with shield points', [3])], stacks=2, is_linked=(1, 'Persecuting Arrow'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'crit': [5, 5, 5]}, spell_id=32453),
        Spell('Eye for Eye', [55, 122, 189], Effects(
            [['16-18', '21-24', '24-27'],
             ['19-21', '25-28', '29-32'],
             ['22-24', '29-32', '34-37'],
             ['25-27', '33-36', '39-42'],
             ['28-30', '37-40', '44-47']],
            [['19-21', '25-28', '29-32'],
             ['22-24', '29-32', '34-37'],
             ['25-27', '33-36', '39-42'],
             ['28-30', '37-40', '44-47'],
             ['31-33', '41-44', '49-52']],
            [EARTH, EARTH, EARTH, EARTH, EARTH],
            steals=[True, True, True, True, True],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Paralysing Arrow'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=32454),
        Spell('Vagabond Arrow', [1, 69, 136], Effects(
            [['16-18', '21-23', '27-30']],
            [['19-21', '25-28', '32-36']],
            [EARTH],
        ), is_linked=(1, 'Evasive Arrow'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=32455),
        Spell('Punitive Arrow', [70, 137], Effects(
            [['23-27', '30-34'], ['40-44', '54-58'], ['48-52', '62-66']],
            [['28-32', '36-41'], ['45-49', '60-65'], ['53-57', '68-73']],
            [EARTH, EARTH, EARTH],
        ), is_linked=(1, 'Arrow of Judgement'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=32456, conditional={1: 'later_cast_1_turn', 2: 'later_cast_2_turns'}),
        Spell('Slaughtering Arrow', [155], Effects(
            [['35-39'], ['45-49'], ['55-59'], ['65-69']],
            [['40-45'], ['50-55'], ['60-65'], ['70-75']],
            [EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 1', [0]), ('Stack 2', [1]), ('Stack 3', [2]), ('Stack 4', [3])], is_linked=(2, 'Explosive Arrow'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=32457),
        Spell('Assailing Arrow', [135], Effects(
            [['23-26'], ['150']],
            [['28-31'], ['150']],
            [EARTH, 'buff_pow'],
        ), is_linked=(2, 'Lashing Arrow'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=32458),
        Spell('Destructive Bolts', [105, 172], Effects(
            [['29-32', '36-40']],
            [['35-39', '43-48']],
            [EARTH],
        ), is_linked=(2, 'Barricade Arrow'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=32459),
        Spell('Arrow of Judgement', [180], Effects(
            [['36-40'], ['20-22']],
            [['43-48'], ['24-26']],
            [EARTH, EARTH],
        ), stacks=2, is_linked=(2, 'Punitive Arrow'), casting={'ap': [4], 'per_turn': [2], 'per_target': [1], 'crit': [20]}, spell_id=32460),
        Spell('Powerful Shots', [35, 102, 169], Effects(
            [['150', '200', '250'], ['50', '100', '150'], ['10', '12', '15']],
            [['175', '235', '300'], ['70', '120', '170'], ['12', '14', '17']],
            ['buff_pow', 'buff_pshdam', 'buff_ch'],
        ), is_linked=(1, 'Loving Arrows'), casting={'ap': [1, 1, 1], 'cooldown': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=32466),
        Spell('Tactical Beacon', [115, 182], Effects(
            [['30', '40']],
            None,
            ['buff_pow'],
        ), stacks=5, casting={'ap': [1, 1], 'cooldown': [2, 2]}, spell_id=32467),
        Spell('Absolute Acuteness', [90, 157], Effects(
            [['10', '15']],
            None,
            ['buff_ch'],
        ), casting={'ap': [2, 2], 'cooldown': [4, 4]}, spell_id=32469),
        Spell('Reprisal', [170], Effects(
            [],
            None,
            [],
        ), casting={'ap': [3], 'cooldown': [3], 'crit': [25]}, spell_id=32472),
        Spell('Vendetta', [175], Effects(
            [['16-18'], ['16-18'], ['16-18'], ['16-18']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Trap damage - Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [2], 'per_turn': [1]}, spell_id=32473, conditional={0: 'trap', 1: 'trap', 2: 'trap', 3: 'trap'}),
        Spell('Evasive Arrow', [110, 177], Effects(
            [['13-15', '16-19']],
            [['16-18', '20-23']],
            [WATER],
        ), is_linked=(2, 'Vagabond Arrow'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [5, 5]}, spell_id=32531),
        Spell('Loving Arrows', [145], Effects(
            [['100']],
            [['100']],
            ['buff_pow'],
        ), is_linked=(2, 'Powerful Shots'), casting={'ap': [3], 'per_turn': [2], 'per_target': [1], 'crit': [10]}, spell_id=32618, waiting_buffs={0: 'initial_ally'}),
        Spell('Plaguing Arrow', [100, 167], Effects(
            [['13-15', '17-19']],
            [['16-18', '20-23']],
            [AIR],
        ), is_linked=(2, 'Frozen Arrow'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=32708, delayed={0: 'turn_begin'}),
    ],
    'Ecaflip': [
        Spell('Reflex', [1, 66, 132], Effects(
            [['8-10', '11-13', '14-17']],
            [['12', '16', '20']],
            [AIR],
        ), is_linked=(1, 'Lapping Up'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12857),
        Spell('Yahtzee', [1, 67, 133], Effects(
            [['1-6', '2-12', '3-18']],
            [['9', '15', '21']],
            [WATER],
        ), is_linked=(1, 'Rough Tongue'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=29680),
        Spell('Topkaj', [1, 68, 134], Effects(
            [['7', '13', '16'],
             ['7', '13', '16'],
             ['10', '16', '19'],
             ['10', '16', '19'],
             ['13', '19', '22'],
             ['13', '19', '22']],
            [['10', '16', '19'],
             ['10', '16', '19'],
             ['13', '19', '22'],
             ['13', '19', '22'],
             ['16', '22', '25'],
             ['16', '22', '25']],
            [FIRE, FIRE, FIRE, FIRE, FIRE, FIRE],
            heals=[False, True, False, True, True, False],
        ), aggregates=[('Drawn at random', [0]),
 ('', [2]),
 ('', [5]),
 ('Drawn at random', [1]),
 ('', [3]),
 ('', [4])], is_linked=(1, 'Playful Claw'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12846),
        Spell('Heads or Tails', [1, 69, 136], Effects(
            [['10', '14', '18']],
            [['14', '18', '22']],
            [EARTH],
        ), is_linked=(1, 'Bravado'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12841),
        Spell('Jass', [15, 82, 149], Effects(
            [['16-18', '21-23', '26-29']],
            [['22', '28', '35']],
            [AIR],
        ), is_linked=(1, 'Misfortune'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12864),
        Spell('Luck', [25, 92, 159], Effects(
            [['15-17', '20-23', '27-30']],
            [['21', '27', '35']],
            [WATER],
        ), is_linked=(1, 'Nerve'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12848),
        Spell('Blakjak', [35, 102, 169], Effects(
            [['17-20', '22-25', '27-31']],
            [['23', '30', '37']],
            [FIRE],
        ), is_linked=(1, 'Fate of Ecaflip'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12870),
        Spell('Belote', [45, 112, 179], Effects(
            [['17-19', '22-25', '27-30']],
            [['23', '30', '36']],
            [EARTH],
        ), is_linked=(1, 'Peril'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12866),
        Spell('Trickery', [50, 117, 184], Effects(
            [['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['11-12', '15-16', '19-20'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['20-22', '24-26', '28-30'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['29-32', '33-36', '37-40'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50'],
             ['38-42', '42-46', '46-50']],
            [['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['20', '25', '30'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['30', '35', '40'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['40', '45', '50'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60'],
             ['50', '55', '60']],
            [AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH],
            steals=[True, True, True, True, False, False, False, False, True, True, True, True, False, False, False, False, True, True, True, True, False, False, False, False, True, True, True, True, False, False, False, False],
            heals=[False, False, False, False, True, True, True, True, False, False, False, False, True, True, True, True, False, False, False, False, True, True, True, True, False, False, False, False, True, True, True, True],
        ), aggregates=[('State 5538', [0, 4]),
 ('State 5542', [1, 5]),
 ('State 5546', [2, 6]),
 ('State 5550', [3, 7]),
 ('State 5539', [8, 12]),
 ('State 5543', [9, 13]),
 ('State 5547', [10, 14]),
 ('State 5551', [11, 15]),
 ('State 5540', [16, 20]),
 ('State 5544', [17, 21]),
 ('State 5548', [18, 22]),
 ('State 5552', [19, 23]),
 ('State 5541', [24, 28]),
 ('State 5545', [25, 29]),
 ('State 5549', [26, 30]),
 ('State 5553', [27, 31])], is_linked=(1, 'All or Nothing'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12881),
        Spell('Balling Up', [55, 122, 189], Effects(
            [['17-19', '23-25', '29-32']],
            [['23', '30', '38']],
            [FIRE],
        ), is_linked=(1, 'Claw of Ceangal'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14310),
        Spell('Summoning Claw', [60, 127, 194], Effects(
            [['30', '60', '90']],
            None,
            ['buff_pow'],
        ), stacks=3, casting={'ap': [3, 3, 3], 'cooldown': [4, 4, 4]}, spell_id=12856),
        Spell('Feline Spirit', [65, 131, 198], Effects(
            [['19-21', '26-29', '31-34']],
            [['26', '35', '41']],
            [EARTH],
        ), is_linked=(1, 'Kraps'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12847),
        Spell('Pawpads', [75, 142], Effects(
            [['28-31', '35-38']],
            [['37', '46']],
            [AIR],
        ), is_linked=(1, 'Yowling'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12875),
        Spell('Felintion', [85, 152], Effects(
            [['27-29', '33-36']],
            [['35', '43']],
            [WATER],
        ), is_linked=(1, 'Misadventure'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12861),
        Spell('Bluff', [90, 157], Effects(
            [['4-56', '4-56'], ['4-56', '4-56'], ['4-56', '4-56'], ['4-56', '4-56']],
            [['8-60', '8-60'], ['8-60', '8-60'], ['8-60', '8-60'], ['8-60', '8-60']],
            [AIR, WATER, FIRE, EARTH],
        ), is_linked=(1, 'Rekop'), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [10, 10]}, spell_id=29785),
        Spell('Lapping Up', [95, 162], Effects(
            [['26-29', '32-36']],
            [['35', '43']],
            [EARTH],
        ), is_linked=(2, 'Reflex'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12873),
        Spell('Rough Tongue', [100, 167], Effects(
            [['24-27', '30-33'], ['24-27', '30-33']],
            [['32', '40'], ['32', '40']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(2, 'Yahtzee'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12855),
        Spell('Playful Claw', [105, 172], Effects(
            [['25-28', '31-35']],
            [['34', '42']],
            [WATER],
        ), is_linked=(2, 'Topkaj'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12849),
        Spell('Bravado', [110, 177], Effects(
            [['24-27', '28-32'],
             ['28-31', '34-38'],
             ['32-35', '40-44'],
             ['36-39', '46-50'],
             ['40-43', '52-56']],
            [['33', '38'], ['37', '44'], ['41', '50'], ['45', '56'], ['49', '62']],
            [AIR, AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(2, 'Heads or Tails'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12878),
        Spell('Misfortune', [125, 192], Effects(
            [['36-39', '41-45'], ['27-29', '31-33']],
            [['47', '54'], ['34', '38']],
            [WATER, WATER],
            steals=[True, False],
        ), is_linked=(2, 'Jass'), casting={'ap': [5, 5], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12880, conditional={1: 'no_critical_hit'}),
        Spell('Nerve', [135], Effects(
            [['44-48'], ['26-28']],
            [['58'], ['33']],
            [AIR, AIR],
            steals=[True, False],
        ), is_linked=(2, 'Luck'), casting={'ap': [5], 'per_turn': [1], 'crit': [20]}, spell_id=12882, conditional={1: 'displaced'}),
        Spell('Fate of Ecaflip', [145], Effects(
            [['42-46'], ['25-27']],
            [['55'], ['31']],
            [EARTH, EARTH],
            steals=[True, False],
        ), is_linked=(2, 'Blakjak'), casting={'ap': [5], 'per_turn': [1], 'crit': [20]}, spell_id=12859, conditional={1: 'critical_hit'}),
        Spell('Peril', [155], Effects(
            [['43-47'], ['26-28']],
            [['56'], ['33']],
            [FIRE, FIRE],
            steals=[True, False],
        ), is_linked=(2, 'Belote'), casting={'ap': [5], 'per_turn': [1], 'crit': [20]}, spell_id=14311, conditional={1: 'healed'}),
        Spell('All or Nothing', [160], Effects(
            [['16-18'],
             ['16-18'],
             ['16-18'],
             ['16-18'],
             ['16-18'],
             ['16-18'],
             ['16-18'],
             ['16-18']],
            [['21'], ['21'], ['21'], ['21'], ['21'], ['21'], ['21'], ['21']],
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
            heals=[True, True, True, True, False, False, False, False],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], is_linked=(2, 'Trickery'), casting={'ap': [3], 'cooldown': [2], 'crit': [10]}, spell_id=12858),
        Spell('Claw of Ceangal', [165], Effects(
            [['27-29']],
            [['33']],
            [AIR],
        ), is_linked=(2, 'Balling Up'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=12851),
        Spell('Kraps', [175], Effects(
            [['28-30']],
            [['34']],
            [WATER],
        ), is_linked=(2, 'Feline Spirit'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=12883),
        Spell('Yowling', [185], Effects(
            [['30-34']],
            [['41']],
            [FIRE],
        ), is_linked=(2, 'Pawpads'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=12872),
        Spell('Misadventure', [195], Effects(
            [['37-41']],
            [['49']],
            [EARTH],
        ), is_linked=(2, 'Felintion'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=12879),
        Spell('Rekop', [200], Effects(
            [['20'],
             ['20'],
             ['20'],
             ['20'],
             ['36'],
             ['36'],
             ['36'],
             ['36'],
             ['36'],
             ['36'],
             ['36'],
             ['36'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['24'],
             ['24'],
             ['24'],
             ['24'],
             ['24'],
             ['24'],
             ['24'],
             ['24'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['54'],
             ['54'],
             ['54'],
             ['54'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['21'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['8-20'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['8-20'],
             ['8-20'],
             ['8-20'],
             ['8-54'],
             ['8-54'],
             ['8-54'],
             ['8-54'],
             ['8-36'],
             ['8-36'],
             ['8-36'],
             ['8-36']],
            [['23'],
             ['23'],
             ['23'],
             ['23'],
             ['37'],
             ['37'],
             ['37'],
             ['37'],
             ['37'],
             ['37'],
             ['37'],
             ['37'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['20'],
             ['25'],
             ['25'],
             ['25'],
             ['25'],
             ['25'],
             ['25'],
             ['25'],
             ['25'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['56'],
             ['56'],
             ['56'],
             ['56'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['22'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['11'],
             ['11'],
             ['11'],
             ['11'],
             ['11'],
             ['11'],
             ['11'],
             ['11'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['10-23'],
             ['10-23'],
             ['10-23'],
             ['10-23'],
             ['10-56'],
             ['10-56'],
             ['10-56'],
             ['10-56'],
             ['10-37'],
             ['10-37'],
             ['10-37'],
             ['10-37']],
            [AIR, WATER, FIRE, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, AIR, WATER, FIRE, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, AIR, WATER, FIRE, EARTH, AIR, AIR, AIR, AIR, WATER, WATER, WATER, WATER, FIRE, FIRE, FIRE, FIRE, EARTH, EARTH, EARTH, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, AIR, AIR, WATER, FIRE, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, AIR, WATER, FIRE, EARTH, AIR, WATER, FIRE, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, WATER, FIRE, EARTH, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
        ), aggregates=[('', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7]),
 ('Hit in best element', [8]),
 ('', [9]),
 ('', [10]),
 ('', [11]),
 ('Hit in best element', [12]),
 ('', [13]),
 ('', [14]),
 ('', [15]),
 ('Hit in best element', [16]),
 ('', [17]),
 ('', [18]),
 ('', [19]),
 ('Hit in best element', [20]),
 ('', [21]),
 ('', [22]),
 ('', [23]),
 ('', [24]),
 ('', [25]),
 ('', [26]),
 ('', [27]),
 ('Hit in best element', [28]),
 ('', [29]),
 ('', [30]),
 ('', [31]),
 ('Hit in best element', [32]),
 ('', [33]),
 ('', [34]),
 ('', [35]),
 ('', [36]),
 ('', [37]),
 ('', [38]),
 ('', [39]),
 ('', [40]),
 ('', [41]),
 ('', [42]),
 ('', [43]),
 ('', [44]),
 ('', [45]),
 ('', [46]),
 ('', [47]),
 ('', [48]),
 ('', [49]),
 ('', [50]),
 ('', [51]),
 ('', [52]),
 ('', [53]),
 ('', [54]),
 ('', [55]),
 ('Hit in best element', [56]),
 ('', [57]),
 ('', [58]),
 ('', [59]),
 ('Hit in best element', [60]),
 ('', [61]),
 ('', [62]),
 ('', [63]),
 ('Hit in best element', [64]),
 ('', [65]),
 ('', [66]),
 ('', [67]),
 ('Hit in best element', [68]),
 ('', [69]),
 ('', [70]),
 ('', [71]),
 ('Hit in best element', [72]),
 ('', [73]),
 ('', [74]),
 ('', [75]),
 ('Hit in best element', [76]),
 ('', [77]),
 ('', [78]),
 ('', [79]),
 ('Hit in best element', [80]),
 ('', [81]),
 ('', [82]),
 ('', [83]),
 ('Hit in best element', [84]),
 ('', [85]),
 ('', [86]),
 ('', [87]),
 ('', [88]),
 ('', [89]),
 ('', [90]),
 ('', [91]),
 ('', [92]),
 ('Hit in best element', [93]),
 ('', [94]),
 ('', [95]),
 ('', [96]),
 ('Hit in best element', [97]),
 ('', [98]),
 ('', [99]),
 ('', [100]),
 ('Hit in best element', [101]),
 ('', [102]),
 ('', [103]),
 ('', [104]),
 ('Hit in best element', [105]),
 ('', [106]),
 ('', [107]),
 ('', [108]),
 ('Hit in best element', [109]),
 ('', [110]),
 ('', [111]),
 ('', [112]),
 ('Hit in best element', [113]),
 ('', [114]),
 ('', [115]),
 ('', [116]),
 ('Hit in best element', [117]),
 ('', [118]),
 ('', [119]),
 ('', [120]),
 ('', [121]),
 ('', [122]),
 ('', [123]),
 ('', [124]),
 ('', [125]),
 ('', [126]),
 ('', [127]),
 ('', [128]),
 ('Hit in best element', [129]),
 ('', [130]),
 ('', [131]),
 ('', [132]),
 ('Hit in best element', [133]),
 ('', [134]),
 ('', [135]),
 ('', [136]),
 ('Hit in best element', [137]),
 ('', [138]),
 ('', [139]),
 ('', [140]),
 ('', [141]),
 ('', [142]),
 ('', [143]),
 ('Hit in best element', [144]),
 ('', [145]),
 ('', [146]),
 ('', [147]),
 ('Hit in best element', [148]),
 ('', [149]),
 ('', [150]),
 ('', [151])], is_linked=(2, 'Bluff'), casting={'ap': [4], 'per_turn': [1], 'crit': [10]}, spell_id=12853),
    ],
    'Eliotrope': [
        Spell('Insult', [1, 66, 132], Effects(
            [['15-17', '20-22', '26-28']],
            [['18-20', '24-26', '31-34']],
            [AIR],
        ), is_linked=(1, 'Contempt'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14575),
        Spell('Audacious', [1, 67, 133], Effects(
            [['15-17', '20-23', '26-29'], ['15-17', '20-23', '26-29']],
            [['19-21', '24-27', '31-35'], ['19-21', '24-27', '31-35']],
            [WATER, WATER],
        ), aggregates=[('', [0])], is_linked=(1, 'Tribulation'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14593),
        Spell('Shock', [1, 68, 134], Effects(
            [['14-16', '18-20', '23-26']],
            [['17-19', '21-24', '28-31']],
            [EARTH],
        ), is_linked=(1, 'Convulsion'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14583),
        Spell('Wakfu Ray', [1, 69, 136], Effects(
            [['15-17', '21-23', '26-28'], ['15-17', '21-23', '26-28']],
            [['18-20', '25-27', '31-34'], ['18-20', '25-27', '31-34']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(1, 'Lazybeam'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14579),
        Spell('Portal', [5, 72, 139], Effects(
            [['2', '2', '2'], ['2', '2', '2']],
            None,
            ['buff_final', 'buff_finalheals'],
        ), stacks=10, is_linked=(1, 'Wandering'), casting={'ap': [1, 1, 1], 'per_turn': [2, 2, 2]}, spell_id=14574),
        Spell('Persiflage', [15, 82, 149], Effects(
            [['16-18', '20-23', '25-29']],
            [['19-22', '24-28', '30-35']],
            [EARTH],
        ), is_linked=(1, 'Sinecure'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=14620),
        Spell('Affront', [25, 92, 159], Effects(
            [['15-18', '19-23', '24-28']],
            [['19-22', '24-28', '29-34']],
            [FIRE],
        ), is_linked=(1, 'Composure'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=14608),
        Spell('Insolence', [35, 102, 169], Effects(
            [['16-18', '20-23', '25-28'], ['16-18', '20-23', '25-28']],
            [['19-21', '24-27', '30-34'], ['19-21', '24-27', '30-34']],
            [WATER, WATER],
        ), aggregates=[('', [0])], is_linked=(1, 'Snub'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14637),
        Spell('Cabal', [40, 107, 174], Effects(
            [['100', '150', '200']],
            None,
            ['buff_pow'],
        ), aggregates=[('Through a portal', [0])], casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1]}, spell_id=14617),
        Spell('Bullying', [45, 112, 179], Effects(
            [['14-16', '18-20', '23-25']],
            [['17-19', '22-24', '28-30']],
            [AIR],
        ), is_linked=(1, 'Cataclysm'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14592),
        Spell('Therapy', [55, 122, 189], Effects(
            [['15-17', '20-22', '23-25'], ['15-17', '20-22', '23-25']],
            [['18-20', '24-26', '28-30'], ['18-20', '24-26', '28-30']],
            [EARTH, EARTH],
            steals=[True, False],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Lightning Fist'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=14581),
        Spell('Affliction', [65, 131, 198], Effects(
            [['14-16', '18-21', '23-26'],
             ['14-16', '18-21', '23-26'],
             ['14-16', '18-21', '23-26'],
             ['14-16', '18-21', '23-26']],
            [['17-19', '22-25', '28-32'],
             ['17-19', '22-25', '28-32'],
             ['17-19', '22-25', '28-32'],
             ['17-19', '22-25', '28-32']],
            [WATER, WATER, WATER, WATER],
            steals=[True, False, False, False],
            heals=[False, False, True, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Offence'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=14584, delayed={1: 'turn_begin', 3: 'turn_begin'}),
        Spell('Ridicule', [75, 142], Effects(
            [['26-29', '32-36']],
            [['31-35', '38-43']],
            [AIR],
        ), is_linked=(1, 'Sarcasm'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [20, 20]}, spell_id=14595),
        Spell('Extinction', [85, 152], Effects(
            [['26-28', '32-35'], ['26-28', '32-35']],
            [['31-34', '38-42'], ['31-34', '38-42']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(1, 'Sermon'), casting={'ap': [5, 5], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [25, 25]}, spell_id=14594, delayed={1: 'turn_end'}),
        Spell('Contempt', [95, 162], Effects(
            [['19-22', '24-27']],
            [['23-26', '29-32']],
            [AIR],
        ), is_linked=(2, 'Insult'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=14602),
        Spell('Tribulation', [100, 167], Effects(
            [['19-21', '23-26']],
            [['22-25', '28-31']],
            [WATER],
        ), is_linked=(2, 'Audacious'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=14603),
        Spell('Convulsion', [105, 172], Effects(
            [['19-22', '24-27']],
            [['23-26', '29-32']],
            [EARTH],
        ), is_linked=(2, 'Shock'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=14605),
        Spell('Lazybeam', [110, 177], Effects(
            [['19-21', '23-26'], ['19-21', '23-26']],
            [['22-25', '28-31'], ['22-25', '28-31']],
            [FIRE, FIRE],
            steals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Wakfu Ray'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=14606),
        Spell('Wandering', [115, 182], Effects(
            [['2', '2'], ['2', '2']],
            None,
            ['buff_final', 'buff_finalheals'],
        ), stacks=10, is_linked=(2, 'Portal'), casting={'ap': [1, 1], 'per_turn': [3, 3]}, spell_id=14604),
        Spell('Sinecure', [125, 192], Effects(
            [['9-11', '12-14'], ['9-11', '12-14']],
            [['12-14', '15-17'], ['12-14', '15-17']],
            [AIR, AIR],
            steals=[True, False],
            heals=[False, True],
        ), aggregates=[('', [0])], stacks=2, is_linked=(2, 'Persiflage'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [5, 5]}, spell_id=14610),
        Spell('Composure', [135], Effects(
            [['32-36']],
            [['39-43']],
            [WATER],
        ), is_linked=(2, 'Affront'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [20]}, spell_id=14618),
        Spell('Snub', [145], Effects(
            [['24-27']],
            [['29-33']],
            [EARTH],
        ), is_linked=(2, 'Insolence'), casting={'ap': [3], 'per_turn': [2], 'crit': [15]}, spell_id=14590),
        Spell('Cataclysm', [155], Effects(
            [['34-38']],
            [['41-46']],
            [FIRE],
        ), is_linked=(2, 'Bullying'), casting={'ap': [4], 'per_turn': [1], 'crit': [15]}, spell_id=14619),
        Spell('Lightning Fist', [165], Effects(
            [['23-25']],
            [['28-30']],
            [WATER],
        ), is_linked=(2, 'Therapy'), casting={'ap': [3], 'per_turn': [3], 'per_target': [2], 'crit': [15]}, spell_id=14576),
        Spell('Pride', [170], Effects(
            [['150']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2], 'cooldown': [3]}, spell_id=14614, waiting_buffs={0: 'later_turn'}),
        Spell('Offence', [175], Effects(
            [['30-34']],
            [['36-41']],
            [FIRE],
        ), is_linked=(2, 'Affliction'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=14588),
        Spell('Sarcasm', [185], Effects(
            [['34-38']],
            [['41-46']],
            [EARTH],
        ), is_linked=(2, 'Ridicule'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [20]}, spell_id=14638),
        Spell('Sermon', [195], Effects(
            [['38-42']],
            [['46-50']],
            [AIR],
        ), is_linked=(2, 'Extinction'), casting={'ap': [4], 'per_turn': [3], 'per_target': [1], 'crit': [20]}, spell_id=14613),
    ],
    'Eniripsa': [
        Spell('Mischievous Word', [1, 66, 132], Effects(
            [['12-14', '16-19', '21-24']],
            [['15-17', '20-22', '25-29']],
            [AIR],
        ), is_linked=(1, 'Malicious Word'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25877),
        Spell('Raucous Word', [1, 67, 133], Effects(
            [['12-14', '17-19', '22-25'], ['12-14', '17-19', '22-25']],
            [['15-17', '20-23', '27-30'], ['15-17', '20-23', '27-30']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(1, 'Deafening Cry'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25858),
        Spell('Vampiric Word', [1, 68, 134], Effects(
            [['16-18', '21-23', '27-30']],
            [['19-21', '25-28', '32-36']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Sobs'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25870),
        Spell('Profanity', [1, 69, 136], Effects(
            [['14-16', '18-20', '22-25']],
            [['17-19', '21-24', '26-30']],
            [EARTH],
        ), is_linked=(1, 'Ancestral Ointment'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25867),
        Spell('Friendship Word', [5, 72, 139], Effects(
            [['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20'],
             ['10', '15', '20']],
            None,
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
            heals=[False, False, False, False, True, True, True, True],
        ), aggregates=[('Glyph damage - Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Glyph heals - Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], is_linked=(1, 'Alchemical Word'), casting={'ap': [3, 3, 3], 'cooldown': [1, 1, 1]}, spell_id=25795, conditional={0: 'state', 1: 'state', 2: 'state', 3: 'state', 4: 'state', 5: 'state', 6: 'state', 7: 'state'}),
        Spell('Lamentations', [20, 87, 154], Effects(
            [['18-20', '23-26', '29-32']],
            [['22-24', '28-31', '35-38']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Commotion'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=25871),
        Spell('Turbulent Word', [25, 92, 159], Effects(
            [['23-26', '29-33', '36-41'], ['23-26', '29-33', '36-41']],
            [['27-31', '35-39', '43-49'], ['27-31', '35-39', '43-49']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(1, 'Furious Word'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=25860),
        Spell("Prankster's Word", [35, 102, 169], Effects(
            [['15-17', '18-20', '22-24'], ['15-17', '18-20', '22-24']],
            [['17-19', '21-23', '26-28'], ['17-19', '21-23', '26-28']],
            [AIR, AIR],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Defensive Word'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25879),
        Spell('Warpaint', [40, 107, 174], Effects(
            [['6-7', '7-9', '9-11'], ['6-7', '7-9', '9-11'], ['6-7', '7-9', '9-11']],
            [['6-7', '7-9', '9-11'], ['8-9', '10-12', '12-14'], ['8-9', '10-12', '12-14']],
            [EARTH, EARTH, EARTH],
            heals=[True, False, True],
        ), aggregates=[('', [0, 2]), ('', [1])], is_linked=(1, 'Secret Word'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [5, 5, 5]}, spell_id=25868, delayed={0: 'turn_begin'}),
        Spell('War Cry', [50, 117, 184], Effects(
            [['23-26', '31-35', '37-41']],
            [['28-31', '38-42', '44-49']],
            [EARTH],
        ), is_linked=(1, 'Ritual Word'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=25863),
        Spell('Forbidden Word', [55, 122, 189], Effects(
            [['30-33', '40-44', '46-50'], ['30-33', '40-44', '46-50']],
            [['36-39', '48-52', '55-60'], ['36-39', '48-52', '55-60']],
            [WATER, WATER],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Bloodless Word'), casting={'ap': [5, 5, 5], 'per_turn': [1, 1, 1], 'crit': [25, 25, 25]}, spell_id=25873),
        Spell('Pilfering', [65, 131, 198], Effects(
            [['15-17', '18-20', '20-22']],
            [['18-20', '21-23', '23-26']],
            [FIRE],
            steals=[True],
        ), stacks=2, is_linked=(1, 'Distracting Word'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=25859),
        Spell('Flowery Word', [70, 137], Effects(
            [['26-29', '33-37'], ['26-29', '33-37']],
            [['31-35', '40-44'], ['31-35', '40-44']],
            [AIR, AIR],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Enchanted Thicket'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=25880, delayed={1: 'turn_end'}),
        Spell('Tribal Paintbrush', [80, 147], Effects(
            [['15-18', '19-22'],
             ['15-18', '19-22'],
             ['15-18', '19-22'],
             ['15-18', '19-22'],
             ['23-26', '27-30'],
             ['23-26', '27-30'],
             ['23-26', '27-30'],
             ['23-26', '27-30'],
             ['31-34', '35-38'],
             ['31-34', '35-38'],
             ['31-34', '35-38'],
             ['31-34', '35-38'],
             ['39-42', '43-46'],
             ['39-42', '43-46'],
             ['39-42', '43-46'],
             ['39-42', '43-46'],
             ['47-50', '51-54'],
             ['47-50', '51-54'],
             ['47-50', '51-54'],
             ['47-50', '51-54'],
             ['55-58', '59-62'],
             ['55-58', '59-62'],
             ['55-58', '59-62'],
             ['55-58', '59-62'],
             ['30', '30']],
            [['19-22', '23-26'],
             ['19-22', '23-26'],
             ['19-22', '23-26'],
             ['19-22', '23-26'],
             ['27-30', '31-34'],
             ['27-30', '31-34'],
             ['27-30', '31-34'],
             ['27-30', '31-34'],
             ['35-38', '39-42'],
             ['35-38', '39-42'],
             ['35-38', '39-42'],
             ['35-38', '39-42'],
             ['43-46', '47-50'],
             ['43-46', '47-50'],
             ['43-46', '47-50'],
             ['43-46', '47-50'],
             ['51-54', '55-58'],
             ['51-54', '55-58'],
             ['51-54', '55-58'],
             ['51-54', '55-58'],
             ['59-62', '63-66'],
             ['59-62', '63-66'],
             ['59-62', '63-66'],
             ['59-62', '63-66'],
             ['30', '30']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, 'buff_pshdam'],
            heals=[True, False, True, False, True, False, True, False, True, False, True, False, True, False, True, False, True, False, True, False, True, False, True, False, False],
        ), aggregates=[('Stack 0', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Stack 1', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7]),
 ('Stack 2', [8]),
 ('', [9]),
 ('', [10]),
 ('', [11]),
 ('Stack 3', [12]),
 ('', [13]),
 ('', [14]),
 ('', [15]),
 ('Stack 4', [16]),
 ('', [17]),
 ('', [18]),
 ('', [19]),
 ('Stack 5', [20]),
 ('', [21]),
 ('', [22]),
 ('', [23])], stacks=5, is_linked=(1, 'Shrill Choir'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=25866),
        Spell('Cryotherapy', [85, 152], Effects(
            [['11-13', '14-16'], ['11-13', '14-16'], ['11-13', '14-16']],
            [['14-16', '17-19'], ['14-16', '17-19'], ['14-16', '17-19']],
            [WATER, WATER, WATER],
            heals=[False, True, False],
        ), aggregates=[('', [0])], is_linked=(1, 'Murmur'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=25875),
        Spell('Malicious Word', [95, 162], Effects(
            [['24-27', '30-34']],
            [['29-33', '36-41']],
            [AIR],
        ), is_linked=(2, 'Mischievous Word'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=25878),
        Spell('Deafening Cry', [100, 167], Effects(
            [['19-22', '24-28']],
            [['23-27', '30-34']],
            [FIRE],
        ), is_linked=(2, 'Raucous Word'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=25857),
        Spell('Sobs', [105, 172], Effects(
            [['19-21', '23-26']],
            [['22-24', '28-31']],
            [WATER],
        ), is_linked=(2, 'Vampiric Word'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=25872),
        Spell('Ancestral Ointment', [110, 177], Effects(
            [['31-33', '35-38'], ['31-33', '35-38']],
            [['34-37', '40-44'], ['34-37', '40-44']],
            [EARTH, EARTH],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Profanity'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=25869),
        Spell('Alchemical Word', [115, 182], Effects(
            [['10', '20'],
             ['10', '20'],
             ['10', '20'],
             ['10', '20'],
             ['10', '20'],
             ['10', '20'],
             ['10', '20'],
             ['10', '20']],
            None,
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
            heals=[True, True, True, True, False, False, False, False],
        ), aggregates=[('Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7]),
 ('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3])], is_linked=(2, 'Friendship Word'), casting={'ap': [2, 2], 'per_turn': [2, 2]}, spell_id=25802, conditional={4: 'flask_destroyed', 5: 'flask_destroyed', 6: 'flask_destroyed', 7: 'flask_destroyed'}),
        Spell('Scalpel', [125, 192], Effects(
            [['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44'],
             ['35-38', '40-44']],
            [['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53'],
             ['42-46', '48-53']],
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
            heals=[False, False, False, False, True, True, True, True],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], casting={'ap': [4, 4], 'cooldown': [3, 3], 'crit': [25, 25]}, spell_id=25832),
        Spell('Commotion', [130, 197], Effects(
            [['23-25', '25-28'],
             ['23-25', '25-28'],
             ['23-25', '25-28'],
             ['23-25', '25-28'],
             ['23-25', '25-28']],
            [['27-29', '30-33'],
             ['27-29', '30-33'],
             ['27-29', '30-33'],
             ['27-29', '30-33'],
             ['27-29', '30-33']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
            heals=[True, True, False, True, False],
        ), aggregates=[('', [0]), ('', [4])], is_linked=(2, 'Lamentations'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=25856, conditional={4: 'around_a_wisp'}),
        Spell('Furious Word', [135], Effects(
            [['30-34']],
            [['36-41']],
            [EARTH],
        ), is_linked=(2, 'Turbulent Word'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=25865),
        Spell('Galvanising Word', [140], Effects(
            [['150']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2], 'per_turn': [1]}, spell_id=25745),
        Spell('Defensive Word', [145], Effects(
            [['28-31']],
            [['34-37']],
            [WATER],
            steals=[True],
        ), is_linked=(2, "Prankster's Word"), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=25876),
        Spell('Secret Word', [150], Effects(
            [['28-32'], ['28-32'], ['58-62'], ['58-62'], ['25']],
            [['34-38'], ['34-38'], ['64-68'], ['64-68'], ['25']],
            [AIR, AIR, AIR, AIR, 'buff_finalheals'],
            heals=[True, False, True, False, False],
        ), aggregates=[('', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Warpaint'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=25882, conditional={2: 'cast_two_turns_later', 3: 'cast_two_turns_later'}),
        Spell('Ritual Word', [160], Effects(
            [['28-32'], ['28-32']],
            [['34-38'], ['34-38']],
            [EARTH, EARTH],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'War Cry'), casting={'ap': [3], 'cooldown': [2], 'crit': [25]}, spell_id=25864),
        Spell('Bloodless Word', [165], Effects(
            [['37-40'], ['37-40']],
            [['41-45'], ['41-45']],
            [WATER, WATER],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Forbidden Word'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=13217),
        Spell('Distracting Word', [175], Effects(
            [['30-34'], ['30-34']],
            [['37-41'], ['37-41']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(2, 'Pilfering'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=25862),
        Spell('Enchanted Thicket', [180], Effects(
            [['34-38'], ['34-38']],
            [['40-45'], ['40-45']],
            [AIR, AIR],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(2, 'Flowery Word'), casting={'ap': [4], 'per_turn': [1], 'crit': [25]}, spell_id=25881),
        Spell('Shrill Choir', [190], Effects(
            [['40-44'],
             ['40-44'],
             ['45-49'],
             ['45-49'],
             ['50-54'],
             ['50-54'],
             ['55-59'],
             ['55-59']],
            [['48-53'],
             ['48-53'],
             ['53-58'],
             ['53-58'],
             ['58-63'],
             ['58-63'],
             ['63-68'],
             ['63-68']],
            [FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE, FIRE],
            heals=[False, True, False, True, False, True, False, True],
        ), aggregates=[('Stack 0', [0]),
 ('', [1]),
 ('Stack 1', [2]),
 ('', [3]),
 ('Stack 2', [4]),
 ('', [5]),
 ('Stack 3', [6]),
 ('', [7])], stacks=3, is_linked=(2, 'Tribal Paintbrush'), casting={'ap': [5], 'per_turn': [1], 'crit': [25]}, spell_id=25861),
        Spell('Murmur', [195], Effects(
            [['16-18'], ['16-18']],
            [['19-22'], ['19-22']],
            [AIR, AIR],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Cryotherapy'), casting={'ap': [2], 'per_turn': [2], 'crit': [5]}, spell_id=25883),
    ],
    'Enutrof': [
        Spell('Coin Throwing', [1, 66, 132], Effects(
            [['7-9', '10-12', '13-15']],
            [['10-12', '13-15', '16-18']],
            [WATER],
        ), is_linked=(1, 'Hard Cash'), casting={'ap': [2, 2, 2], 'per_turn': [6, 6, 6], 'per_target': [3, 3, 3], 'crit': [5, 5, 5]}, spell_id=13338),
        Spell('Prime of Life', [1, 67, 133], Effects(
            [['17-19', '22-25', '28-32']],
            [['20-23', '26-30', '34-38']],
            [EARTH],
        ), is_linked=(1, 'Placer Mining'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13340),
        Spell('Shovel Kiss', [1, 68, 134], Effects(
            [['11-13', '15-18', '19-23']],
            [['14-16', '19-22', '24-29']],
            [FIRE],
        ), is_linked=(1, 'Collapse'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13331),
        Spell('Opportuneness', [1, 69, 136], Effects(
            [['8-10', '11-13', '14-16'], ['30', '50', '80']],
            [['11-13', '14-16', '17-19'], ['30', '50', '80']],
            [AIR, 'buff_pow'],
        ), stacks=2, is_linked=(1, 'Firedamp Explosion'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13366),
        Spell('Goldrush', [10, 77, 144], Effects(
            [['50', '100', '150']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2, 2, 2], 'cooldown': [3, 3, 3]}, spell_id=13342, waiting_buffs={0: 'later_turn'}),
        Spell('Mound', [20, 87, 154], Effects(
            [['12-14', '16-18', '20-22'], ['16-18', '20-22', '25-27']],
            [['15-17', '19-21', '24-26'], ['19-21', '24-26', '30-32']],
            [EARTH, EARTH],
        ), aggregates=[('Target that is not a summon', [0]), ('Target that is a summon', [1])], is_linked=(1, 'Mine Fire'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13335),
        Spell('Loafylactic', [30, 97, 164], Effects(
            [['14-16', '18-20', '23-25']],
            [['17-19', '22-24', '25-28']],
            [AIR],
        ), is_linked=(1, 'Obsolescence'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13365),
        Spell('Miserliness', [40, 107, 174], Effects(
            [['20', '30', '50']],
            None,
            ['buff_pow'],
        ), stacks=10, is_linked=(1, 'Decadence'), casting={'ap': [3, 3, 3], 'cooldown': [4, 4, 4]}, spell_id=13362),
        Spell('Auriferous Shovel', [45, 112, 179], Effects(
            [['21-23', '27-31', '33-37']],
            [['25-28', '33-37', '40-44']],
            [WATER],
        ), is_linked=(1, 'Peat Bog'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13343),
        Spell('Ghostly Shovel', [55, 122, 189], Effects(
            [['17-19', '23-25', '26-28']],
            [['20-22', '27-29', '31-34']],
            [FIRE],
        ), is_linked=(1, 'Last Resort'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13336),
        Spell('Bankruptcy', [60, 127, 194], Effects(
            [['26-29', '32-36', '36-40'], ['36-39', '37-41', '47-51']],
            [['31-35', '39-44', '43-48'], ['41-45', '50-55', '55-60']],
            [AIR, AIR],
        ), aggregates=[('Target that is not a summon', [0]), ('Target that is a summon', [1])], is_linked=(1, 'Shovel Throwing'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=14278),
        Spell('Tunnel', [65, 131, 198], Effects(
            [['19-22', '23-26', '26-29']],
            [['23-26', '28-31', '31-35']],
            [EARTH],
        ), is_linked=(1, 'Spade of the Ancients'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13364),
        Spell('Shovel of the Ancients', [70, 137], Effects(
            [['31-34', '40-44']],
            [['37-41', '48-53']],
            [WATER],
        ), is_linked=(1, 'Deposit'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [1, 1], 'crit': [15, 15]}, spell_id=13345),
        Spell('Expiry', [75, 142], Effects(
            [['33-35', '41-44'], ['33-35', '41-44']],
            [['39-42', '49-53'], ['39-42', '49-53']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(1, 'Sieving'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [15, 15]}, spell_id=13333),
        Spell('Hard Cash', [95, 162], Effects(
            [['24-27', '29-33'], ['8-10', '11-13']],
            [['28-32', '35-39'], ['11-13', '14-16']],
            [AIR, AIR],
        ), is_linked=(2, 'Coin Throwing'), casting={'ap': [4, 4], 'cooldown': [3, 3], 'crit': [25, 25]}, spell_id=13353, conditional={1: 'ap_removal'}),
        Spell('Placer Mining', [100, 167], Effects(
            [['23-26', '28-32'], ['7-9', '10-12']],
            [['27-31', '34-38'], ['10-12', '13-15']],
            [WATER, WATER],
        ), is_linked=(2, 'Prime of Life'), casting={'ap': [4, 4], 'cooldown': [3, 3], 'crit': [25, 25]}, spell_id=13363, conditional={1: 'mp_removal'}),
        Spell('Collapse', [105, 172], Effects(
            [['25-28', '31-35'], ['9-11', '12-14']],
            [['30-34', '37-42'], ['12-14', '15-17']],
            [EARTH, EARTH],
        ), is_linked=(2, 'Shovel Kiss'), casting={'ap': [4, 4], 'cooldown': [3, 3], 'crit': [25, 25]}, spell_id=13352, conditional={1: 'range_removal'}),
        Spell('Firedamp Explosion', [110, 177], Effects(
            [['26-29', '30-34'], ['8-10', '11-13']],
            [['31-35', '36-41'], ['11-13', '14-16']],
            [FIRE, FIRE],
        ), is_linked=(2, 'Opportuneness'), casting={'ap': [4, 4], 'cooldown': [3, 3], 'crit': [25, 25]}, spell_id=13368, conditional={1: 'healed'}),
        Spell('Mine Fire', [130, 197], Effects(
            [['29-32', '32-36']],
            [['34-38', '38-43']],
            [FIRE],
        ), is_linked=(2, 'Mound'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=13355),
        Spell('Obsolescence', [140], Effects(
            [['26-30'], ['34-38']],
            [['31-36'], ['40-45']],
            [WATER, WATER],
        ), aggregates=[('Target that is not a summon', [0]), ('Target that is a summon', [1])], is_linked=(2, 'Loafylactic'), casting={'ap': [3], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=13360),
        Spell('Decadence', [150], Effects(
            [['10']],
            None,
            ['buff_final'],
        ), is_linked=(2, 'Miserliness'), casting={'ap': [2], 'per_turn': [2], 'per_target': [1]}, spell_id=13369),
        Spell('Peat Bog', [155], Effects(
            [['31-35'],
             ['36-40'],
             ['41-45'],
             ['46-50'],
             ['51-55'],
             ['56-60'],
             ['61-65'],
             ['66-70'],
             ['71-75'],
             ['76-80'],
             ['81-85']],
            [['37-42'],
             ['42-47'],
             ['47-52'],
             ['52-57'],
             ['57-62'],
             ['62-67'],
             ['67-72'],
             ['72-77'],
             ['77-82'],
             ['82-87'],
             ['87-92']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('0 MP used this turn', [0]),
 ('1 MP used this turn', [1]),
 ('2 MP used this turn', [2]),
 ('3 MP used this turn', [3]),
 ('4 MP used this turn', [4]),
 ('5 MP used this turn', [5]),
 ('6 MP used this turn', [6]),
 ('7 MP used this turn', [7]),
 ('8 MP used this turn', [8]),
 ('9 MP used this turn', [9]),
 ('10 MP used this turn', [10])], is_linked=(2, 'Auriferous Shovel'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=13358),
        Spell('Golden Age', [160], Effects(
            [['200']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2], 'cooldown': [3]}, spell_id=13329, waiting_buffs={0: 'later_turn'}),
        Spell('Last Resort', [165], Effects(
            [['30-34']],
            [['36-41']],
            [AIR],
        ), is_linked=(2, 'Ghostly Shovel'), casting={'ap': [3], 'cooldown': [2], 'crit': [20]}, spell_id=13372),
        Spell('Shovel Throwing', [170], Effects(
            [['34-37']],
            [['41-44']],
            [EARTH],
        ), is_linked=(2, 'Bankruptcy'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [15]}, spell_id=13330),
        Spell('Spade of the Ancients', [175], Effects(
            [['32-36']],
            [['38-43']],
            [AIR],
        ), is_linked=(2, 'Tunnel'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=13367),
        Spell('Deposit', [180], Effects(
            [['29-32'], ['29-32']],
            [['35-38'], ['35-38']],
            [FIRE, FIRE],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(2, 'Shovel of the Ancients'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=14273, delayed={1: 'turn_begin'}),
        Spell('Sieving', [185], Effects(
            [['25-29']],
            [['30-35']],
            [WATER],
        ), is_linked=(2, 'Expiry'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=13370),
        Spell('Lucky Tunnel', [190], Effects(
            [['20']],
            None,
            ['buff_pow'],
        ), stacks=11, buff_scaling={'selection_count': 11,
 'stack_offset': 1,
 'stats': {'pow': {'base': 20, 'max_effective': 10, 'per_stack': 20}},
 'type': 'mp_buff'}, casting={'ap': [3], 'cooldown': [4]}, spell_id=14274, waiting_buffs={0: 'later_turn'}),
        Spell('Lucky Shovel', [195], Effects(
            [['40']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2], 'per_turn': [1]}, spell_id=29755),
    ],
    'Feca': [
        Spell('Backlash', [1, 66, 132], Effects(
            [['17-20', '23-26', '29-33']],
            [['21-24', '27-31', '35-40']],
            [EARTH],
        ), stacks=2, is_linked=(1, 'Tetany'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12983),
        Spell('Languor', [1, 67, 133], Effects(
            [['16-18', '21-23', '27-29']],
            [['19-21', '25-27', '32-35']],
            [FIRE],
        ), stacks=2, is_linked=(1, 'Lifelessness'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12978),
        Spell('Nimbus', [1, 68, 134], Effects(
            [['13-15', '18-20', '23-25']],
            [['16-18', '21-23', '28-30']],
            [WATER],
        ), stacks=2, is_linked=(1, 'Stratus'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12984),
        Spell('Typhoon', [1, 69, 136], Effects(
            [['15-17', '20-22', '25-27']],
            [['18-20', '24-26', '30-32']],
            [AIR],
        ), stacks=2, is_linked=(1, 'Gust'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12976),
        Spell('Drowsiness', [15, 82, 149], Effects(
            [['17-19', '22-24', '27-30']],
            [['20-23', '26-29', '32-36']],
            [EARTH],
        ), is_linked=(1, 'Manœuvre'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=12977),
        Spell('Lethargy', [20, 87, 154], Effects(
            [['18-20', '23-25', '28-31']],
            [['21-23', '27-30', '34-37']],
            [FIRE],
        ), is_linked=(1, 'Gather the Flock'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12993),
        Spell('Bastion', [25, 92, 159], Effects(
            [['100', '150', '200']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2, 2, 2], 'cooldown': [4, 4, 4]}, spell_id=12995, waiting_buffs={0: 'attacked_in_close_combat_or_dispelled'}),
        Spell('Shiver', [30, 97, 164], Effects(
            [['16-18', '21-23', '26-29']],
            [['20-22', '25-28', '31-35']],
            [AIR],
        ), is_linked=(1, 'Sudden Shower'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12989),
        Spell('Bubble', [35, 102, 169], Effects(
            [['10-12', '13-15', '17-19']],
            [['13-15', '16-18', '20-23']],
            [WATER],
        ), is_linked=(1, 'Cowbell'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12994),
        Spell('Prairie', [45, 112, 179], Effects(
            [['20-22', '26-29', '31-35']],
            None,
            [AIR],
        ), aggregates=[('Glyph damage', [0])], is_linked=(1, 'Pastureland'), casting={'ap': [3, 3, 3], 'cooldown': [3, 3, 3]}, spell_id=12992, delayed={0: 'turn_begin'}),
        Spell('Valley', [50, 117, 184], Effects(
            [['18-20', '24-27', '28-32']],
            None,
            [WATER],
        ), aggregates=[('Glyph damage', [0])], is_linked=(1, 'Black Ice'), casting={'ap': [3, 3, 3], 'cooldown': [3, 3, 3]}, spell_id=12990, delayed={0: 'turn_begin'}),
        Spell('Dirt Floor', [55, 122, 189], Effects(
            [['19-22', '25-29', '29-33']],
            None,
            [EARTH],
        ), aggregates=[('Glyph damage', [0])], is_linked=(1, 'Refuge'), casting={'ap': [3, 3, 3], 'cooldown': [3, 3, 3]}, spell_id=12987, delayed={0: 'turn_begin'}),
        Spell('Scorched Dirt', [60, 127, 194], Effects(
            [['22-25', '27-30', '30-34']],
            None,
            [FIRE],
        ), aggregates=[('Glyph damage', [0])], is_linked=(1, 'Lookout'), casting={'ap': [3, 3, 3], 'cooldown': [3, 3, 3]}, spell_id=12985, delayed={0: 'turn_begin'}),
        Spell('Silbo', [70, 137], Effects(
            [['13-15', '17-19']],
            [['16-18', '20-23']],
            [AIR],
        ), is_linked=(1, "Shepherd's Crook"), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13011),
        Spell('Torpor', [75, 142], Effects(
            [['22-24', '27-30']],
            [['26-29', '32-36']],
            [EARTH],
        ), is_linked=(1, 'Getaway'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=14434),
        Spell('Distrust', [85, 152], Effects(
            [['17-18', '21-22'], ['17-18', '21-22'], ['17-18', '21-22'], ['17-18', '21-22']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Glyph damage', [0, 1, 2, 3])], is_linked=(1, 'Barrier'), casting={'ap': [2, 2], 'cooldown': [2, 2]}, spell_id=12988, delayed={0: 'turn_end', 1: 'turn_end', 2: 'turn_end', 3: 'turn_end'}),
        Spell('Tetany', [95, 162], Effects(
            [['29-32', '36-40']],
            [['35-39', '43-48']],
            [EARTH],
        ), is_linked=(2, 'Backlash'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [20, 20]}, spell_id=13017),
        Spell('Lifelessness', [100, 167], Effects(
            [['24-28', '31-35']],
            [['30-34', '38-43']],
            [FIRE],
        ), is_linked=(2, 'Languor'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=13014),
        Spell('Stratus', [105, 172], Effects(
            [['25-27', '31-34']],
            [['30-33', '37-40']],
            [WATER],
        ), is_linked=(2, 'Nimbus'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=13015),
        Spell('Gust', [110, 177], Effects(
            [['20-22', '24-26']],
            [['24-27', '29-32']],
            [AIR],
        ), is_linked=(2, 'Typhoon'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13010),
        Spell('Manœuvre', [125, 192], Effects(
            [['33-37', '38-42']],
            [['40-44', '46-50']],
            [AIR],
        ), is_linked=(2, 'Drowsiness'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [25, 25]}, spell_id=13012),
        Spell('Gather the Flock', [130, 197], Effects(
            [['33-37', '38-42']],
            [['40-44', '46-50']],
            [EARTH],
        ), is_linked=(2, 'Lethargy'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=13008),
        Spell('Sudden Shower', [140], Effects(
            [['36-40']],
            [['43-48']],
            [WATER],
        ), is_linked=(2, 'Shiver'), casting={'ap': [4], 'per_turn': [2], 'per_target': [1], 'crit': [20]}, spell_id=13022),
        Spell('Cowbell', [145], Effects(
            [['32-36']],
            [['38-43']],
            [FIRE],
        ), is_linked=(2, 'Bubble'), casting={'ap': [4], 'per_turn': [2], 'crit': [20]}, spell_id=14436),
        Spell('Pastureland', [155], Effects(
            [['31-35'], ['31-35']],
            [['37-42'], ['37-42']],
            [AIR, AIR],
        ), aggregates=[('', [0]), ('Glyph damage - State 5260', [1])], is_linked=(2, 'Prairie'), casting={'ap': [3], 'per_turn': [1], 'crit': [10]}, spell_id=13013, conditional={1: 'state'}),
        Spell('Black Ice', [160], Effects(
            [['31-35'], ['31-35']],
            [['37-42'], ['37-42']],
            [WATER, WATER],
        ), aggregates=[('', [0]), ('Glyph damage - State 5260', [1])], is_linked=(2, 'Valley'), casting={'ap': [3], 'per_turn': [1], 'crit': [10]}, spell_id=13023, conditional={1: 'state'}),
        Spell('Refuge', [165], Effects(
            [['32-36'], ['32-36']],
            [['38-43'], ['38-43']],
            [EARTH, EARTH],
        ), aggregates=[('', [0]), ('Glyph damage - State 5260', [1])], is_linked=(2, 'Dirt Floor'), casting={'ap': [3], 'per_turn': [1], 'crit': [10]}, spell_id=13021, conditional={1: 'state'}),
        Spell('Lookout', [170], Effects(
            [['30-34']],
            [['36-41']],
            [FIRE],
        ), is_linked=(2, 'Scorched Dirt'), casting={'ap': [3], 'per_turn': [1], 'crit': [10]}, spell_id=13025),
        Spell("Shepherd's Crook", [180], Effects(
            [['18-20']],
            [['22-24']],
            [FIRE],
        ), is_linked=(2, 'Silbo'), casting={'ap': [2], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=13007),
        Spell('Getaway', [185], Effects(
            [['27-29']],
            [['32-35']],
            [WATER],
        ), is_linked=(2, 'Torpor'), casting={'ap': [3], 'per_turn': [3], 'per_target': [2], 'crit': [15]}, spell_id=29045),
        Spell('Barrier', [195], Effects(
            [['21-22'], ['21-22'], ['21-22'], ['21-22']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Glyph damage', [0, 1, 2, 3])], is_linked=(2, 'Distrust'), casting={'ap': [3], 'cooldown': [3]}, spell_id=13019, conditional={0: 'glyph', 1: 'glyph', 2: 'glyph', 3: 'glyph'}),
        Spell('Reinforced Protection', [200], Effects(
            [['200'], ['200'], ['200'], ['200']],
            None,
            ['buff_str', 'buff_int', 'buff_cha', 'buff_agi'],
        ), casting={'ap': [3], 'cooldown': [3]}, spell_id=12997),
    ],
    'Foggernaut': [
        Spell('Spyglass', [1, 66, 132], Effects(
            [['15-17', '20-23', '25-29']],
            [['18-21', '24-27', '30-35']],
            [WATER],
        ), is_linked=(1, 'Corrosion'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13837),
        Spell('Mooring', [1, 67, 133], Effects(
            [['11-13', '14-16', '16-18']],
            [['14-16', '17-20', '19-22']],
            [EARTH],
        ), is_linked=(1, 'Valve'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13857),
        Spell('Torpedo', [1, 68, 134], Effects(
            [['15-17', '20-23', '25-29']],
            [['18-21', '24-28', '30-35']],
            [AIR],
        ), is_linked=(1, 'Rudder'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13865),
        Spell('Hoofbeat', [1, 69, 136], Effects(
            [['13-15', '18-21', '22-25'],
             ['16-18', '24-27', '31-34'],
             ['19-21', '30-33', '40-43'],
             ['22-24', '36-39', '49-52'],
             ['25-27', '42-45', '58-61']],
            [['16-18', '22-25', '26-30'],
             ['19-21', '28-31', '35-39'],
             ['22-24', '34-37', '44-48'],
             ['25-27', '40-43', '53-57'],
             ['28-30', '46-49', '62-66']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], is_linked=(1, 'Periscope'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13858),
        Spell('Evolution', [10, 77, 144], Effects(
            [['40', '70', '100']],
            None,
            ['buff_pow'],
        ), stacks=2, is_linked=(1, 'Hypertension'), casting={'ap': [1, 1, 1], 'per_turn': [1, 1, 1]}, spell_id=13832),
        Spell('Tide', [25, 92, 159], Effects(
            [['21-24', '27-31', '34-38']],
            [['26-29', '33-37', '41-46']],
            [WATER],
        ), is_linked=(1, 'Vapour'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=13820),
        Spell('Turbine', [30, 97, 164], Effects(
            [['17-20', '22-25', '27-31']],
            [['21-24', '26-30', '32-37']],
            [FIRE],
        ), is_linked=(1, 'Pilfer'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13874),
        Spell('Trident', [45, 112, 174], Effects(
            [['18-20', '23-26', '28-32']],
            [['21-24', '28-32', '34-38']],
            [AIR],
        ), is_linked=(1, 'Capstan'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13824),
        Spell('Backwash', [50, 117, 184], Effects(
            [['15-17', '20-23', '23-27']],
            [['18-20', '24-27', '28-32']],
            [EARTH],
        ), is_linked=(1, 'Froth'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13821),
        Spell('Sonar', [55, 122, 189], Effects(
            [['5-7', '8-10', '11-13'],
             ['5-7', '8-10', '11-13'],
             ['5-7', '8-10', '11-13'],
             ['5-7', '8-10', '11-13']],
            [['8-10', '11-13', '14-16'],
             ['8-10', '11-13', '14-16'],
             ['8-10', '11-13', '14-16'],
             ['8-10', '11-13', '14-16']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Ambush'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13873),
        Spell('Torrent', [60, 127, 194], Effects(
            [['22-25', '27-30', '30-34']],
            [['26-30', '32-36', '36-41']],
            [WATER],
        ), is_linked=(1, 'Harmattan'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13822),
        Spell('First Aid', [65, 131, 198], Effects(
            [['18-21', '22-26', '25-29'],
             ['18-21', '22-26', '25-29'],
             ['18-21', '22-26', '25-29'],
             ['18-21', '22-26', '25-29']],
            [['22-25', '27-31', '30-35'],
             ['22-25', '27-31', '30-35'],
             ['22-25', '27-31', '30-35'],
             ['22-25', '27-31', '30-35']],
            [EARTH, FIRE, WATER, AIR],
            heals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13836),
        Spell('Anchor', [70, 137], Effects(
            [['27-30', '35-38']],
            [['33-36', '42-46']],
            [EARTH],
        ), is_linked=(1, 'Short-Circuit'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13827),
        Spell('Corrosion', [95, 162], Effects(
            [['13-14', '17-19']],
            [['16-18', '20-22']],
            [AIR],
        ), is_linked=(2, 'Spyglass'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [5, 5]}, spell_id=13866),
        Spell('Valve', [100, 167], Effects(
            [['10-12', '13-15'], ['10-12', '13-15']],
            [['13-15', '16-18'], ['13-15', '16-18']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(2, 'Mooring'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [5, 5]}, spell_id=13867),
        Spell('Rudder', [105, 172], Effects(
            [['26-29', '31-34']],
            [['32-35', '37-41']],
            [EARTH],
        ), is_linked=(2, 'Torpedo'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=13828),
        Spell('Periscope', [110, 177], Effects(
            [['24-28', '28-32']],
            [['29-33', '34-38']],
            [WATER],
        ), is_linked=(2, 'Hoofbeat'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13870),
        Spell('Hypertension', [120, 187], Effects(
            [['150', '200']],
            None,
            ['buff_pow'],
        ), is_linked=(2, 'Evolution'), casting={'ap': [2, 2], 'cooldown': [2, 2]}, spell_id=13868),
        Spell('Vapour', [135], Effects(
            [['29-33']],
            [['35-40']],
            [FIRE],
        ), is_linked=(2, 'Tide'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=13826),
        Spell('Pilfer', [140], Effects(
            [['33-37'], ['23-25']],
            [['40-44'], ['28-30']],
            [AIR, AIR],
        ), is_linked=(2, 'Turbine'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=13823, conditional={1: 'pushback'}),
        Spell('Capstan', [155], Effects(
            [['29-33']],
            [['35-40']],
            [EARTH],
        ), is_linked=(2, 'Trident'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=13875),
        Spell('Froth', [160], Effects(
            [['32-36']],
            [['38-43']],
            [WATER],
        ), is_linked=(2, 'Backwash'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=13825),
        Spell('Ambush', [165], Effects(
            [['7-9'], ['7-9'], ['7-9'], ['7-9']],
            [['10-12'], ['10-12'], ['10-12'], ['10-12']],
            [WATER, EARTH, FIRE, AIR],
        ), is_linked=(2, 'Sonar'), casting={'ap': [4], 'per_turn': [1], 'crit': [5]}, spell_id=13835),
        Spell('Harmattan', [170], Effects(
            [['31-35']],
            [['37-42']],
            [AIR],
        ), is_linked=(2, 'Torrent'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=13861),
        Spell('Short-Circuit', [180], Effects(
            [['33-37']],
            [['40-44']],
            [FIRE],
        ), is_linked=(2, 'Anchor'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=13872),
    ],
    'Forgelance': [
        Spell('Biting Trident', [1, 66, 132], Effects(
            [['13-15', '17-19', '21-24']],
            [['16-18', '20-23', '25-29']],
            [WATER],
        ), is_linked=(1, 'Maelstrom'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23393),
        Spell('Collapse', [1, 67, 133], Effects(
            [['13-15', '16-18', '20-22']],
            [['16-18', '19-21', '24-26']],
            [EARTH],
        ), is_linked=(1, 'Cyclone Lancer'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=23736),
        Spell('Burning Estoc', [1, 68, 134], Effects(
            [['17-19', '22-25', '28-32']],
            [['20-23', '26-30', '34-38']],
            [FIRE],
        ), is_linked=(1, 'Octave'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23754),
        Spell('Brass Volley', [1, 69, 136], Effects(
            [['14-16', '18-20', '22-25']],
            [['17-19', '21-24', '26-30']],
            [AIR],
        ), is_linked=(1, 'Upheaval'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23741),
        Spell('Heroic Charge', [10, 77, 144], Effects(
            [['17-20', '23-27', '29-33'],
             ['17-20', '23-27', '29-33'],
             ['17-20', '23-27', '29-33'],
             ['17-20', '23-27', '29-33']],
            [['21-24', '28-32', '35-40'],
             ['21-24', '28-32', '35-40'],
             ['21-24', '28-32', '35-40'],
             ['21-24', '28-32', '35-40']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=23824),
        Spell('Lance of the Lake', [15, 82, 149], Effects(
            [['13-15', '17-20', '22-25']],
            [['16-18', '21-23', '26-30']],
            [WATER],
        ), is_linked=(1, 'Seismic Pike'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23432),
        Spell('Slingshot', [20, 87, 154], Effects(
            [['15-17', '19-21', '25-28']],
            [['18-20', '22-25', '30-34']],
            [EARTH],
        ), is_linked=(1, 'Lightning-Javelin'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23719),
        Spell('Fire Lance', [30, 97, 164], Effects(
            [['11-13', '14-17', '18-21'],
             ['14-16', '18-21', '23-26'],
             ['17-19', '22-25', '28-31'],
             ['20-22', '26-29', '33-36'],
             ['23-25', '30-33', '38-41']],
            [['14-17', '18-21', '22-26'],
             ['17-20', '22-25', '27-31'],
             ['20-23', '26-29', '32-36'],
             ['23-26', '30-33', '37-41'],
             ['26-29', '34-37', '42-46']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Brass Rain'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23263, stacks_on_recast=True),
        Spell('No Myr Javelin', [35, 102, 169], Effects(
            [['16-18', '21-24', '26-30']],
            [['19-21', '25-29', '31-36']],
            [AIR],
        ), is_linked=(1, 'Spicy Mill'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=23734),
        Spell('Balestra', [40, 107, 174], Effects(
            [['18-20', '23-25', '28-31']],
            [['21-23', '27-30', '34-37']],
            [WATER],
        ), is_linked=(1, 'Windmill'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=23434),
        Spell('Earthen Weakness', [45, 112, 179], Effects(
            [['8-10', '11-13', '14-16']],
            [['11-13', '14-16', '17-19']],
            [EARTH],
        ), is_linked=(1, 'Lunge'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=23726),
        Spell('Kyrja', [50, 117, 184], Effects(
            [['18-20', '24-27', '28-32'],
             ['18-20', '24-27', '28-32'],
             ['18-20', '24-27', '28-32'],
             ['18-20', '24-27', '28-32']],
            [['21-24', '29-33', '34-38'],
             ['21-24', '29-33', '34-38'],
             ['21-24', '29-33', '34-38'],
             ['21-24', '29-33', '34-38']],
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Vajra'), casting={'ap': [3, 3, 3], 'cooldown': [3, 3, 3], 'crit': [25, 25, 25]}, spell_id=23823),
        Spell('Muspel', [55, 122, 189], Effects(
            [['18-21', '24-28', '28-32'],
             ['26-29', '34-38', '40-44'],
             ['34-37', '44-48', '52-56'],
             ['42-45', '54-58', '64-68'],
             ['50-53', '64-68', '76-80']],
            [['22-25', '29-33', '34-38'],
             ['30-33', '39-43', '46-50'],
             ['38-41', '49-53', '58-62'],
             ['46-49', '59-63', '70-74'],
             ['54-57', '69-73', '82-86']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Ydra'), casting={'ap': [4, 4, 4], 'cooldown': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=23750),
        Spell('Iron Prelude', [60, 127, 194], Effects(
            [['100', '150', '200']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2, 2, 2], 'cooldown': [2, 2, 2]}, spell_id=23841),
        Spell('Middle Earth', [65, 131, 198], Effects(
            [['22-25', '27-30', '30-34'], ['30', '40', '50']],
            [['27-30', '32-36', '36-41'], ['30', '40', '50']],
            [EARTH, 'buff_pow'],
        ), stacks=4, is_linked=(1, 'Disengaging'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=23738),
        Spell('Jormun', [75, 142], Effects(
            [['24-27', '30-34'], ['21-24', '26-30']],
            [['29-33', '36-41'], ['25-29', '31-36']],
            [WATER, WATER],
        ), is_linked=(1, 'Hot Iron'), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [15, 15]}, spell_id=23268, conditional={1: 'on_the_caster'}),
        Spell('Noa', [85, 152], Effects(
            [['19-21', '23-26'], ['21-23', '26-29']],
            [['22-25', '28-31'], ['25-28', '31-35']],
            [AIR, AIR],
        ), is_linked=(1, 'Elding'), casting={'ap': [4, 4], 'cooldown': [2, 2], 'crit': [25, 25]}, spell_id=23735, conditional={1: 'pushback'}),
        Spell('Maelstrom', [95, 162], Effects(
            [['26-29', '32-36']],
            [['31-35', '38-43']],
            [FIRE],
        ), is_linked=(2, 'Biting Trident'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=23747),
        Spell('Cyclone Lancer', [100, 167], Effects(
            [['25-27', '31-33']],
            [['30-32', '37-40']],
            [AIR],
        ), is_linked=(2, 'Collapse'), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [15, 15]}, spell_id=23729),
        Spell('Octave', [105, 172], Effects(
            [['13-15', '16-18']],
            [['16-18', '19-22']],
            [WATER],
        ), is_linked=(2, 'Burning Estoc'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [5, 5]}, spell_id=23391),
        Spell('Upheaval', [110, 177], Effects(
            [['23-27', '29-33']],
            [['28-32', '35-40']],
            [EARTH],
        ), is_linked=(2, 'Brass Volley'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=23731),
        Spell('Parry', [115, 182], Effects(
            [['21-24', '26-30'], ['21-24', '26-30'], ['21-24', '26-30'], ['21-24', '26-30']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [2, 2], 'cooldown': [2, 2]}, spell_id=23386),
        Spell('Seismic Pike', [125, 192], Effects(
            [['21-24', '26-29']],
            [['25-29', '31-36']],
            [EARTH],
        ), is_linked=(2, 'Lance of the Lake'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=23720),
        Spell('Lightning-Javelin', [130, 197], Effects(
            [['23-26', '28-32']],
            [['28-31', '35-39']],
            [WATER],
        ), is_linked=(2, 'Slingshot'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=23392),
        Spell('Brass Rain', [140], Effects(
            [['19-21']],
            [['23-25']],
            [AIR],
        ), stacks=2, is_linked=(2, 'Fire Lance'), casting={'ap': [2], 'per_turn': [1], 'crit': [10]}, spell_id=24219),
        Spell('Spicy Mill', [145], Effects(
            [['24-28'], ['24-28']],
            [['29-34'], ['29-34']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(2, 'No Myr Javelin'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=23755),
        Spell('Windmill', [150], Effects(
            [['29-33']],
            [['35-40']],
            [AIR],
        ), is_linked=(2, 'Balestra'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=23742),
        Spell('Lunge', [155], Effects(
            [['12-14']],
            [['15-18']],
            [FIRE],
        ), is_linked=(2, 'Earthen Weakness'), casting={'ap': [2], 'per_turn': [1], 'crit': [10]}, spell_id=23753),
        Spell('Vajra', [160], Effects(
            [['39-44'], ['39-44'], ['39-44'], ['39-44']],
            [['47-53'], ['47-53'], ['47-53'], ['47-53']],
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Kyrja'), casting={'ap': [4], 'cooldown': [3], 'crit': [25]}, spell_id=23829),
        Spell('Ydra', [165], Effects(
            [['44-50']],
            [['53-60']],
            [EARTH],
        ), stacks=8, is_linked=(2, 'Muspel'), casting={'ap': [4], 'cooldown': [2], 'crit': [25]}, spell_id=23723),
        Spell('Disengaging', [175], Effects(
            [['29-32']],
            [['35-38']],
            [AIR],
        ), is_linked=(2, 'Middle Earth'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=23743),
        Spell('Hot Iron', [185], Effects(
            [['30-34']],
            [['36-41']],
            [FIRE],
        ), is_linked=(2, 'Jormun'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=23756),
        Spell('Elding', [195], Effects(
            [['36-40']],
            [['43-48']],
            [WATER],
        ), is_linked=(2, 'Noa'), casting={'ap': [4], 'cooldown': [2], 'crit': [25]}, spell_id=23396),
        Spell('Holmgang', [200], Effects(
            [['34-38'], ['34-38'], ['34-38'], ['34-38']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Glyph damage - Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [4], 'cooldown': [4]}, spell_id=23846, conditional={0: 'aura', 1: 'aura', 2: 'aura', 3: 'aura'}),
    ],
    'Huppermage': [
        Spell('Ether', [1, 66, 132], Effects(
            [['15-17', '20-22', '25-28']],
            [['18-20', '23-26', '30-34']],
            [AIR],
        ), is_linked=(1, 'Cataract'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13669),
        Spell('Seismic Shockwave', [1, 67, 133], Effects(
            [['15-17', '20-22', '25-28']],
            [['18-20', '23-26', '30-34']],
            [EARTH],
        ), is_linked=(1, 'Ember'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13668),
        Spell('Flamethrower', [1, 68, 134], Effects(
            [['15-17', '20-23', '26-29']],
            [['19-21', '24-27', '31-35']],
            [FIRE],
        ), is_linked=(1, 'Telluric Lances'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13666),
        Spell('Stalagmite', [1, 69, 136], Effects(
            [['17-19', '23-25', '29-32']],
            [['21-23', '27-30', '35-38']],
            [WATER],
        ), is_linked=(1, 'Celestial Wave'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13667),
        Spell('Runification', [5, 72, 139], Effects(
            [['9', '12', '15'],
             ['9', '12', '15'],
             ['9', '12', '15'],
             ['9', '12', '15'],
             ['30', '40', '50'],
             ['30', '40', '50'],
             ['30', '40', '50'],
             ['30', '40', '50']],
            None,
            [EARTH, FIRE, WATER, AIR, 'buff_str', 'buff_int', 'buff_cha', 'buff_agi'],
            steals=[True, True, True, True, False, False, False, False],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], stacks=6, is_linked=(1, 'Manifestation'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2]}, spell_id=13670),
        Spell('Elemental Drain', [10, 77, 144], Effects(
            [['14-16', '19-21', '23-26'],
             ['14-16', '19-21', '23-26'],
             ['14-16', '19-21', '23-26'],
             ['14-16', '19-21', '23-26']],
            [['17-19', '22-25', '28-31'],
             ['17-19', '22-25', '28-31'],
             ['17-19', '22-25', '28-31'],
             ['17-19', '22-25', '28-31']],
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('State 292', [0]), ('State 290', [1]), ('State 291', [2]), ('State 293', [3])], is_linked=(1, 'Tribute'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13672),
        Spell('Meteor', [15, 82, 149], Effects(
            [['17-19', '22-24', '27-30']],
            [['20-23', '26-29', '32-36']],
            [EARTH],
        ), is_linked=(1, 'Avalanche'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13675),
        Spell('Astral Blade', [20, 87, 154], Effects(
            [['18-20', '23-26', '29-32']],
            [['22-24', '28-31', '35-38']],
            [AIR],
        ), is_linked=(1, 'Deflagration'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13679),
        Spell('Sun Lance', [30, 97, 164], Effects(
            [['18-20', '23-26', '29-32']],
            [['22-24', '28-31', '35-38']],
            [FIRE],
        ), is_linked=(1, 'Comet'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13723),
        Spell('Flood', [35, 102, 169], Effects(
            [['17-19', '22-24', '27-30']],
            [['20-23', '26-29', '32-36']],
            [WATER],
        ), is_linked=(1, 'Asteroid'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13721),
        Spell('Journey', [40, 107, 174], Effects(
            [['19-21', '24-27', '30-33'],
             ['19-21', '24-27', '30-33'],
             ['19-21', '24-27', '30-33'],
             ['19-21', '24-27', '30-33']],
            [['23-25', '29-32', '36-40'],
             ['23-25', '29-32', '36-40'],
             ['23-25', '29-32', '36-40'],
             ['23-25', '29-32', '36-40']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('State 292', [0]), ('State 290', [1]), ('State 291', [2]), ('State 293', [3])], casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=13683),
        Spell('Contribution', [45, 112, 179], Effects(
            [['150', '150', '150']],
            None,
            ['buff_pow'],
        ), stacks=2, casting={'ap': [2, 2, 2], 'cooldown': [2, 2, 2]}, spell_id=13701),
        Spell('Burning Stroke', [50, 117, 184], Effects(
            [['21-23', '28-31', '33-37']],
            [['25-28', '34-38', '40-44']],
            [FIRE],
        ), is_linked=(1, 'Stalactite'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=13680),
        Spell('Glacier', [55, 122, 189], Effects(
            [['21-24', '28-32', '32-36']],
            [['25-28', '33-37', '38-43']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Volcano'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=13676),
        Spell('Flurry', [60, 127, 194], Effects(
            [['21-24', '26-30', '29-33']],
            [['25-29', '31-35', '35-40']],
            [AIR],
            steals=[True],
        ), is_linked=(1, 'Breach'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=13678),
        Spell('Storm', [65, 132, 199], Effects(
            [['24-27', '29-32', '32-36']],
            [['29-32', '34-38', '38-43']],
            [EARTH],
        ), is_linked=(1, 'Hurricane'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=13674),
        Spell('Runic Overcharge', [80, 147], Effects(
            [['7', '10'], ['7', '10'], ['7', '10'], ['7', '10']],
            None,
            [WATER, FIRE, AIR, EARTH],
        ), is_linked=(1, 'Sublimation'), casting={'ap': [3, 3], 'per_turn': [1, 1]}, spell_id=13724),
        Spell('Supernova', [90, 157], Effects(
            [['15-17', '19-21'],
             ['15-17', '19-21'],
             ['15-17', '19-21'],
             ['15-17', '19-21'],
             ['7-9', '9-11'],
             ['7-9', '9-11'],
             ['7-9', '9-11'],
             ['7-9', '9-11']],
            [['18-20', '23-25'],
             ['18-20', '23-25'],
             ['18-20', '23-25'],
             ['18-20', '23-25'],
             ['10-12', '12-14'],
             ['10-12', '12-14'],
             ['10-12', '12-14'],
             ['10-12', '12-14']],
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Hit in worst element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], is_linked=(1, 'Arcane Torrent'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=32033),
        Spell('Cataract', [95, 162], Effects(
            [['11-13', '14-16'], ['11-13', '14-16']],
            [['14-16', '17-19'], ['14-16', '17-19']],
            [WATER, WATER],
        ), aggregates=[('', [0])], is_linked=(2, 'Ether'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=13711),
        Spell('Celestial Wave', [110, 177], Effects(
            [['9-11', '12-14'], ['9-11', '12-14']],
            [['12-14', '15-17'], ['12-14', '15-17']],
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(2, 'Stalagmite'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=13708),
        Spell('Telluric Lances', [105, 172], Effects(
            [['9-11', '11-13'], ['9-11', '11-13']],
            [['12-14', '14-16'], ['12-14', '14-16']],
            [EARTH, EARTH],
        ), aggregates=[('', [0])], is_linked=(2, 'Flamethrower'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=13709),
        Spell('Ember', [100, 167], Effects(
            [['10-12', '13-15'], ['10-12', '13-15']],
            [['13-15', '16-18'], ['13-15', '16-18']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(2, 'Seismic Shockwave'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=13712),
        Spell('Manifestation', [115, 182], Effects(
            [['12', '15'],
             ['12', '15'],
             ['12', '15'],
             ['12', '15'],
             ['40', '50'],
             ['40', '50'],
             ['40', '50'],
             ['40', '50']],
            None,
            [EARTH, FIRE, WATER, AIR, 'buff_str', 'buff_int', 'buff_cha', 'buff_agi'],
            steals=[True, True, True, True, False, False, False, False],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], stacks=6, is_linked=(2, 'Runification'), casting={'ap': [2, 2], 'per_turn': [2, 2]}, spell_id=13710),
        Spell('Tribute', [120, 187], Effects(
            [['16-18', '19-21'],
             ['16-18', '19-21'],
             ['16-18', '19-21'],
             ['16-18', '19-21'],
             ['150', '150']],
            [['20-22', '23-25'],
             ['20-22', '23-25'],
             ['20-22', '23-25'],
             ['20-22', '23-25'],
             ['150', '150']],
            [EARTH, FIRE, WATER, AIR, 'buff_pow'],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3]), ('', [4])], is_linked=(2, 'Elemental Drain'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [10, 10]}, spell_id=13713),
        Spell('Avalanche', [125, 192], Effects(
            [['24-27', '28-31']],
            [['29-32', '34-37']],
            [WATER],
        ), is_linked=(2, 'Meteor'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13677),
        Spell('Deflagration', [130, 197], Effects(
            [['24-27', '27-30']],
            [['29-32', '32-36']],
            [FIRE],
        ), is_linked=(2, 'Astral Blade'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13681),
        Spell('Comet', [140], Effects(
            [['27-30']],
            [['32-36']],
            [AIR],
        ), is_linked=(2, 'Sun Lance'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=13726),
        Spell('Asteroid', [145], Effects(
            [['25-28']],
            [['30-34']],
            [EARTH],
        ), is_linked=(2, 'Flood'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=13715),
        Spell('Stalactite', [160], Effects(
            [['23-25']],
            [['28-30']],
            [WATER],
        ), is_linked=(2, 'Burning Stroke'), casting={'ap': [2], 'per_turn': [3], 'per_target': [1], 'crit': [10]}, spell_id=13717),
        Spell('Hurricane', [175], Effects(
            [['21-23']],
            [['25-28']],
            [AIR],
        ), is_linked=(2, 'Storm'), casting={'ap': [2], 'per_turn': [3], 'per_target': [1], 'crit': [10]}, spell_id=13714),
        Spell('Breach', [170], Effects(
            [['16-18']],
            [['19-22']],
            [EARTH],
            steals=[True],
        ), is_linked=(2, 'Flurry'), casting={'ap': [2], 'per_turn': [3], 'per_target': [1], 'crit': [10]}, spell_id=13725),
        Spell('Volcano', [165], Effects(
            [['17-19']],
            [['20-23']],
            [FIRE],
            steals=[True],
        ), is_linked=(2, 'Glacier'), casting={'ap': [2], 'per_turn': [3], 'per_target': [1], 'crit': [10]}, spell_id=13718),
        Spell('Sublimation', [190], Effects(
            [['50'], ['50'], ['50'], ['50']],
            None,
            ['buff_str', 'buff_int', 'buff_cha', 'buff_agi'],
        ), is_linked=(2, 'Runic Overcharge'), casting={'ap': [2], 'cooldown': [2]}, spell_id=13684, waiting_buffs={0: 'earth_attack_suffered', 1: 'fire_attack_suffered', 2: 'water_attack_suffered', 3: 'air_attack_suffered'}),
        Spell('Arcane Torrent', [200], Effects(
            [['2'],
             ['2'],
             ['2'],
             ['2'],
             ['4'],
             ['4'],
             ['4'],
             ['4'],
             ['6'],
             ['6'],
             ['6'],
             ['6'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['14'],
             ['14'],
             ['14'],
             ['14']],
            [['4'],
             ['4'],
             ['4'],
             ['4'],
             ['6'],
             ['6'],
             ['6'],
             ['6'],
             ['8'],
             ['8'],
             ['8'],
             ['8'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['14'],
             ['14'],
             ['14'],
             ['14'],
             ['16'],
             ['16'],
             ['16'],
             ['16']],
            [AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER],
        ), aggregates=[('Stack 0', [0, 1, 2, 3]),
 ('Stack 1', [4, 5, 6, 7]),
 ('Stack 2', [8, 9, 10, 11]),
 ('Stack 3', [12, 13, 14, 15]),
 ('Stack 4', [16, 17, 18, 19]),
 ('Stack 5', [20, 21, 22, 23]),
 ('Stack 6', [24, 25, 26, 27])], stacks=6, is_linked=(2, 'Supernova'), casting={'ap': [3], 'cooldown': [2], 'crit': [10]}, spell_id=14342),
    ],
    'Iop': [
        Spell('Pressure', [1, 66, 132], Effects(
            [['16-18', '20-23', '26-30']],
            [['19-21', '24-28', '31-36']],
            [EARTH],
        ), stacks=2, is_linked=(1, 'Fracture'), casting={'ap': [3, 3, 3], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13106),
        Spell('Fervour', [1, 67, 133], Effects(
            [['9-11', '13-15', '16-19']],
            [['12-14', '16-18', '20-23']],
            [WATER],
        ), is_linked=(1, 'Threat'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=14676),
        Spell('Chopper', [1, 68, 134], Effects(
            [['17-19', '22-25', '28-32']],
            [['20-23', '26-30', '34-38']],
            [FIRE],
        ), is_linked=(1, 'Accumulation'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13115),
        Spell('Divine Sword', [1, 69, 136], Effects(
            [['14-17', '19-22', '24-28'], ['10', '20', '30']],
            [['18-21', '23-26', '29-34'], ['10', '20', '30']],
            [AIR, 'buff_dam'],
        ), is_linked=(1, 'Sword of Judgement'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13110),
        Spell('Intimidation', [5, 72, 139], Effects(
            [['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10']],
            [['7-9', '9-11', '11-13'],
             ['7-9', '9-11', '11-13'],
             ['7-9', '9-11', '11-13'],
             ['7-9', '9-11', '11-13']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13108),
        Spell('Concentration', [15, 82, 149], Effects(
            [['13-15', '16-19', '20-24'], ['19-21', '25-28', '30-34']],
            [['16-19', '20-24', '25-30'], ['24-27', '30-34', '37-42']],
            [EARTH, EARTH],
        ), aggregates=[('Target that is not a summon', [0]), ('Target that is a summon', [1])], is_linked=(1, 'Sentence'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 4], 'per_target': [2, 2, 3], 'crit': [5, 5, 5]}, spell_id=13123),
        Spell('Outpouring', [20, 87, 154], Effects(
            [['24-27', '31-34', '38-42']],
            [['29-32', '37-40', '46-50']],
            [WATER],
        ), is_linked=(1, 'Destructive Ring'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13126),
        Spell('Breath', [30, 97, 164], Effects(
            [['8-10', '10-12', '13-15']],
            [['11-13', '13-15', '16-18']],
            [AIR],
        ), is_linked=(1, 'Gathering'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=13116),
        Spell('Destructive Sword', [35, 102, 169], Effects(
            [['20-23', '26-29', '32-36']],
            [['24-27', '31-35', '38-43']],
            [FIRE],
        ), stacks=2, is_linked=(1, 'Castigation'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13119),
        Spell('Power', [40, 107, 174], Effects(
            [['150', '200', '300'], ['40', '80', '120']],
            [['180', '240', '350'], ['60', '100', '140']],
            ['buff_pow', 'buff_pshdam'],
        ), casting={'ap': [3, 3, 3], 'cooldown': [4, 4, 4], 'crit': [25, 25, 25]}, spell_id=13118),
        Spell('Strengthstorm', [45, 112, 179], Effects(
            [['17-19', '22-25', '27-30'],
             ['17-19', '22-25', '27-30'],
             ['24-27', '32-35', '38-42']],
            [['20-23', '26-29', '32-35'],
             ['20-23', '26-29', '32-35'],
             ['29-33', '38-42', '46-50']],
            [FIRE, FIRE, FIRE],
        ), aggregates=[('', [0]), ('', [2])], stacks=2, is_linked=(1, 'Pounding'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13121),
        Spell('Endurance', [50, 117, 184], Effects(
            [['22-25', '27-30', '30-34']],
            [['27-30', '32-36', '36-41']],
            [WATER],
        ), is_linked=(1, 'Pygmachia'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13133),
        Spell('Sword of Iop', [60, 127, 194], Effects(
            [['27-30', '33-37', '37-41']],
            [['32-36', '40-44', '44-49']],
            [EARTH],
        ), is_linked=(1, 'Cleaver'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13125),
        Spell('Celestial Sword', [70, 137], Effects(
            [['28-31', '36-40']],
            [['34-37', '43-48']],
            [AIR],
        ), is_linked=(1, 'Zenith'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13122),
        Spell('Sword of Fate', [80, 147], Effects(
            [['31-34', '38-42'], ['61-64', '78-82']],
            [['37-40', '46-50'], ['67-70', '86-90']],
            [FIRE, FIRE],
        ), is_linked=(1, 'Tumult'), casting={'ap': [4, 4], 'cooldown': [2, 2], 'crit': [25, 25]}, spell_id=13111, conditional={1: 'later_cast_2_turns'}),
        Spell('Fit of Rage', [90, 157], Effects(
            [['23-26', '28-32'], ['43-46', '48-52'], ['63-66', '68-72']],
            [['27-31', '34-38'], ['47-51', '54-58'], ['67-71', '74-78']],
            [EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]), ('Stack 1', [1]), ('Stack 2', [2])], stacks=2, is_linked=(1, "Iop's Wrath"), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [15, 15]}, spell_id=13156),
        Spell('Fracture', [95, 162], Effects(
            [['26-29', '32-36']],
            [['31-35', '38-43']],
            [AIR],
        ), stacks=2, is_linked=(2, 'Pressure'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13139),
        Spell('Threat', [100, 167], Effects(
            [['21-23', '26-28']],
            [['25-27', '31-34']],
            [WATER],
        ), is_linked=(2, 'Fervour'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [10, 10]}, spell_id=13130),
        Spell('Accumulation', [105, 172], Effects(
            [['19-22', '22-26'], ['39-42', '46-50']],
            [['22-27', '26-31'], ['42-47', '50-55']],
            [EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]), ('Stack 1', [1])], is_linked=(2, 'Chopper'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [10, 10]}, spell_id=13138, stacks_on_recast=True),
        Spell('Sword of Judgement', [110, 177], Effects(
            [['26-30', '31-35'], ['41-44', '48-52']],
            [['32-36', '37-42'], ['49-53', '58-62']],
            [WATER, WATER],
        ), is_linked=(2, 'Divine Sword'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=13117, delayed={1: 'later_turn'}),
        Spell('Agitation', [120, 187], Effects(
            [['15', '20']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2, 2], 'cooldown': [2, 2]}, spell_id=13143, waiting_buffs={0: 'target_uses_mp'}),
        Spell('Sentence', [125, 192], Effects(
            [['11-14', '13-16'], ['23-26', '26-30']],
            [['15-18', '17-20'], ['27-31', '32-36']],
            [FIRE, FIRE],
        ), is_linked=(2, 'Concentration'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [1, 1], 'crit': [5, 5]}, spell_id=13147, conditional={1: 'around_the_target_at_turn_end'}, delayed={1: 'turn_end'}),
        Spell('Destructive Ring', [130, 197], Effects(
            [['22-25', '24-28']],
            [['26-30', '29-34']],
            [AIR],
        ), is_linked=(2, 'Outpouring'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13135),
        Spell('Gathering', [140], Effects(
            [['22-25']],
            [['26-30']],
            [FIRE],
        ), is_linked=(2, 'Breath'), casting={'ap': [3], 'per_turn': [1], 'crit': [15]}, spell_id=13136),
        Spell('Castigation', [145], Effects(
            [['28-31']],
            [['34-37']],
            [WATER],
        ), stacks=2, is_linked=(2, 'Destructive Sword'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=14818),
        Spell('Pounding', [155], Effects(
            [['27-30']],
            [['32-36']],
            [AIR],
        ), is_linked=(2, 'Strengthstorm'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=13131),
        Spell('Pygmachia', [160], Effects(
            [['9-11'], ['27-29'], ['45-47'], ['63-65']],
            [['12-14'], ['30-32'], ['48-50'], ['66-68']],
            [EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]), ('Stack 1', [1]), ('Stack 2', [2]), ('Stack 3', [3])], is_linked=(2, 'Endurance'), casting={'ap': [2], 'per_turn': [4], 'per_target': [1], 'crit': [5]}, spell_id=13146, stacks_on_recast=True),
        Spell('Cleaver', [170], Effects(
            [['47-53']],
            [['56-64']],
            [WATER],
        ), is_linked=(2, 'Sword of Iop'), casting={'ap': [5], 'per_turn': [2], 'crit': [20]}, spell_id=13134),
        Spell('Zenith', [180], Effects(
            [['27-29'], ['52-58']],
            [['31-35'], ['64-70']],
            [AIR, AIR],
        ), is_linked=(2, 'Celestial Sword'), casting={'ap': [5], 'per_turn': [1], 'crit': [25]}, spell_id=13145),
        Spell('Tumult', [190], Effects(
            [['39-41'], ['59-61'], ['79-81'], ['99-101']],
            [['43-45'], ['63-65'], ['83-85'], ['103-105']],
            [FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 1', [0]), ('Stack 2', [1]), ('Stack 3', [2]), ('Stack 4', [3])], is_linked=(2, 'Sword of Fate'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=13144),
        Spell("Iop's Wrath", [200], Effects(
            [['81-100'], ['191-210']],
            [['107-130'], ['217-240']],
            [EARTH, EARTH],
        ), is_linked=(2, 'Fit of Rage'), casting={'ap': [7], 'cooldown': [3], 'crit': [25]}, spell_id=13124, conditional={1: 'later_cast_3_turns'}),
    ],
    'Masqueraider': [
        Spell('Brincaderia', [1, 66, 132], Effects(
            [['7-9', '10-12', '13-15']],
            [['10-12', '13-15', '16-18']],
            [FIRE],
        ), is_linked=(1, 'Picada'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13425),
        Spell('Catalepsy', [1, 67, 133], Effects(
            [['13-15', '18-20', '23-25']],
            [['16-18', '22-24', '28-30']],
            [EARTH],
            steals=[True],
        ), is_linked=(1, 'Apostasy'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13420),
        Spell('Parafuso', [1, 68, 134], Effects(
            [['13-15', '17-19', '21-24']],
            [['16-18', '20-23', '25-29']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Martelo'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13391),
        Spell('Cavalcade', [1, 69, 136], Effects(
            [['23-25', '30-33', '38-42']],
            [['27-30', '36-39', '46-50']],
            [AIR],
        ), is_linked=(1, 'Decoy'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=13415),
        Spell('Shove Off', [15, 82, 149], Effects(
            [['6-7', '7-8', '8-9'],
             ['6-7', '7-8', '8-9'],
             ['6-7', '7-8', '8-9'],
             ['6-7', '7-8', '8-9']],
            [['8-9', '9-10', '10-11'],
             ['8-9', '9-10', '10-11'],
             ['8-9', '9-10', '10-11'],
             ['8-9', '9-10', '10-11']],
            [FIRE, EARTH, WATER, AIR],
        ), casting={'ap': [3, 3, 3], 'cooldown': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13403),
        Spell('Ponteira', [25, 92, 159], Effects(
            [['14-16', '19-21', '23-26']],
            [['17-20', '22-25', '28-31']],
            [WATER],
        ), is_linked=(1, 'Agular'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13422),
        Spell('Furia', [35, 102, 169], Effects(
            [['21-23', '28-31', '35-39'], ['20', '30', '40']],
            [['25-28', '34-38', '42-47'], ['20', '30', '40']],
            [EARTH, 'buff_dam'],
        ), is_linked=(1, 'Bocciara'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=13394),
        Spell('Capering', [45, 112, 179], Effects(
            [['20-23', '26-29', '31-35']],
            [['24-27', '31-35', '37-42']],
            [AIR],
        ), is_linked=(1, 'Purgatorio'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13395),
        Spell('Inferno', [55, 122, 189], Effects(
            [['27-29', '36-39', '41-45'], ['100', '150', '200']],
            [['32-35', '43-47', '49-54'], ['100', '150', '200']],
            [FIRE, 'buff_pow'],
        ), is_linked=(1, 'Distance'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=13423),
        Spell('Apathy', [65, 131, 198], Effects(
            [['23-26', '28-31', '31-35']],
            [['28-31', '33-37', '37-42']],
            [EARTH],
        ), is_linked=(1, 'Retention'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=13393),
        Spell('Boliche', [70, 137], Effects(
            [['23-25', '29-32']],
            [['27-30', '35-38']],
            [WATER],
        ), is_linked=(1, 'Ronda'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [25, 25]}, spell_id=13396),
        Spell('Carnavalo', [90, 157], Effects(
            [['19-23', '24-28'],
             ['19-23', '24-28'],
             ['19-23', '24-28'],
             ['19-23', '24-28'],
             ['29-33', '39-43'],
             ['29-33', '39-43'],
             ['29-33', '39-43'],
             ['29-33', '39-43']],
            [['24-28', '29-34'],
             ['24-28', '29-34'],
             ['24-28', '29-34'],
             ['24-28', '29-34'],
             ['34-38', '45-50'],
             ['34-38', '45-50'],
             ['34-38', '45-50'],
             ['34-38', '45-50']],
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Hit in best element', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7])], casting={'ap': [3, 3], 'cooldown': [5, 5], 'crit': [15, 15]}, spell_id=18651),
        Spell('Picada', [95, 162], Effects(
            [['20-22', '25-28']],
            [['23-26', '30-33']],
            [AIR],
        ), is_linked=(2, 'Brincaderia'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=13405),
        Spell('Apostasy', [100, 167], Effects(
            [['22-24', '27-30']],
            [['26-29', '32-36']],
            [FIRE],
        ), is_linked=(2, 'Catalepsy'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=13421),
        Spell('Martelo', [105, 172], Effects(
            [['20-22', '22-25']],
            [['24-27', '26-30']],
            [EARTH],
        ), is_linked=(2, 'Parafuso'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13389),
        Spell('Decoy', [110, 177], Effects(
            [['20-23', '24-28']],
            [['24-28', '29-33']],
            [FIRE],
            steals=[True],
        ), is_linked=(2, 'Cavalcade'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=13408),
        Spell('Agular', [135], Effects(
            [['30-34']],
            [['36-41']],
            [AIR],
        ), is_linked=(2, 'Ponteira'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=13407),
        Spell('Hysterical Mask', [140], Effects(
            [['80']],
            None,
            ['buff_pshdam'],
        ), casting={'ap': [1], 'cooldown': [2]}, spell_id=13414),
        Spell('Bocciara', [145], Effects(
            [['19-22'], ['80']],
            [['23-26'], ['80']],
            [WATER, 'buff_pshdam'],
        ), is_linked=(2, 'Furia'), casting={'ap': [2], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=13419),
        Spell('Purgatorio', [155], Effects(
            [['32-36']],
            [['38-43']],
            [FIRE],
        ), is_linked=(2, 'Capering'), casting={'ap': [3], 'per_turn': [1], 'crit': [20]}, spell_id=14682),
        Spell('Distance', [165], Effects(
            [['28-30']],
            [['33-36']],
            [WATER],
        ), is_linked=(2, 'Inferno'), casting={'ap': [3], 'per_turn': [2], 'crit': [15]}, spell_id=13392),
        Spell('Retention', [175], Effects(
            [['27-31']],
            [['33-37']],
            [AIR],
            steals=[True],
        ), is_linked=(2, 'Apathy'), casting={'ap': [3], 'per_turn': [3], 'per_target': [2], 'crit': [15]}, spell_id=13390),
        Spell('Ronda', [180], Effects(
            [['38-42']],
            [['46-50']],
            [EARTH],
        ), is_linked=(2, 'Boliche'), casting={'ap': [4], 'per_turn': [1], 'crit': [15]}, spell_id=14681),
        Spell('Masquerade', [185], Effects(
            [],
            None,
            [],
        ), casting={'ap': [3], 'cooldown': [3]}, spell_id=13404),
        Spell('Neurosis', [190], Effects(
            [['250']],
            None,
            ['buff_pow'],
        ), casting={'ap': [2], 'cooldown': [3]}, spell_id=13426),
    ],
    'Osamodas': [
        Spell('Crobak Call', [1, 66, 132], Effects(
            [['8-10', '11-13', '13-16'], ['8-10', '11-13', '13-16']],
            [['11-13', '13-16', '18-21'], ['11-13', '13-16', '18-21']],
            [AIR, AIR],
            steals=[True, False],
            heals=[False, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Fangs of Boowolf'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=31110),
        Spell('Prespic Peaks', [1, 67, 133], Effects(
            [['8-10', '11-13', '14-17'], ['8-10', '11-13', '14-17'], ['5', '7', '10']],
            [['11-13', '14-17', '19-22'], ['11-13', '14-17', '19-22'], ['5', '7', '10']],
            [FIRE, FIRE, 'buff_ch'],
            steals=[True, False, False],
            heals=[False, True, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Plucking'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=31111),
        Spell('Piranya Teeth', [1, 68, 134], Effects(
            [['11-13', '15-17', '19-22'], ['11-13', '15-17', '19-22'], ['10', '15', '20']],
            [['11-13', '18-21', '24-28'], ['11-13', '18-21', '24-28'], ['10', '15', '20']],
            [WATER, WATER, 'buff_dam'],
            steals=[False, True, False],
            heals=[True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Wild Heart'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31135),
        Spell('Bear Cry', [1, 69, 136], Effects(
            [['14-16', '18-20', '23-26'], ['14-16', '18-20', '23-26'], ['30', '75', '150']],
            [['17-19', '21-24', '28-31'], ['17-19', '21-24', '28-31'], ['30', '75', '150']],
            [EARTH, EARTH, 'buff_pow'],
            steals=[False, True, False],
            heals=[True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Toad Slobber'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31132),
        Spell('Whip', [5, 72, 139], Effects(
            [['8-10', '11-13', '15-17'],
             ['8-10', '11-13', '15-17'],
             ['8-10', '11-13', '15-17'],
             ['8-10', '11-13', '15-17']],
            [['11-13', '14-16', '18-21'],
             ['11-13', '14-16', '18-21'],
             ['11-13', '14-16', '18-21'],
             ['11-13', '14-16', '18-21']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Crop'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [1, 1, 1], 'crit': [5, 5, 5]}, spell_id=31114),
        Spell('Leap-Froog', [40, 107, 174], Effects(
            [['16-18', '21-23', '26-30']],
            [['20-22', '25-28', '31-35']],
            [WATER],
        ), is_linked=(1, 'Feather Tornado'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31121),
        Spell('Draconic Breath', [45, 112, 179], Effects(
            [['14-16', '19-22', '23-26']],
            [['17-20', '23-26', '28-31']],
            [FIRE],
        ), is_linked=(1, 'Crackler Punch'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31122),
        Spell('Bestial Charge', [50, 117, 184], Effects(
            [['16-18', '22-25', '26-29']],
            [['20-22', '27-30', '31-35']],
            [EARTH],
        ), is_linked=(1, 'Song of the Phoenix'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31123),
        Spell('Air Ace', [55, 122, 189], Effects(
            [['16-18', '21-24', '24-27']],
            [['19-21', '25-28', '29-32']],
            [AIR],
        ), is_linked=(1, 'Whirlwind'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=31124),
        Spell('Discipline', [60, 127, 194], Effects(
            [['14-16', '17-20', '19-22'],
             ['14-16', '17-20', '19-22'],
             ['14-16', '17-20', '19-22'],
             ['14-16', '17-20', '19-22']],
            [['17-19', '21-24', '23-26'],
             ['17-19', '21-24', '23-26'],
             ['17-19', '21-24', '23-26'],
             ['17-19', '21-24', '23-26']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Swift Whip'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=31125),
        Spell('Fangs of Boowolf', [95, 162], Effects(
            [['36-38', '39-43']],
            [['39-41', '45-50']],
            [EARTH],
        ), is_linked=(2, 'Crobak Call'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=31113),
        Spell('Plucking', [100, 167], Effects(
            [['33-35', '37-40']],
            [['37-40', '41-45']],
            [AIR],
        ), is_linked=(2, 'Prespic Peaks'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=31137),
        Spell('Wild Heart', [105, 172], Effects(
            [['33-37', '39-43']],
            [['38-42', '45-50']],
            [FIRE],
        ), is_linked=(2, 'Piranya Teeth'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=31140),
        Spell('Toad Slobber', [110, 177], Effects(
            [['32-34', '37-40']],
            [['36-39', '42-46']],
            [WATER],
        ), is_linked=(2, 'Bear Cry'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=31139),
        Spell('Crop', [115, 182], Effects(
            [['9-11', '11-13'], ['9-11', '11-13'], ['9-11', '11-13'], ['9-11', '11-13']],
            [['12-14', '14-16'], ['12-14', '14-16'], ['12-14', '14-16'], ['12-14', '14-16']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Whip'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [5, 5]}, spell_id=31136),
        Spell('Chtiger Claws', [120, 187], Effects(
            [['21-23', '26-29']],
            [['25-28', '31-35']],
            [FIRE],
        ), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=31134),
        Spell('Vulture Talons', [125, 192], Effects(
            [['18-20', '22-25']],
            [['21-24', '26-30']],
            [AIR],
        ), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=31133),
        Spell('Golden Fleece', [130, 197], Effects(
            [['22-24', '24-27']],
            [['26-29', '29-32']],
            [EARTH],
        ), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=31138),
        Spell('Snake Bite', [135], Effects(
            [['19-21']],
            [['22-24']],
            [WATER],
        ), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=31112, delayed={0: 'turn_begin'}),
        Spell('Bestial Pact', [140], Effects(
            [['9'], ['9']],
            None,
            ['buff_final', 'buff_finalheals'],
        ), stacks=11, buff_scaling={'selection_count': 11,
 'stack_offset': 1,
 'stats': {'final': {'base': 9, 'max_effective': 10, 'per_stack': 3},
           'finalheals': {'base': 9, 'max_effective': 10, 'per_stack': 3}},
 'type': 'summon_final'}, casting={'ap': [2], 'cooldown': [2]}, spell_id=31141),
        Spell('Feather Tornado', [150], Effects(
            [['34-38']],
            [['41-46']],
            [AIR],
        ), is_linked=(2, 'Leap-Froog'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=31143),
        Spell('Crackler Punch', [155], Effects(
            [['31-35']],
            [['37-42']],
            [EARTH],
        ), is_linked=(2, 'Draconic Breath'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=31144),
        Spell('Song of the Phoenix', [160], Effects(
            [['30-34'], ['30-34']],
            [['36-41'], ['36-41']],
            [FIRE, FIRE],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(2, 'Bestial Charge'), casting={'ap': [4], 'per_turn': [1], 'crit': [20]}, spell_id=31145),
        Spell('Whirlwind', [165], Effects(
            [['31-35']],
            [['37-42']],
            [WATER],
        ), is_linked=(2, 'Air Ace'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=31146),
        Spell('Swift Whip', [170], Effects(
            [['21-24'], ['21-24'], ['21-24'], ['21-24']],
            [['25-29'], ['25-29'], ['25-29'], ['25-29']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Discipline'), casting={'ap': [3], 'cooldown': [2], 'crit': [15]}, spell_id=31147),
    ],
    'Ouginak': [
        Spell('Watchdog', [1, 66, 132], Effects(
            [['18-20', '24-27', '31-34']],
            [['22-24', '29-32', '37-41']],
            [EARTH],
        ), is_linked=(1, 'Jaw'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=13756),
        Spell('Marrow Bone', [1, 67, 133], Effects(
            [['12-14', '16-19', '21-24'],
             ['16-18', '21-24', '27-30'],
             ['20-22', '26-29', '33-36'],
             ['24-26', '31-34', '39-42'],
             ['28-30', '36-39', '45-48']],
            [['15-17', '20-22', '25-29'],
             ['19-21', '25-27', '31-35'],
             ['23-25', '30-32', '37-41'],
             ['27-29', '35-37', '43-47'],
             ['31-33', '40-42', '49-53']],
            [WATER, WATER, WATER, WATER, WATER],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Muzzle'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13762, stacks_on_recast=True, recast_needs_prey=True),
        Spell('Carrion', [1, 68, 134], Effects(
            [['18-20', '25-27', '29-32']],
            [['22-24', '30-33', '35-38']],
            [AIR],
        ), stacks=2, is_linked=(1, 'Radius'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=13766),
        Spell('Tracking', [1, 69, 136], Effects(
            [['19-21', '25-28', '31-35']],
            [['22-25', '30-34', '37-42']],
            [FIRE],
        ), is_linked=(1, 'Carving Up'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13755),
        Spell('Amarok', [20, 87, 154], Effects(
            [['18-20', '23-25', '28-31']],
            [['21-23', '27-30', '34-37']],
            [EARTH],
        ), is_linked=(1, 'Cerberus'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13802),
        Spell('Ulna', [25, 92, 159], Effects(
            [['10-12', '14-16', '16-18']],
            [['13-15', '17-19', '19-22']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Calcaneus'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13760),
        Spell('R-Canine', [30, 97, 164], Effects(
            [['50', '70', '100']],
            None,
            ['buff_pow'],
        ), stacks=2, casting={'ap': [1, 1, 1], 'per_turn': [1, 1, 1]}, spell_id=13771),
        Spell('Tally Ho', [35, 102, 169], Effects(
            [['18-20', '23-25', '29-31']],
            [['22-24', '28-30', '35-37']],
            [FIRE],
            steals=[True],
        ), stacks=2, is_linked=(1, 'Woof'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13754),
        Spell('Carcass', [40, 107, 174], Effects(
            [['5-7', '7-9', '9-11'],
             ['9-11', '12-14', '15-17'],
             ['13-15', '17-19', '21-23'],
             ['17-19', '22-24', '27-29'],
             ['21-23', '27-29', '33-35']],
            [['8-10', '10-12', '12-14'],
             ['12-14', '15-17', '18-20'],
             ['16-18', '20-22', '24-26'],
             ['20-22', '25-27', '30-32'],
             ['24-26', '30-32', '36-38']],
            [AIR, AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=4, is_linked=(1, 'Beaten'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13768, stacks_on_recast=True, recast_needs_prey=True),
        Spell('Hunt', [50, 117, 184], Effects(
            [['25-28', '33-37', '39-44']],
            [['30-33', '40-45', '47-53']],
            [FIRE],
        ), is_linked=(1, 'Vertebra'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13795),
        Spell('Tibia', [55, 122, 189], Effects(
            [['25-28', '32-36', '40-45']],
            [['30-34', '39-43', '48-54']],
            [WATER],
        ), is_linked=(1, 'Humerus'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=13763),
        Spell('Mastiff', [65, 131, 198], Effects(
            [['10-12', '13-15', '17-19']],
            [['13-15', '16-18', '20-23']],
            [EARTH],
            steals=[True],
        ), stacks=2, is_linked=(1, 'Stripping'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13757),
        Spell('Bloodhound', [80, 147], Effects(
            [['23-25', '28-31']],
            [['27-30', '34-37']],
            [AIR],
        ), is_linked=(1, 'Tetanisation'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [10, 10]}, spell_id=13765),
        Spell('Jaw', [95, 162], Effects(
            [['23-25', '28-31']],
            [['27-30', '34-37']],
            [FIRE],
        ), is_linked=(2, 'Watchdog'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [20, 20]}, spell_id=13787),
        Spell('Muzzle', [100, 167], Effects(
            [['30-33', '37-41'],
             ['48-51', '59-63'],
             ['66-69', '81-85'],
             ['84-87', '103-107'],
             ['102-105', '125-129']],
            [['36-39', '44-49'],
             ['54-57', '66-71'],
             ['72-75', '88-93'],
             ['90-93', '110-115'],
             ['108-111', '132-137']],
            [EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], is_linked=(2, 'Marrow Bone'), casting={'ap': [5, 5], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=13793),
        Spell('Radius', [105, 172], Effects(
            [['26-29', '32-36']],
            [['31-35', '38-43']],
            [WATER],
        ), is_linked=(2, 'Carrion'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [20, 20]}, spell_id=13799),
        Spell('Carving Up', [110, 177], Effects(
            [['34-38', '40-45']],
            [['41-46', '48-54']],
            [AIR],
        ), is_linked=(2, 'Tracking'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [25, 25]}, spell_id=13804),
        Spell('Cerberus', [130, 197], Effects(
            [['13-16', '15-18'],
             ['19-22', '21-25'],
             ['13-16', '15-18'],
             ['13-16', '15-18'],
             ['11-12', '13-14'],
             ['11-12', '13-14'],
             ['11-12', '13-14']],
            [['17-20', '19-23'],
             ['23-27', '26-30'],
             ['17-20', '19-22'],
             ['17-20', '19-22'],
             ['13-14', '15-16'],
             ['13-14', '15-16'],
             ['13-14', '15-16']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('State !513,!514,!517', [0]),
 ('State 513', [1]),
 ('State 514', [2, 3]),
 ('State 517', [4, 5, 6])], is_linked=(2, 'Amarok'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [5, 5]}, spell_id=13758),
        Spell('Calcaneus', [135], Effects(
            [['19-21']],
            [['23-25']],
            [WATER],
            steals=[True],
        ), is_linked=(2, 'Ulna'), casting={'ap': [2], 'per_turn': [4], 'per_target': [2], 'crit': [5]}, spell_id=13788),
        Spell('Woof', [145], Effects(
            [['20-22']],
            [['24-26']],
            [FIRE],
            steals=[True],
        ), stacks=2, is_linked=(2, 'Tally Ho'), casting={'ap': [2], 'per_turn': [4], 'per_target': [2], 'crit': [5]}, spell_id=13790),
        Spell('Beaten', [150], Effects(
            [['27-30'], ['150']],
            [['32-36'], ['150']],
            [AIR, 'buff_pow'],
        ), is_linked=(2, 'Carcass'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=13796),
        Spell('Vertebra', [160], Effects(
            [['32-36'], ['32-36']],
            [['38-43'], ['38-43']],
            [WATER, WATER],
        ), aggregates=[('', [0])], stacks=2, is_linked=(2, 'Hunt'), casting={'ap': [4], 'per_turn': [2], 'per_target': [1], 'crit': [15]}, spell_id=13800, delayed={0: 'turn_begin', 1: 'turn_begin'}),
        Spell('Humerus', [165], Effects(
            [['41-46']],
            [['49-55']],
            [EARTH],
        ), is_linked=(2, 'Tibia'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=13794),
        Spell('Stripping', [175], Effects(
            [['35-39'], ['55-59'], ['75-79'], ['95-99'], ['115-119']],
            [['42-47'], ['62-67'], ['82-87'], ['102-107'], ['122-127']],
            [AIR, AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], is_linked=(2, 'Mastiff'), casting={'ap': [5], 'per_turn': [1], 'crit': [25]}, spell_id=13789),
        Spell('Gnaw', [185], Effects(
            [['30'], ['20']],
            None,
            ['buff_pow', 'buff_pshdam'],
        ), casting={'ap': [2], 'cooldown': [3]}, spell_id=13803),
        Spell('Tetanisation', [190], Effects(
            [['41-46']],
            [['49-55']],
            [FIRE],
        ), is_linked=(2, 'Bloodhound'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=13753),
    ],
    'Pandawa': [
        Spell('Hangover', [1, 66, 132], Effects(
            [['14-16', '19-22', '24-27'],
             ['18-20', '25-28', '34-37'],
             ['18-20', '25-28', '34-37']],
            [['17-19', '22-25', '29-32'],
             ['21-23', '28-31', '39-42'],
             ['21-23', '28-31', '39-42']],
            [EARTH, EARTH, EARTH],
        ), aggregates=[('State !3577,!498', [0]), ('State 3577,!498', [1]), ('State 498', [2])], is_linked=(1, 'Fiery Breath'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12803),
        Spell('Explosive Palm', [1, 67, 133], Effects(
            [['12-14', '15-17', '20-22'],
             ['12-14', '15-17', '20-22'],
             ['18-20', '23-25', '32-34'],
             ['18-20', '23-25', '32-34']],
            [['15-17', '19-21', '24-26'],
             ['15-17', '19-21', '24-26'],
             ['21-23', '27-29', '36-38'],
             ['21-23', '27-29', '36-38']],
            [FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]), ('', [1]), ('Stack 1', [2]), ('', [3])], is_linked=(1, 'Distillation'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'crit': [10, 10, 10], 'ap_growth': [1, 1, 1], 'ap_growth_cap': [1, 1, 1]}, spell_id=12781),
        Spell('Schnaps', [1, 68, 134], Effects(
            [['12-14', '17-19', '21-24'], ['12-14', '17-19', '21-24']],
            [['15-17', '20-23', '25-29'], ['15-17', '20-23', '25-29']],
            [AIR, AIR],
        ), aggregates=[('', [0])], stacks=2, is_linked=(1, 'Debauchery'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12782),
        Spell('Tipple', [1, 69, 136], Effects(
            [['15-17', '20-23', '25-28'], ['15-17', '20-23', '25-28']],
            [['18-20', '24-27', '30-34'], ['18-20', '24-27', '30-34']],
            [WATER, WATER],
        ), aggregates=[('', [0])], is_linked=(1, 'Numbness'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=12791),
        Spell('Stretcher', [20, 87, 154], Effects(
            [['18-20', '23-26', '28-32'],
             ['18-20', '23-26', '28-32'],
             ['18-20', '23-26', '28-32'],
             ['18-20', '23-26', '28-32']],
            [['21-24', '27-31', '34-38'],
             ['21-24', '27-31', '34-38'],
             ['21-24', '27-31', '34-38'],
             ['21-24', '27-31', '34-38']],
            [EARTH, EARTH, EARTH, EARTH],
            heals=[True, True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Alcoshu'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=12811),
        Spell('Pandilongation', [25, 92, 159], Effects(
            [['18-20', '23-25', '28-31'],
             ['18-20', '23-25', '28-31'],
             ['18-20', '23-25', '28-31'],
             ['18-20', '23-25', '28-31']],
            [['21-23', '27-30', '34-37'],
             ['21-23', '27-30', '34-37'],
             ['21-23', '27-30', '34-37'],
             ['21-23', '27-30', '34-37']],
            [FIRE, FIRE, FIRE, FIRE],
            heals=[True, True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Liqueur'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=12793),
        Spell('Inebriation', [30, 97, 164], Effects(
            [['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10'],
             ['4-6', '6-8', '8-10'],
             ['50', '50', '50']],
            None,
            [EARTH, FIRE, WATER, AIR, 'buff_pow'],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3]), ('', [4])], casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1]}, spell_id=12826),
        Spell('Propulsion', [40, 107, 174], Effects(
            [['21-23', '27-30', '33-37'],
             ['21-23', '27-30', '33-37'],
             ['21-23', '27-30', '33-37'],
             ['21-23', '27-30', '33-37']],
            [['25-28', '32-36', '40-44'],
             ['25-28', '32-36', '40-44'],
             ['25-28', '32-36', '40-44'],
             ['25-28', '32-36', '40-44']],
            [AIR, AIR, AIR, AIR],
            heals=[True, True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Absinthe'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=12788),
        Spell('Brandy', [45, 112, 179], Effects(
            [['16-18', '22-24', '26-29'],
             ['16-18', '22-24', '26-29'],
             ['16-18', '22-24', '26-29'],
             ['16-18', '22-24', '26-29']],
            [['20-22', '26-28', '31-35'],
             ['20-22', '26-28', '31-35'],
             ['20-22', '26-28', '31-35'],
             ['20-22', '26-28', '31-35']],
            [WATER, WATER, WATER, WATER],
            heals=[True, True, False, False],
        ), aggregates=[('', [0]), ('', [2])], is_linked=(1, 'Filthipint'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=12808),
        Spell('Eviction', [60, 127, 194], Effects(
            [['11-13', '13-15', '15-17'], ['11-13', '13-15', '15-17']],
            [['14-16', '16-18', '19-21'], ['14-16', '16-18', '19-21']],
            [EARTH, EARTH],
        ), aggregates=[('', [0])], is_linked=(1, 'Alcoholic Breath'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12790),
        Spell('Explosive Flask', [65, 131, 198], Effects(
            [['13-15', '16-18', '18-20'], ['16-19', '20-22', '22-25']],
            [['16-18', '19-21', '22-24'], ['20-22', '24-27', '26-30']],
            [FIRE, FIRE],
        ), aggregates=[('State 3531', [0]), ('State 498', [1])], is_linked=(1, 'Pandatak'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1], 'crit': [10, 10, 10]}, spell_id=12796),
        Spell('Nausea', [75, 142], Effects(
            [['12-14', '15-17'], ['12-14', '15-17']],
            [['15-17', '18-20'], ['15-17', '18-20']],
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(1, 'Waterfall'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [5, 5]}, spell_id=12814),
        Spell('Melancholy', [80, 147], Effects(
            [['29-32', '36-40'], ['35-38', '44-48']],
            [['35-39', '43-48'], ['41-45', '51-56']],
            [WATER, WATER],
        ), aggregates=[('State 3531', [0]), ('State 498', [1])], is_linked=(1, 'Pandjiu'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12794),
        Spell('Fiery Breath', [95, 162], Effects(
            [['31-34', '38-42']],
            [['37-40', '46-50']],
            [FIRE],
        ), is_linked=(2, 'Hangover'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12805),
        Spell('Distillation', [100, 167], Effects(
            [['10-13', '13-16'],
             ['10-13', '13-16'],
             ['13-16', '17-20'],
             ['13-16', '17-20'],
             ['16-19', '21-24'],
             ['16-19', '21-24'],
             ['19-22', '25-28'],
             ['19-22', '25-28'],
             ['22-25', '29-32'],
             ['22-25', '29-32']],
            [['14-17', '17-20'],
             ['14-17', '17-20'],
             ['17-20', '21-24'],
             ['17-20', '21-24'],
             ['20-23', '25-28'],
             ['20-23', '25-28'],
             ['23-26', '29-32'],
             ['23-26', '29-32'],
             ['26-29', '33-36'],
             ['26-29', '33-36']],
            [WATER, WATER, WATER, WATER, WATER, WATER, WATER, WATER, WATER, WATER],
        ), aggregates=[('Stack 0', [0]),
 ('', [1]),
 ('Stack 1', [2]),
 ('', [3]),
 ('Stack 2', [4]),
 ('', [5]),
 ('Stack 3', [6]),
 ('', [7]),
 ('Stack 4', [8]),
 ('', [9])], stacks=4, is_linked=(2, 'Explosive Palm'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12815, delayed={1: 'turn_begin', 3: 'turn_begin', 5: 'turn_begin', 7: 'turn_begin', 9: 'turn_begin'}),
        Spell('Debauchery', [105, 172], Effects(
            [['17-19', '20-22'], ['17-19', '20-22']],
            [['20-22', '24-26'], ['20-22', '24-26']],
            [EARTH, EARTH],
        ), aggregates=[('', [0])], is_linked=(2, 'Schnaps'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [10, 10]}, spell_id=12786),
        Spell('Numbness', [110, 177], Effects(
            [['31-34', '36-40'], ['31-34', '36-40']],
            [['37-41', '43-48'], ['37-41', '43-48']],
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(2, 'Tipple'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12807),
        Spell('Alcoshu', [130, 197], Effects(
            [['13-15', '15-17']],
            [['16-18', '18-20']],
            [WATER],
            steals=[True],
        ), is_linked=(2, 'Stretcher'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=14307),
        Spell('Liqueur', [135], Effects(
            [['22-25']],
            [['26-30']],
            [AIR],
            steals=[True],
        ), is_linked=(2, 'Pandilongation'), casting={'ap': [3], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=12809),
        Spell('Absinthe', [150], Effects(
            [['17-19']],
            [['20-23']],
            [FIRE],
            steals=[True],
        ), is_linked=(2, 'Propulsion'), casting={'ap': [2], 'per_turn': [2], 'crit': [5]}, spell_id=12820),
        Spell('Filthipint', [155], Effects(
            [['34-38']],
            [['41-46']],
            [EARTH],
            steals=[True],
        ), is_linked=(2, 'Brandy'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=12821),
        Spell('Alcoholic Breath', [170], Effects(
            [['28-32'], ['34-38']],
            [['34-38'], ['40-44']],
            [AIR, AIR],
        ), aggregates=[('State 3531', [0]), ('State 498', [1])], is_linked=(2, 'Eviction'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=12784),
        Spell('Pandatak', [175], Effects(
            [['38-42'], ['46-50']],
            [['46-50'], ['54-58']],
            [EARTH, EARTH],
        ), aggregates=[('State 3531', [0]), ('State 498', [1])], is_linked=(2, 'Explosive Flask'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=12797),
        Spell('Waterfall', [185], Effects(
            [['24-28'], ['24-28'], ['24-28'], ['24-28'], ['24-28'], ['24-28']],
            [['29-34'], ['29-34'], ['29-34'], ['29-34'], ['29-34'], ['29-34']],
            [WATER, WATER, WATER, WATER, WATER, WATER],
            heals=[True, False, True, False, True, False],
        ), aggregates=[('', [0]), ('', [1])], is_linked=(2, 'Nausea'), casting={'ap': [2], 'per_turn': [1], 'crit': [15]}, spell_id=12823),
        Spell('Pandjiu', [190], Effects(
            [['28-32']],
            [['34-38']],
            [FIRE],
        ), is_linked=(2, 'Melancholy'), casting={'ap': [3], 'per_turn': [2], 'crit': [10]}, spell_id=14309),
        Spell("Pandawa's Hand", [200], Effects(
            [['70'], ['70'], ['70'], ['70'], ['7'], ['7'], ['7'], ['7'], ['7']],
            [['100'], ['100'], ['100'], ['100'], ['10'], ['10'], ['10'], ['10'], ['10']],
            [EARTH, FIRE, WATER, AIR, NEUTRAL, EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('', [4]),
 ('', [5]),
 ('', [6]),
 ('', [7]),
 ('', [8])], casting={'ap': [5], 'cooldown': [5], 'crit': [5]}, spell_id=24039),
    ],
    'Rogue': [
        Spell('Explobomb', [1, 66, 132], Effects(
            [['9-10', '13-14', '17-19'], ['9-10', '13-14', '17-19']],
            None,
            [FIRE, FIRE],
        ), aggregates=[('Bomb damage', [0])], is_linked=(1, 'Resilient Explobomb'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1]}, spell_id=13444, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Grenado', [1, 67, 133], Effects(
            [['9-10', '13-14', '17-19'], ['9-10', '13-14', '17-19']],
            None,
            [AIR, AIR],
        ), aggregates=[('Bomb damage', [0])], is_linked=(1, 'Resilient Grenado'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1]}, spell_id=13435, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Water Bomb', [1, 68, 134], Effects(
            [['9-10', '13-14', '17-19'], ['9-10', '13-14', '17-19']],
            None,
            [WATER, WATER],
        ), aggregates=[('Bomb damage', [0])], is_linked=(1, 'Resilient Water Bomb'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1]}, spell_id=13436, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Seismobomb', [1, 69, 136], Effects(
            [['12-13', '16-17', '20-22'], ['12-13', '16-17', '20-22']],
            None,
            [EARTH, EARTH],
        ), aggregates=[('Bomb damage', [0])], is_linked=(1, 'Resilient Seismobomb'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1]}, spell_id=13491, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Pulsar', [10, 77, 144], Effects(
            [['17-19', '22-24', '27-29']],
            [['20-22', '26-28', '32-35']],
            [FIRE],
        ), is_linked=(1, 'Shrapnel'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13442),
        Spell('Carbine', [15, 82, 149], Effects(
            [['15-17', '20-22', '25-27']],
            [['19-21', '24-26', '30-32']],
            [AIR],
        ), is_linked=(1, 'Obliteration'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13440),
        Spell('Stolen Goods', [25, 92, 159], Effects(
            [['17-19', '23-25', '28-30']],
            [['21-23', '28-30', '34-36']],
            [WATER],
        ), is_linked=(1, 'Weigh Down'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13477),
        Spell('Bombard', [30, 97, 164], Effects(
            [['16-18', '21-23', '26-28']],
            [['19-21', '25-27', '31-34']],
            [EARTH],
        ), is_linked=(1, 'Machine Gun'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=14415),
        Spell('Boomerang Daggers', [50, 117, 184], Effects(
            [['12-14', '14-16', '16-18'], ['12-14', '14-16', '16-18']],
            [['15-17', '17-19', '19-21'], ['15-17', '17-19', '19-21']],
            [AIR, AIR],
        ), stacks=2, is_linked=(1, 'Blunderbuss'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13438),
        Spell('Extraction', [60, 127, 194], Effects(
            [['16-18', '22-24', '28-30'], ['8-9', '11-12', '14-15']],
            [['20-22', '26-28', '32-36'], ['10-11', '13-14', '16-18']],
            [FIRE, FIRE],
            steals=[True, True],
        ), is_linked=(1, 'Cadence'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=13433, conditional={1: 'on_ally'}),
        Spell('Musket', [70, 137], Effects(
            [['15-17', '19-21']],
            [['18-20', '23-25']],
            [EARTH],
        ), is_linked=(1, 'Shot Pellets'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=13473),
        Spell('Deception', [80, 147], Effects(
            [['27-30', '33-37'], ['27-30', '33-37'], ['27-30', '33-37']],
            [['32-36', '40-44'], ['32-36', '40-44'], ['32-36', '40-44']],
            [WATER, WATER, WATER],
        ), aggregates=[('', [0])], is_linked=(1, 'Arquebus'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13443),
        Spell('Resilient Explobomb', [95, 162], Effects(
            [['13-14', '17-19'], ['13-14', '17-19']],
            None,
            [FIRE, FIRE],
        ), aggregates=[('Bomb damage', [0])], is_linked=(2, 'Explobomb'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13471, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Resilient Grenado', [100, 167], Effects(
            [['13-14', '17-19'], ['13-14', '17-19']],
            None,
            [AIR, AIR],
        ), aggregates=[('Bomb damage', [0])], is_linked=(2, 'Grenado'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13474, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Resilient Water Bomb', [105, 172], Effects(
            [['13-14', '17-19'], ['13-14', '17-19']],
            None,
            [WATER, WATER],
        ), aggregates=[('Bomb damage', [0])], is_linked=(2, 'Water Bomb'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13478, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Resilient Seismobomb', [110, 177], Effects(
            [['16-17', '20-22'], ['16-17', '20-22']],
            None,
            [EARTH, EARTH],
        ), aggregates=[('Bomb damage', [0])], is_linked=(2, 'Seismobomb'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13486, conditional={0: 'bomb', 1: 'bomb'}),
        Spell('Shrapnel', [120, 187], Effects(
            [['14-16', '17-19']],
            [['17-19', '20-23']],
            [WATER],
        ), stacks=2, is_linked=(2, 'Pulsar'), casting={'ap': [2, 2], 'per_turn': [2, 2], 'crit': [10, 10]}, spell_id=14414),
        Spell('Obliteration', [125, 192], Effects(
            [['29-32', '33-37'],
             ['29-32', '33-37'],
             ['29-32', '33-37'],
             ['36-39', '43-47'],
             ['36-39', '43-47'],
             ['36-39', '43-47'],
             ['43-46', '53-57'],
             ['43-46', '53-57'],
             ['43-46', '53-57'],
             ['50-53', '63-67'],
             ['50-53', '63-67'],
             ['50-53', '63-67'],
             ['57-60', '73-77'],
             ['57-60', '73-77'],
             ['57-60', '73-77'],
             ['64-67', '83-87'],
             ['64-67', '83-87'],
             ['64-67', '83-87']],
            [['35-39', '40-44'],
             ['35-39', '40-44'],
             ['35-39', '40-44'],
             ['42-46', '50-54'],
             ['42-46', '50-54'],
             ['42-46', '50-54'],
             ['49-53', '60-64'],
             ['49-53', '60-64'],
             ['49-53', '60-64'],
             ['56-60', '70-74'],
             ['56-60', '70-74'],
             ['56-60', '70-74'],
             ['63-67', '80-84'],
             ['63-67', '80-84'],
             ['63-67', '80-84'],
             ['70-74', '90-94'],
             ['70-74', '90-94'],
             ['70-74', '90-94']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]),
 ('', [1]),
 ('', [2]),
 ('Stack 1', [3]),
 ('', [4]),
 ('', [5]),
 ('Stack 2', [6]),
 ('', [7]),
 ('', [8]),
 ('Stack 3', [9]),
 ('', [10]),
 ('', [11]),
 ('Stack 4', [12]),
 ('', [13]),
 ('', [14]),
 ('Stack 5', [15]),
 ('', [16]),
 ('', [17])], stacks=5, is_linked=(2, 'Carbine'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [25, 25]}, spell_id=13469),
        Spell('Weigh Down', [135], Effects(
            [['30-34']],
            [['37-42']],
            [FIRE],
        ), is_linked=(2, 'Stolen Goods'), casting={'ap': [3], 'per_turn': [2], 'crit': [15]}, spell_id=13488),
        Spell('Machine Gun', [140], Effects(
            [['34-38']],
            [['41-46']],
            [AIR],
        ), is_linked=(2, 'Bombard'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [25]}, spell_id=13483),
        Spell('Blunderbuss', [160], Effects(
            [['35-39']],
            [['42-47']],
            [WATER],
        ), stacks=2, is_linked=(2, 'Boomerang Daggers'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=13449),
        Spell('Cadence', [170], Effects(
            [['26-28']],
            [['31-34']],
            [AIR],
        ), stacks=2, is_linked=(2, 'Extraction'), casting={'ap': [3], 'per_turn': [2], 'crit': [15]}, spell_id=13475),
        Spell('Shot Pellets', [180], Effects(
            [['30-34'], ['15-17']],
            [['36-40'], ['18-20']],
            [FIRE, FIRE],
            steals=[True, True],
        ), is_linked=(2, 'Musket'), casting={'ap': [4], 'per_turn': [2], 'crit': [15]}, spell_id=14411, conditional={1: 'on_ally'}),
        Spell('Sticky Bomb', [185], Effects(
            [['17-19'], ['17-19'], ['17-19'], ['17-19']],
            None,
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [3], 'per_turn': [1]}, spell_id=13479),
        Spell('Arquebus', [190], Effects(
            [['35-39']],
            [['42-47']],
            [EARTH],
        ), is_linked=(2, 'Deception'), casting={'ap': [4], 'per_turn': [2], 'per_target': [1], 'crit': [15]}, spell_id=13482),
    ],
    'Sacrier': [
        Spell('Absorption', [1, 66, 132], Effects(
            [['12-14', '16-19', '20-24']],
            [['15-17', '20-23', '25-29']],
            [FIRE],
            steals=[True],
        ), is_linked=(1, 'Fury'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12734),
        Spell('Hemorrhage', [1, 67, 133], Effects(
            [['13-16', '17-20', '22-26']],
            [['17-20', '21-24', '27-31']],
            [AIR],
            steals=[True],
        ), is_linked=(1, 'Decimation'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12748),
        Spell('Torture', [1, 68, 134], Effects(
            [['13-16', '17-20', '22-26']],
            [['17-20', '21-24', '27-31']],
            [EARTH],
            steals=[True],
        ), is_linked=(1, 'Nervousness'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12725),
        Spell('Stase', [1, 69, 136], Effects(
            [['12-14', '16-19', '20-24']],
            [['15-17', '20-23', '25-29']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Excruciating Pain'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12728),
        Spell('Mutilation', [10, 77, 144], Effects(
            [['50', '100', '150']],
            None,
            ['buff_pow'],
        ), is_linked=(1, 'Blood Pact'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1]}, spell_id=12737),
        Spell('Ravages', [20, 87, 154], Effects(
            [['17-20', '22-26', '28-32']],
            [['21-24', '27-31', '34-38']],
            [EARTH],
        ), is_linked=(1, 'Light Speed'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12746),
        Spell('Assault', [25, 92, 159], Effects(
            [['9-11', '11-13', '14-17']],
            [['12-14', '14-17', '18-21']],
            [AIR],
        ), is_linked=(1, 'Aversion'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12733),
        Spell('Condensation', [35, 102, 169], Effects(
            [['13-16', '17-20', '21-25']],
            [['17-20', '21-25', '26-31']],
            [WATER],
        ), is_linked=(1, 'Influx'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12745),
        Spell('Hostility', [40, 107, 174], Effects(
            [['9-11', '12-14', '15-18']],
            [['12-14', '15-18', '19-23']],
            [FIRE],
        ), is_linked=(1, 'Projection'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=12756),
        Spell('Transfusion', [50, 117, 184], Effects(
            [],
            None,
            [],
        ), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1]}, spell_id=12738),
        Spell('Dissolution', [55, 122, 189], Effects(
            [['16-19', '21-25', '25-29']],
            [['20-23', '26-30', '30-35']],
            [WATER],
            steals=[True],
        ), is_linked=(1, 'Carnage'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=12757),
        Spell('Desolation', [60, 127, 194], Effects(
            [['19-22', '23-27', '26-30']],
            [['23-26', '28-32', '31-36']],
            [AIR],
            steals=[True],
        ), is_linked=(1, 'Clobbering'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [25, 25, 25]}, spell_id=12753),
        Spell('Blood Bath', [70, 137], Effects(
            [['21-24', '27-31']],
            [['25-29', '32-37']],
            [EARTH],
            steals=[True],
        ), stacks=4, is_linked=(1, 'Immolation'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [25, 25]}, spell_id=12732),
        Spell('Slaughter', [75, 142], Effects(
            [['21-24', '26-30']],
            [['25-29', '31-36']],
            [FIRE],
            steals=[True],
        ), is_linked=(1, 'Gash'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [25, 25]}, spell_id=12750),
        Spell('Retribution', [90, 157], Effects(
            [['25-28', '31-35'], ['25-28', '31-35'], ['25-28', '31-35'], ['25-28', '31-35']],
            [['30-34', '37-42'], ['30-34', '37-42'], ['30-34', '37-42'], ['30-34', '37-42']],
            [EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Bloodthirsty Madness'), casting={'ap': [4, 4], 'cooldown': [4, 3], 'crit': [25, 25]}, spell_id=12741),
        Spell('Fury', [95, 162], Effects(
            [['25-27', '31-34'], ['2', '3']],
            [['30-33', '37-41'], ['2', '3']],
            [AIR, 'buff_final'],
        ), stacks=2, is_linked=(2, 'Absorption'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12723),
        Spell('Decimation', [100, 167], Effects(
            [['23-26', '29-32']],
            [['28-31', '35-38']],
            [EARTH],
        ), stacks=2, is_linked=(2, 'Hemorrhage'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12731),
        Spell('Nervousness', [105, 172], Effects(
            [['24-26', '28-31'], ['5', '7']],
            [['29-32', '34-37'], ['5', '7']],
            [WATER, 'buff_ch'],
        ), stacks=2, is_linked=(2, 'Torture'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12727),
        Spell('Excruciating Pain', [110, 177], Effects(
            [['21-24', '27-30'], ['45', '60']],
            [['25-29', '32-36'], ['45', '60']],
            [FIRE, 'buff_pow'],
        ), stacks=2, is_linked=(2, 'Stase'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=12730),
        Spell('Blood Pact', [120, 187], Effects(
            [['75', '100']],
            None,
            ['buff_pow'],
        ), is_linked=(2, 'Mutilation'), casting={'ap': [2, 2], 'cooldown': [2, 2]}, spell_id=12762),
        Spell('Light Speed', [130, 197], Effects(
            [['20-23', '22-26']],
            [['24-28', '27-32']],
            [AIR],
        ), is_linked=(2, 'Ravages'), casting={'ap': [3, 3], 'per_turn': [1, 1], 'crit': [15, 15]}, spell_id=12724),
        Spell('Aversion', [135], Effects(
            [['12-15']],
            [['16-19']],
            [FIRE],
        ), is_linked=(2, 'Assault'), casting={'ap': [2], 'per_turn': [2], 'crit': [5]}, spell_id=12749),
        Spell('Influx', [145], Effects(
            [['12-15']],
            [['16-19']],
            [EARTH],
        ), is_linked=(2, 'Condensation'), casting={'ap': [2], 'per_turn': [2], 'crit': [5]}, spell_id=12729),
        Spell('Projection', [150], Effects(
            [['14-17']],
            [['18-21']],
            [WATER],
        ), is_linked=(2, 'Hostility'), casting={'ap': [2], 'per_turn': [2], 'per_target': [1], 'crit': [5]}, spell_id=12726),
        Spell('Carnage', [165], Effects(
            [['44-48']],
            [['53-58']],
            [AIR],
        ), is_linked=(2, 'Dissolution'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=12752),
        Spell('Clobbering', [170], Effects(
            [['39-43']],
            [['47-52']],
            [WATER],
        ), is_linked=(2, 'Desolation'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=12755),
        Spell('Immolation', [180], Effects(
            [['40-44']],
            [['48-53']],
            [FIRE],
        ), is_linked=(2, 'Blood Bath'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=12747),
        Spell('Gash', [185], Effects(
            [['47-51']],
            [['56-61']],
            [EARTH],
        ), is_linked=(2, 'Slaughter'), casting={'ap': [4], 'per_turn': [2], 'crit': [25]}, spell_id=12751),
        Spell('Punishment', [190], Effects(
            [],
            None,
            [],
        ), casting={'ap': [3], 'cooldown': [3]}, spell_id=12760),
        Spell('Bloodthirsty Madness', [200], Effects(
            [['24-28'], ['24-28'], ['24-28'], ['24-28']],
            [['29-34'], ['29-34'], ['29-34'], ['29-34']],
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Retribution'), casting={'ap': [3], 'cooldown': [3], 'crit': [15]}, spell_id=12740),
    ],
    'Sadida': [
        Spell('Bramble', [1, 66, 132], Effects(
            [['14-16', '19-21', '24-27'], ['14-16', '19-21', '24-27']],
            [['17-19', '22-25', '29-32'], ['17-19', '22-25', '29-32']],
            [EARTH, EARTH],
        ), aggregates=[('', [0])], is_linked=(1, 'Insolent Bramble'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13516),
        Spell("Sadida's Tear", [1, 67, 133], Effects(
            [['15-17', '20-22', '25-28'], ['15-17', '20-22', '25-28']],
            [['18-20', '23-26', '30-34'], ['18-20', '23-26', '30-34']],
            [WATER, WATER],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(1, 'Rise of Sap'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13528),
        Spell('Burning Bush', [1, 68, 134], Effects(
            [['15-17', '20-22', '25-28'], ['15-17', '20-22', '25-28']],
            [['18-20', '23-26', '30-34'], ['18-20', '23-26', '30-34']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(1, 'Bush Fire'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13574),
        Spell('Hemlock', [1, 69, 136], Effects(
            [['15-17', '21-23', '26-29'], ['15-17', '21-23', '26-29']],
            [['19-21', '25-28', '31-35'], ['19-21', '25-28', '31-35']],
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(1, 'Poisoned Wind'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13577),
        Spell('Paralysing Sap', [15, 82, 149], Effects(
            [['9-11', '12-14', '15-18']],
            None,
            [FIRE],
        ), is_linked=(1, 'Miasmas'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1]}, spell_id=13533, delayed={0: 'turn_end'}),
        Spell('Contagion', [20, 87, 154], Effects(
            [['22-25', '28-31', '35-39']],
            [['27-30', '34-38', '42-47']],
            [AIR],
        ), is_linked=(1, 'Mangrove'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [25, 25, 25]}, spell_id=13575),
        Spell('Soothing Bramble', [25, 92, 159], Effects(
            [['29-34', '37-43', '46-54'],
             ['29-34', '37-43', '46-54'],
             ['29-34', '37-43', '46-54'],
             ['29-34', '37-43', '46-54']],
            None,
            [EARTH, FIRE, WATER, AIR],
            heals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [2, 2, 2], 'cooldown': [4, 4, 4]}, spell_id=13525),
        Spell('Aggressive Bramble', [35, 102, 169], Effects(
            [['24-27', '31-34', '38-42']],
            [['29-32', '37-40', '46-50']],
            [EARTH],
        ), stacks=3, is_linked=(1, 'Charred Charms'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'per_target': [1, 1, 1], 'crit': [25, 25, 25]}, spell_id=13527),
        Spell('Bane', [40, 107, 174], Effects(
            [['16-18', '21-23', '26-29'], ['16-18', '21-23', '26-29']],
            [['20-22', '25-28', '31-35'], ['20-22', '25-28', '31-35']],
            [WATER, WATER],
            steals=[True, True],
        ), aggregates=[('', [0])], is_linked=(1, 'Haunted Forest'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13571),
        Spell('Wild Grass', [55, 122, 189], Effects(
            [['20-23', '27-31', '31-35']],
            [['24-27', '32-37', '37-42']],
            [FIRE],
        ), is_linked=(1, 'Voodoo Curse'), casting={'ap': [3, 3, 3], 'per_turn': [1, 1, 1], 'crit': [25, 25, 25]}, spell_id=13518),
        Spell('Voodoo Sacrifice', [60, 127, 194], Effects(
            [['22-25', '27-30', '30-34'],
             ['26-30', '32-36', '36-41'],
             ['26-30', '32-36', '36-41'],
             ['22-25', '27-30', '30-34'],
             ['22-25', '27-30', '30-34'],
             ['26-30', '32-36', '36-41']],
            [['26-30', '32-36', '36-41'],
             ['31-36', '38-43', '43-49'],
             ['31-36', '38-43', '43-49'],
             ['26-30', '32-36', '36-41'],
             ['26-30', '32-36', '36-41'],
             ['31-36', '38-43', '43-49']],
            [WATER, WATER, WATER, WATER, WATER, WATER],
            heals=[False, False, False, True, False, False],
        ), aggregates=[('', [0]), ('', [1]), ('', [2]), ('', [3]), ('', [4]), ('', [5])], is_linked=(1, 'Ardent Thistles'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [1, 1, 1], 'crit': [20, 20, 20]}, spell_id=13531),
        Spell('Earthquake', [75, 142], Effects(
            [['23-27', '29-33']],
            [['28-32', '35-40']],
            [EARTH],
        ), is_linked=(1, 'Mandrake'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [20, 20]}, spell_id=13514),
        Spell('Inoculation', [80, 147], Effects(
            [['31-35', '39-43'],
             ['34-38', '44-48'],
             ['37-41', '49-53'],
             ['40-44', '54-58'],
             ['43-47', '59-63']],
            [['38-42', '47-52'],
             ['41-45', '52-57'],
             ['44-48', '57-62'],
             ['47-51', '62-67'],
             ['50-54', '67-72']],
            [AIR, AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], stacks=5, is_linked=(1, 'Force of Nature'), casting={'ap': [5, 5], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [25, 25]}, spell_id=13569),
        Spell('Natural Gift', [85, 152], Effects(
            [['24-28', '30-35'], ['24-28', '30-35'], ['24-28', '30-35'], ['24-28', '30-35']],
            None,
            [EARTH, FIRE, WATER, AIR],
            heals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], casting={'ap': [2, 2], 'cooldown': [3, 3]}, spell_id=13532),
        Spell('Insolent Bramble', [95, 162], Effects(
            [['25-28', '31-35']],
            [['30-34', '37-42']],
            [EARTH],
        ), is_linked=(2, 'Bramble'), casting={'ap': [3, 3], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [20, 20]}, spell_id=13521),
        Spell('Rise of Sap', [100, 167], Effects(
            [['24-27', '30-34']],
            [['29-33', '36-41']],
            [WATER],
            steals=[True],
        ), is_linked=(2, "Sadida's Tear"), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=13563),
        Spell('Bush Fire', [105, 172], Effects(
            [['26-28', '32-35'], ['13-15', '17-19']],
            [['31-34', '38-42'], ['16-18', '20-23']],
            [FIRE, FIRE],
        ), is_linked=(2, 'Burning Bush'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [20, 20]}, spell_id=13568, conditional={1: 'around_the_target_at_turn_end'}, delayed={1: 'turn_end'}),
        Spell('Poisoned Wind', [110, 177], Effects(
            [['11-13', '13-15']],
            None,
            [AIR],
        ), is_linked=(2, 'Hemlock'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13529, delayed={0: 'turn_begin'}),
        Spell('Miasmas', [125, 192], Effects(
            [['10-12', '12-14']],
            None,
            [AIR],
        ), is_linked=(2, 'Paralysing Sap'), casting={'ap': [2, 2], 'per_turn': [1, 1]}, spell_id=13562, delayed={0: 'turn_end'}),
        Spell('Mangrove', [130, 197], Effects(
            [['29-32', '32-36'], ['29-32', '32-36']],
            [['34-38', '38-43'], ['34-38', '38-43']],
            [WATER, WATER],
            heals=[True, False],
        ), aggregates=[('', [0])], is_linked=(2, 'Contagion'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [25, 25]}, spell_id=14396),
        Spell('Charred Charms', [145], Effects(
            [['28-31']],
            [['34-37']],
            [FIRE],
        ), is_linked=(2, 'Aggressive Bramble'), casting={'ap': [3], 'per_turn': [2], 'crit': [15]}, spell_id=14393),
        Spell('Haunted Forest', [150], Effects(
            [['29-32']],
            [['35-38']],
            [EARTH],
        ), is_linked=(2, 'Bane'), casting={'ap': [3], 'per_turn': [1], 'crit': [20]}, spell_id=13524),
        Spell('Voodoo Curse', [165], Effects(
            [['25-28'], ['14-16']],
            None,
            [WATER, WATER],
        ), is_linked=(2, 'Wild Grass'), casting={'ap': [3], 'cooldown': [2]}, spell_id=13576, conditional={1: 'doll_dies'}),
        Spell('Ardent Thistles', [170], Effects(
            [['8']],
            None,
            [FIRE],
        ), is_linked=(2, 'Voodoo Sacrifice'), casting={'ap': [3], 'cooldown': [3]}, spell_id=13517, delayed={0: 'turn_end'}),
        Spell('Mandrake', [185], Effects(
            [['30-34']],
            [['36-41']],
            [AIR],
        ), is_linked=(2, 'Earthquake'), casting={'ap': [3], 'per_turn': [2], 'per_target': [1], 'crit': [20]}, spell_id=13559),
        Spell('Force of Nature', [190], Effects(
            [['40-45'], ['50-55'], ['60-65'], ['70-75'], ['80-85']],
            [['48-54'], ['58-64'], ['68-74'], ['78-84'], ['88-94']],
            [EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], is_linked=(2, 'Inoculation'), casting={'ap': [5], 'per_turn': [2], 'per_target': [1], 'crit': [25]}, spell_id=13570),
    ],
    'Sram': [
        Spell('Gangsterdom', [1, 66, 132], Effects(
            [['15-17', '20-23', '26-29'], ['20', '40', '80']],
            [['19-21', '24-27', '31-35'], ['20', '40', '80']],
            [EARTH, 'buff_pow'],
        ), stacks=2, is_linked=(1, 'Pitfall'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12902),
        Spell('Deviousness', [1, 67, 133], Effects(
            [['17-19', '22-24', '28-31']],
            [['20-22', '26-29', '34-37']],
            [FIRE],
        ), is_linked=(1, 'Cut-Throat'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12904),
        Spell('Arsenic', [1, 68, 134], Effects(
            [['9-11', '12-14', '16-18']],
            [['12-14', '15-17', '19-22']],
            [AIR],
        ), is_linked=(1, 'Toxines'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 3], 'per_target': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=12907, delayed={0: 'turn_begin'}),
        Spell('Cruelty', [1, 69, 136], Effects(
            [['13-15', '18-20', '22-25']],
            [['16-18', '21-24', '26-30']],
            [WATER],
        ), is_linked=(1, 'Jinx'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12919),
        Spell('Tricky Trap', [15, 82, 149], Effects(
            [['10-12', '13-15', '17-19']],
            None,
            [FIRE],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Waylaying'), casting={'ap': [2, 2, 2], 'per_turn': [1, 1, 1]}, spell_id=12906, conditional={0: 'trap'}),
        Spell('Miry Trap', [20, 87, 154], Effects(
            [['21-25', '27-31', '33-37']],
            None,
            [WATER],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Epidemic'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2]}, spell_id=12916, conditional={0: 'trap'}),
        Spell('Malevolent Trap', [25, 92, 159], Effects(
            [['18-20', '23-26', '28-32']],
            None,
            [EARTH],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Break-In'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2]}, spell_id=12948, conditional={0: 'trap'}),
        Spell('Repelling Trap', [30, 97, 164], Effects(
            [['9-11', '11-14', '14-17']],
            None,
            [AIR],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Frightful Trap'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2]}, spell_id=12914, conditional={0: 'trap'}),
        Spell('Shakedown', [40, 107, 174], Effects(
            [['17-19', '22-24', '27-30'], ['40', '60', '100']],
            [['20-23', '26-29', '32-36'], ['40', '60', '100']],
            [EARTH, 'buff_str'],
            steals=[True, False],
        ), stacks=2, is_linked=(1, 'Perquisition'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12938),
        Spell('Con', [45, 112, 179], Effects(
            [['16-18', '21-23', '25-28'], ['40', '60', '100']],
            [['19-21', '25-28', '30-34'], ['40', '60', '100']],
            [AIR, 'buff_agi'],
            steals=[True, False],
        ), stacks=2, is_linked=(1, 'Larceny'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12911),
        Spell('Raiding', [50, 117, 184], Effects(
            [['17-19', '22-25', '26-29'], ['40', '60', '100']],
            [['20-23', '27-30', '31-35'], ['40', '60', '100']],
            [WATER, 'buff_cha'],
            steals=[True, False],
        ), stacks=2, is_linked=(1, 'Lethal Attack'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=12934),
        Spell('Furrow', [55, 122, 189], Effects(
            [['18-20', '24-27', '27-31'], ['40', '60', '100']],
            [['21-24', '28-32', '32-37'], ['40', '60', '100']],
            [FIRE, 'buff_int'],
            steals=[True, False],
        ), stacks=2, is_linked=(1, 'Toxic Injection'), casting={'ap': [4, 4, 4], 'per_turn': [2, 2, 2], 'crit': [20, 20, 20]}, spell_id=12905),
        Spell('Drift Trap', [65, 131, 198], Effects(
            [['12-14', '15-17', '17-19']],
            None,
            [FIRE],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Insidious Trap'), casting={'ap': [2, 2, 2], 'per_turn': [2, 2, 2]}, spell_id=12942, conditional={0: 'trap'}),
        Spell('Sickrat Trap', [70, 137], Effects(
            [['13-15', '17-19']],
            None,
            [WATER],
        ), aggregates=[('Trap damage', [0])], is_linked=(1, 'Fragmentation Trap'), casting={'ap': [2, 2], 'per_turn': [2, 2]}, spell_id=12931, conditional={0: 'trap'}),
        Spell('Chakra Concentration', [75, 142], Effects(
            [['10', '12'], ['10', '12'], ['10', '12'], ['10', '12']],
            None,
            [EARTH, FIRE, WATER, AIR],
            steals=[True, True, True, True],
        ), aggregates=[('Hit in best element', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(1, 'Plot'), casting={'ap': [3, 3], 'cooldown': [3, 3]}, spell_id=12903),
        Spell('Lethal Trap', [80, 147], Effects(
            [['31-35', '39-43'], ['39-44', '49-54']],
            None,
            [EARTH, EARTH],
        ), aggregates=[('Trap damage - Target with 50% of its HP or more', [0]),
 ('Trap damage - Target with less than 50% of its HP', [1])], is_linked=(1, 'Calamity'), casting={'ap': [3, 3], 'per_turn': [2, 2]}, spell_id=12921, conditional={0: 'trap', 1: 'trap'}),
        Spell('Mistake', [85, 152], Effects(
            [['27-31', '32-36']],
            [['33-37', '38-43']],
            [AIR],
        ), stacks=2, is_linked=(1, 'Perfidy'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [20, 20]}, spell_id=12909),
        Spell('Pitfall', [95, 162], Effects(
            [['23-26', '28-32'],
             ['31-34', '36-40'],
             ['39-42', '44-48'],
             ['47-50', '52-56'],
             ['55-58', '60-64'],
             ['63-66', '68-72']],
            [['27-31', '34-38'],
             ['35-39', '42-46'],
             ['43-47', '50-54'],
             ['51-55', '58-62'],
             ['59-63', '66-70'],
             ['67-71', '74-78']],
            [EARTH, EARTH, EARTH, EARTH, EARTH, EARTH],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4]),
 ('Stack 5', [5])], stacks=5, is_linked=(2, 'Gangsterdom'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [20, 20]}, spell_id=12932),
        Spell('Cut-Throat', [100, 167], Effects(
            [['30-33', '34-38']],
            [['36-40', '40-44']],
            [FIRE],
        ), is_linked=(2, 'Deviousness'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [20, 20]}, spell_id=12935),
        Spell('Toxines', [105, 172], Effects(
            [['5-7', '7-9'],
             ['10-12', '13-15'],
             ['15-17', '19-21'],
             ['20-22', '25-27'],
             ['25-27', '31-33'],
             ['30-32', '37-39']],
            None,
            [AIR, AIR, AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4]),
 ('Stack 5', [5])], is_linked=(2, 'Arsenic'), casting={'ap': [3, 3], 'per_turn': [1, 1]}, spell_id=12933, delayed={0: 'turn_end'}),
        Spell('Jinx', [110, 177], Effects(
            [['29-32', '34-38']],
            [['35-39', '41-46']],
            [WATER],
            steals=[True],
        ), is_linked=(2, 'Cruelty'), casting={'ap': [4, 4], 'per_turn': [1, 1], 'crit': [20, 20]}, spell_id=12922),
        Spell('Plotter', [120, 187], Effects(
            [['26-30', '26-30'],
             ['26-30', '26-30'],
             ['26-30', '26-30'],
             ['26-30', '26-30'],
             ['34-38', '34-38'],
             ['34-38', '34-38'],
             ['34-38', '34-38'],
             ['34-38', '34-38'],
             ['42-46', '42-46'],
             ['42-46', '42-46'],
             ['42-46', '42-46'],
             ['42-46', '42-46'],
             ['50-54', '50-54'],
             ['50-54', '50-54'],
             ['50-54', '50-54'],
             ['50-54', '50-54'],
             ['58-62', '58-62'],
             ['58-62', '58-62'],
             ['58-62', '58-62'],
             ['58-62', '58-62'],
             ['66-70', '66-70'],
             ['66-70', '66-70'],
             ['66-70', '66-70'],
             ['66-70', '66-70']],
            None,
            [EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR],
        ), aggregates=[('Hit in best element', [0]),
 ('', [1]),
 ('', [2]),
 ('', [3]),
 ('Stack 1 - Hit in best element', [4]),
 ('Stack 1', [5]),
 ('Stack 1', [6]),
 ('Stack 1', [7]),
 ('Stack 2 - Hit in best element', [8]),
 ('Stack 2', [9]),
 ('Stack 2', [10]),
 ('Stack 2', [11]),
 ('Stack 3 - Hit in best element', [12]),
 ('Stack 3', [13]),
 ('Stack 3', [14]),
 ('Stack 3', [15]),
 ('Stack 4 - Hit in best element', [16]),
 ('Stack 4', [17]),
 ('Stack 4', [18]),
 ('Stack 4', [19]),
 ('Stack 5 - Hit in best element', [20]),
 ('Stack 5', [21]),
 ('Stack 5', [22]),
 ('Stack 5', [23])], stacks=5, casting={'ap': [3, 3], 'cooldown': [4, 4]}, spell_id=12936, delayed={0: 'double_dies', 1: 'double_dies', 2: 'double_dies', 3: 'double_dies', 4: 'double_dies', 5: 'double_dies', 6: 'double_dies', 7: 'double_dies', 8: 'double_dies', 9: 'double_dies', 10: 'double_dies', 11: 'double_dies', 12: 'double_dies', 13: 'double_dies', 14: 'double_dies', 15: 'double_dies', 16: 'double_dies', 17: 'double_dies', 18: 'double_dies', 19: 'double_dies', 20: 'double_dies', 21: 'double_dies', 22: 'double_dies', 23: 'double_dies'}),
        Spell('Waylaying', [125, 192], Effects(
            [['19-22', '22-25']],
            [['23-26', '27-30']],
            [WATER],
            steals=[True],
        ), is_linked=(2, 'Tricky Trap'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=12939),
        Spell('Epidemic', [130, 197], Effects(
            [['32-36', '36-40'], ['32-36', '36-40']],
            None,
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(2, 'Miry Trap'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'per_target': [1, 1]}, spell_id=12943, delayed={0: 'turn_end', 1: 'turn_end'}),
        Spell('Break-In', [135], Effects(
            [['15-17']],
            [['19-21']],
            [FIRE],
        ), stacks=2, is_linked=(2, 'Malevolent Trap'), casting={'ap': [2], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=14742),
        Spell('Frightful Trap', [140], Effects(
            [['20-22']],
            None,
            [EARTH],
        ), aggregates=[('Trap damage', [0])], is_linked=(2, 'Repelling Trap'), casting={'ap': [2], 'per_turn': [2]}, spell_id=12920, conditional={0: 'trap'}),
        Spell('Perquisition', [150], Effects(
            [['13-15']],
            [['16-18']],
            [FIRE],
        ), is_linked=(2, 'Shakedown'), casting={'ap': [2], 'per_turn': [3], 'per_target': [2], 'crit': [10]}, spell_id=12947),
        Spell('Larceny', [155], Effects(
            [['34-38']],
            [['41-46']],
            [WATER],
        ), stacks=2, is_linked=(2, 'Con'), casting={'ap': [4], 'per_turn': [2], 'crit': [20]}, spell_id=12937),
        Spell('Lethal Attack', [160], Effects(
            [['43-48'], ['54-60']],
            [['52-58'], ['65-72']],
            [EARTH, EARTH],
        ), aggregates=[('Target with 50% of its HP or more', [0]),
 ('Target with less than 50% of its HP', [1])], is_linked=(2, 'Raiding'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [20]}, spell_id=12917),
        Spell('Toxic Injection', [165], Effects(
            [['28-32']],
            [['34-38']],
            [AIR],
        ), stacks=2, is_linked=(2, 'Furrow'), casting={'ap': [5], 'cooldown': [5], 'crit': [25]}, spell_id=12940, delayed={0: 'turn_begin'}),
        Spell('Misconstrual', [170], Effects(
            [['1']],
            None,
            [NEUTRAL],
        ), casting={'ap': [3], 'per_turn': [1]}, spell_id=12945),
        Spell('Insidious Trap', [175], Effects(
            [['8-9'], ['8-9']],
            None,
            [AIR, AIR],
        ), aggregates=[('Trap damage', [0, 1])], is_linked=(2, 'Drift Trap'), casting={'ap': [2], 'per_turn': [1]}, spell_id=12918, conditional={0: 'trap', 1: 'trap'}),
        Spell('Fragmentation Trap', [180], Effects(
            [['48-52'], ['27-31'], ['37-41'], ['47-51']],
            None,
            [FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Trap damage', [0]), ('', [1]), ('', [2]), ('', [3])], is_linked=(2, 'Sickrat Trap'), casting={'ap': [4], 'per_turn': [1]}, spell_id=12941, conditional={0: 'trap', 1: 'trap', 2: 'trap', 3: 'trap'}),
        Spell('Plot', [185], Effects(
            [['20']],
            None,
            ['buff_dam'],
        ), stacks=2, is_linked=(2, 'Chakra Concentration'), casting={'ap': [2], 'per_turn': [2], 'per_target': [1]}, spell_id=14741),
        Spell('Calamity', [190], Effects(
            [['40-44']],
            None,
            [WATER],
        ), aggregates=[('Trap damage', [0])], stacks=4, is_linked=(2, 'Lethal Trap'), casting={'ap': [4], 'per_turn': [1]}, spell_id=12950, conditional={0: 'trap'}),
        Spell('Perfidy', [195], Effects(
            [['56-60']],
            [['62-66']],
            [EARTH],
        ), stacks=4, is_linked=(2, 'Mistake'), casting={'ap': [6], 'per_turn': [3], 'per_target': [2], 'crit': [25]}, spell_id=12949),
        Spell('Mortuary Mark', [200], Effects(
            [['1']],
            None,
            [NEUTRAL],
        ), casting={'ap': [2], 'per_turn': [2], 'per_target': [1]}, spell_id=14313),
    ],
    'Xelor': [
        Spell('Disruption', [1, 66, 132], Effects(
            [['14-16', '18-20', '23-26']],
            [['17-19', '21-24', '28-31']],
            [FIRE],
            steals=[True],
        ), is_linked=(1, 'Cog'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13288),
        Spell('Frostbite', [1, 67, 133], Effects(
            [['6-8', '8-10', '10-12']],
            [['9-11', '11-13', '13-15']],
            [WATER],
        ), is_linked=(1, 'Dust'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13245),
        Spell('Souvenir', [1, 68, 134], Effects(
            [['6-8', '8-10', '10-12']],
            [['9-11', '11-13', '13-15']],
            [AIR],
            steals=[True],
        ), is_linked=(1, 'Permutation'), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13281),
        Spell("Xelor's Punch", [1, 69, 136], Effects(
            [['13-15', '17-20', '22-25']],
            [['16-18', '21-24', '26-30']],
            [EARTH],
        ), is_linked=(1, 'Pendulum'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13252),
        Spell('Shrivelling', [15, 82, 149], Effects(
            [['16-18', '20-23', '25-28'],
             ['20-22', '25-28', '31-34'],
             ['24-26', '30-33', '37-40'],
             ['28-30', '35-38', '43-46']],
            [['19-21', '24-27', '30-34'],
             ['23-25', '29-32', '36-40'],
             ['27-29', '34-37', '42-46'],
             ['31-33', '39-42', '48-52']],
            [AIR, AIR, AIR, AIR],
        ), aggregates=[('Stack 0', [0]), ('Stack 1', [1]), ('Stack 2', [2]), ('Stack 3', [3])], stacks=3, is_linked=(1, 'Hand'), casting={'ap': [3, 3, 3], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13254),
        Spell('Gear', [20, 87, 154], Effects(
            [['14-16', '18-20', '22-24']],
            [['17-19', '21-23', '26-29']],
            [EARTH],
        ), is_linked=(1, 'Dropper'), casting={'ap': [3, 3, 3], 'per_turn': [2, 2, 2], 'crit': [10, 10, 10]}, spell_id=13299),
        Spell('Dark Ray', [30, 97, 164], Effects(
            [['20-22', '27-30', '31-34'],
             ['26-28', '36-39', '43-46'],
             ['32-34', '45-48', '55-58'],
             ['38-40', '54-57', '67-70'],
             ['44-46', '63-66', '79-82']],
            [['24-27', '32-36', '37-41'],
             ['30-33', '41-45', '49-53'],
             ['36-39', '50-54', '61-65'],
             ['42-45', '59-63', '73-77'],
             ['48-51', '68-72', '85-89']],
            [FIRE, FIRE, FIRE, FIRE, FIRE],
        ), aggregates=[('Stack 0', [0]),
 ('Stack 1', [1]),
 ('Stack 2', [2]),
 ('Stack 3', [3]),
 ('Stack 4', [4])], is_linked=(1, 'Drying Up'), casting={'ap': [4, 4, 4], 'per_turn': [1, 1, 1], 'crit': [15, 15, 15]}, spell_id=13253),
        Spell('Slow Down', [35, 102, 169], Effects(
            [['9-11', '12-14', '15-17']],
            [['12-14', '15-17', '18-20']],
            [WATER],
        ), stacks=2, is_linked=(1, "Xelor's Sandglass"), casting={'ap': [2, 2, 2], 'per_turn': [4, 4, 4], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13242),
        Spell('Clock', [50, 117, 184], Effects(
            [['14-16', '19-21', '23-25'], ['26-28', '37-39', '47-49']],
            [['17-19', '23-25', '28-30'], ['29-31', '41-43', '52-54']],
            [EARTH, EARTH],
        ), is_linked=(1, 'Water Clock'), casting={'ap': [4, 4, 4], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [15, 15, 15]}, spell_id=13256, conditional={1: 'on_a_telefrag_target'}),
        Spell('Refraction', [55, 122, 189], Effects(
            [['10-12', '13-15', '16-18'], ['10-12', '13-15', '16-18']],
            [['13-15', '16-18', '19-22'], ['13-15', '16-18', '19-22']],
            [FIRE, FIRE],
        ), aggregates=[('', [0])], is_linked=(1, 'Regulator'), casting={'ap': [2, 2, 2], 'per_turn': [3, 3, 3], 'per_target': [2, 2, 2], 'crit': [5, 5, 5]}, spell_id=13286),
        Spell('Petrification', [70, 137], Effects(
            [['21-23', '27-30']],
            [['25-28', '32-36']],
            [WATER],
        ), is_linked=(1, 'Harmpit'), casting={'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [15, 15]}, spell_id=13290),
        Spell('Distortion', [75, 142], Effects(
            [['23-26', '29-32']],
            [['28-31', '35-38']],
            [AIR],
        ), is_linked=(1, 'Sands of Time'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13289),
        Spell('Cog', [95, 162], Effects(
            [['16-18', '20-22']],
            [['19-21', '24-26']],
            [EARTH],
            steals=[True],
        ), is_linked=(2, 'Disruption'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13283),
        Spell('Dust', [100, 167], Effects(
            [['23-26', '29-32']],
            [['28-31', '35-38']],
            [FIRE],
        ), is_linked=(2, 'Frostbite'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13257),
        Spell('Permutation', [105, 172], Effects(
            [['17-19', '21-24']],
            [['20-23', '25-29']],
            [WATER],
            steals=[True],
        ), is_linked=(2, 'Souvenir'), casting={'ap': [4, 4], 'per_turn': [2, 2], 'crit': [15, 15]}, spell_id=13285),
        Spell('Pendulum', [110, 177], Effects(
            [['27-29', '33-36'], ['27-29', '33-36']],
            [['32-35', '40-43'], ['32-35', '40-43']],
            [AIR, AIR],
        ), aggregates=[('', [0])], is_linked=(2, "Xelor's Punch"), casting={'ap': [4, 4], 'per_turn': [2, 2], 'per_target': [1, 1], 'crit': [15, 15]}, spell_id=13294),
        Spell('Hand', [125, 192], Effects(
            [['6-8', '9-12'], ['6-8', '9-12']],
            [['9-11', '13-16'], ['9-11', '13-16']],
            [EARTH, EARTH],
        ), aggregates=[('', [0])], is_linked=(2, 'Shrivelling'), casting={'ap': [2, 2], 'per_turn': [3, 3], 'per_target': [1, 1], 'crit': [5, 5]}, spell_id=13244, delayed={0: 'turn_begin'}),
        Spell('Dropper', [130, 197], Effects(
            [['16-19', '18-21']],
            [['20-23', '22-25']],
            [WATER],
        ), is_linked=(2, 'Gear'), casting={'ap': [3, 3], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [10, 10]}, spell_id=13259),
        Spell('Drying Up', [140], Effects(
            [['31-34']],
            [['37-41']],
            [AIR],
        ), stacks=3, is_linked=(2, 'Dark Ray'), casting={'ap': [4], 'per_turn': [1], 'crit': [15]}, spell_id=13284),
        Spell("Xelor's Sandglass", [145], Effects(
            [['10-12'], ['23-25']],
            [['13-15'], ['28-30']],
            [FIRE, FIRE],
        ), is_linked=(2, 'Slow Down'), casting={'ap': [2], 'per_turn': [2], 'per_target': [1], 'crit': [5]}, spell_id=13261, delayed={1: 'later_turn'}),
        Spell('Water Clock', [160], Effects(
            [['33-37']],
            [['40-44']],
            [WATER],
        ), is_linked=(2, 'Clock'), casting={'ap': [4], 'per_turn': [3], 'per_target': [2], 'crit': [15]}, spell_id=13298),
        Spell('Regulator', [165], Effects(
            [['25-28']],
            [['30-34']],
            [EARTH],
        ), is_linked=(2, 'Refraction'), casting={'ap': [3], 'per_turn': [1], 'per_target': [1], 'crit': [10]}, spell_id=13248),
        Spell('Harmpit', [180], Effects(
            [['12-14'], ['30-32']],
            [['15-17'], ['36-38']],
            [AIR, AIR],
        ), is_linked=(2, 'Petrification'), casting={'ap': [2], 'per_turn': [2], 'per_target': [1], 'crit': [5]}, spell_id=14651, conditional={1: 'telefragged'}),
        Spell('Sands of Time', [185], Effects(
            [['33-36']],
            [['40-43']],
            [FIRE],
        ), is_linked=(2, 'Distortion'), casting={'ap': [4], 'per_turn': [1], 'crit': [15]}, spell_id=13292),
        Spell('Knell', [200], Effects(
            [['3'],
             ['3'],
             ['3'],
             ['3'],
             ['6'],
             ['6'],
             ['6'],
             ['6'],
             ['9'],
             ['9'],
             ['9'],
             ['9'],
             ['12'],
             ['12'],
             ['12'],
             ['12'],
             ['15'],
             ['15'],
             ['15'],
             ['15'],
             ['18'],
             ['18'],
             ['18'],
             ['18'],
             ['21'],
             ['21'],
             ['21'],
             ['21']],
            [['4'],
             ['4'],
             ['4'],
             ['4'],
             ['7'],
             ['7'],
             ['7'],
             ['7'],
             ['10'],
             ['10'],
             ['10'],
             ['10'],
             ['13'],
             ['13'],
             ['13'],
             ['13'],
             ['16'],
             ['16'],
             ['16'],
             ['16'],
             ['19'],
             ['19'],
             ['19'],
             ['19'],
             ['22'],
             ['22'],
             ['22'],
             ['22']],
            [FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH, FIRE, WATER, AIR, EARTH],
        ), aggregates=[('Stack 0', [0, 1, 2, 3]),
 ('Stack 1', [4, 5, 6, 7]),
 ('Stack 2', [8, 9, 10, 11]),
 ('Stack 3', [12, 13, 14, 15]),
 ('Stack 4', [16, 17, 18, 19]),
 ('Stack 5', [20, 21, 22, 23]),
 ('Stack 6', [24, 25, 26, 27])], stacks=6, casting={'ap': [3], 'cooldown': [2], 'crit': [5]}, spell_id=13300),
    ]
}
DAMAGE_TAKEN = {
    'Cra': [
        {'spell_id': 32471,
         'name': 'Piercing Shot',
         'levels': [120, 187],
         'casting': {'ap': [1, 1], 'per_turn': [2, 2], 'per_target': [1, 1]},
         'percent': [110, 115],
         'stacks': [1, 1],
         'ends_on_hit': [True, True],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
        {'spell_id': 32473,
         'name': 'Vendetta',
         'levels': [175],
         'casting': {'ap': [2], 'per_turn': [1]},
         'percent': [110],
         'stacks': [1],
         'placed': ['trap'],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Forgelance': [
        {'spell_id': 23756,
         'name': 'Hot Iron',
         'levels': [185],
         'casting': {'ap': [3], 'per_turn': [1], 'crit': [15]},
         'percent': [107],
         'stacks': [1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Huppermage': [
        {'spell_id': 13718,
         'name': 'Volcano',
         'levels': [165],
         'casting': {'ap': [2], 'per_turn': [3], 'per_target': [1], 'crit': [10]},
         'percent': [104],
         'stacks': [1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Iop': [
        {'spell_id': 13107,
         'name': 'Jump',
         'levels': [10, 77, 144],
         'casting': {'ap': [4, 4, 4], 'per_turn': [0, 1, 1], 'cooldown': [2, 0, 0]},
         'percent': [110, 112, 115],
         'stacks': [1, 1, 1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
        {'spell_id': 13112,
         'name': 'Massacre',
         'levels': [165],
         'casting': {'ap': [2], 'cooldown': [4]},
         'percent': [115],
         'stacks': [1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Osamodas': [
        {'spell_id': 31112,
         'name': 'Snake Bite',
         'levels': [135],
         'casting': {'ap': [3], 'per_turn': [2], 'crit': [10]},
         'percent': [104],
         'stacks': [1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Ouginak': [
        {'spell_id': 13786,
         'name': 'Venison',
         'levels': [115, 182],
         'casting': {'ap': [1, 1], 'cooldown': [1, 1]},
         'percent': [105, 107],
         'stacks': [1, 1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Sacrier': [
        {'spell_id': 12731,
         'name': 'Decimation',
         'levels': [100, 167],
         'casting': {'ap': [3, 3], 'per_turn': [2, 2], 'crit': [15, 15]},
         'percent': [102, 103],
         'stacks': [2, 2],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
    'Sram': [
        {'spell_id': 12935,
         'name': 'Cut-Throat',
         'levels': [100, 167],
         'casting': {'ap': [4, 4], 'per_turn': [3, 3], 'per_target': [2, 2], 'crit': [20, 20]},
         'percent': [110, 110],
         'stacks': [1, 1],
         'text': {'en': 'x#1% damage sustained',
                  'fr': 'Dommages subis x#1%',
                  'es': 'Daños sufridos x#1%',
                  'pt': 'Danos sofridos x#1%',
                  'de': 'Erlittener Schaden x#1%'}},
    ],
}
HP_SHARE_HITS = {
    'Cra': [
        {'spell_id': 32472,
         'name': 'Reprisal',
         'normal': [{'of': 'target_eroded_hp',
                     'element': 'NEUTRAL',
                     'gate': None,
                     'percent': ['20'],
                     'text': [{'en': "Neutral damage: 20% of the target's eroded HP",
                               'fr': 'Dommages Neutre : 20% PV érodés de la cible',
                               'es': 'Daños neutrales: 20% PdV erosionados del objetivo',
                               'pt': 'Danos neutros: 20% dos PV erodidos do alvo',
                               'de': 'Neutralschaden: 20 % der erodierten LP des Ziels'}]}],
         'critical': [{'of': 'target_eroded_hp',
                       'element': 'NEUTRAL',
                       'gate': None,
                       'percent': ['25'],
                       'text': [{'en': "Neutral damage: 25% of the target's eroded HP",
                                 'fr': 'Dommages Neutre : 25% PV érodés de la cible',
                                 'es': 'Daños neutrales: 25% PdV erosionados del objetivo',
                                 'pt': 'Danos neutros: 25% dos PV erodidos do alvo',
                                 'de': 'Neutralschaden: 25 % der erodierten LP des Ziels'}]}]},
    ],
    'Masqueraider': [
        {'spell_id': 13404,
         'name': 'Masquerade',
         'normal': [{'of': 'caster_hp',
                     'element': 'NEUTRAL',
                     'gate': ['caster_at_least', 50],
                     'percent': ['25'],
                     'text': [{'en': "Neutral damage: 25% of the caster's HP",
                               'fr': 'Dommages Neutre : 25% PV du lanceur',
                               'es': 'Daños neutrales: 25% PdV del lanzador',
                               'pt': 'Danos neutros: 25% dos PV do lançador',
                               'de': 'Neutralschaden: 25 % der LP des Zaubernden'}]},
                    {'of': 'caster_missing_hp',
                     'element': 'NEUTRAL',
                     'gate': ['caster_below', 50],
                     'percent': ['25'],
                     'text': [{'en': "Neutral damage: 25% of the caster's missing HP",
                               'fr': 'Dommages Neutre : 25% PV manquants du lanceur',
                               'es': 'Daños neutrales: 25% PdV faltantes del lanzador',
                               'pt': 'Danos neutros: 25% dos PV perdidos do lançador',
                               'de': 'Neutralschaden: 25 % der fehlenden LP des Zaubernden'}]}],
         'critical': None},
    ],
    'Sacrier': [
        {'spell_id': 12738,
         'name': 'Transfusion',
         'normal': [{'of': 'caster_hp',
                     'element': 'NEUTRAL',
                     'gate': None,
                     'percent': ['8', '9', '10'],
                     'text': [{'en': "Neutral damage: 8% of the caster's HP",
                               'fr': 'Dommages Neutre : 8% PV du lanceur',
                               'es': 'Daños neutrales: 8% PdV del lanzador',
                               'pt': 'Danos neutros: 8% dos PV do lançador',
                               'de': 'Neutralschaden: 8 % der LP des Zaubernden'},
                              {'en': "Neutral damage: 9% of the caster's HP",
                               'fr': 'Dommages Neutre : 9% PV du lanceur',
                               'es': 'Daños neutrales: 9% PdV del lanzador',
                               'pt': 'Danos neutros: 9% dos PV do lançador',
                               'de': 'Neutralschaden: 9 % der LP des Zaubernden'},
                              {'en': "Neutral damage: 10% of the caster's HP",
                               'fr': 'Dommages Neutre : 10% PV du lanceur',
                               'es': 'Daños neutrales: 10% PdV del lanzador',
                               'pt': 'Danos neutros: 10% dos PV do lançador',
                               'de': 'Neutralschaden: 10 % der LP des Zaubernden'}]}],
         'critical': None},
        {'spell_id': 12741,
         'name': 'Retribution',
         'normal': [{'of': 'caster_eroded_hp',
                     'element': 'NEUTRAL',
                     'gate': None,
                     'percent': ['30', '35'],
                     'text': [{'en': "Neutral damage: 30% of the caster's eroded HP",
                               'fr': 'Dommages Neutre : 30% PV érodés du lanceur',
                               'es': 'Daños neutrales: 30% PdV erosionados del lanzador',
                               'pt': 'Danos neutros: 30% dos PV erodidos do lançador',
                               'de': 'Neutralschaden: 30 % der erodierten LP des Zaubernden'},
                              {'en': "Neutral damage: 35% of the caster's eroded HP",
                               'fr': 'Dommages Neutre : 35% PV érodés du lanceur',
                               'es': 'Daños neutrales: 35% PdV erosionados del lanzador',
                               'pt': 'Danos neutros: 35% dos PV erodidos do lançador',
                               'de': 'Neutralschaden: 35 % der erodierten LP des '
                                     'Zaubernden'}]}],
         'critical': [{'of': 'caster_eroded_hp',
                       'element': 'NEUTRAL',
                       'gate': None,
                       'percent': ['30', '35'],
                       'text': [{'en': "Neutral damage: 30% of the caster's eroded HP",
                                 'fr': 'Dommages Neutre : 30% PV érodés du lanceur',
                                 'es': 'Daños neutrales: 30% PdV erosionados del lanzador',
                                 'pt': 'Danos neutros: 30% dos PV erodidos do lançador',
                                 'de': 'Neutralschaden: 30 % der erodierten LP des Zaubernden'},
                                {'en': "Neutral damage: 35% of the caster's eroded HP",
                                 'fr': 'Dommages Neutre : 35% PV érodés du lanceur',
                                 'es': 'Daños neutrales: 35% PdV erosionados del lanzador',
                                 'pt': 'Danos neutros: 35% dos PV erodidos do lançador',
                                 'de': 'Neutralschaden: 35 % der erodierten LP des '
                                       'Zaubernden'}]}]},
        {'spell_id': 12760,
         'name': 'Punishment',
         'normal': [{'of': 'caster_hp',
                     'element': 'NEUTRAL',
                     'gate': None,
                     'percent': ['15'],
                     'text': [{'en': "Neutral damage: 15% of the caster's HP",
                               'fr': 'Dommages Neutre : 15% PV du lanceur',
                               'es': 'Daños neutrales: 15% PdV del lanzador',
                               'pt': 'Danos neutros: 15% dos PV do lançador',
                               'de': 'Neutralschaden: 15 % der LP des Zaubernden'}]}],
         'critical': None},
    ],
}
# AUTO-GENERATED DAMAGE_SPELLS END
DEFAULT_SOFT_CAPS = {
    'vit': [0, None, 0, 0, 0, 0],
    'wis': [0, 0, 0, None, 0, 0],
    'str': [0, 100, 200, 300, None, 0],
    'int': [0, 100, 200, 300, None, 0],
    'cha': [0, 100, 200, 300, None, 0],
    'agi': [0, 100, 200, 300, None, 0]
}
SOFT_CAPS = {'Cra' : DEFAULT_SOFT_CAPS,
             'Ecaflip' : DEFAULT_SOFT_CAPS,
             'Eniripsa' : DEFAULT_SOFT_CAPS,
             'Enutrof' : DEFAULT_SOFT_CAPS,
             'Feca' : DEFAULT_SOFT_CAPS,
             'Iop' : DEFAULT_SOFT_CAPS,
             'Osamodas' : DEFAULT_SOFT_CAPS,
             'Pandawa' : DEFAULT_SOFT_CAPS,
             'Foggernaut' : DEFAULT_SOFT_CAPS,
             'Rogue' : DEFAULT_SOFT_CAPS,
             'Sacrier' : DEFAULT_SOFT_CAPS,
             'Sadida' : DEFAULT_SOFT_CAPS,
             'Sram' : DEFAULT_SOFT_CAPS,
             'Xelor' : DEFAULT_SOFT_CAPS,
             'Eliotrope' : DEFAULT_SOFT_CAPS,
             'Masqueraider' : DEFAULT_SOFT_CAPS,
             'Huppermage' : DEFAULT_SOFT_CAPS,
             'Ouginak' : DEFAULT_SOFT_CAPS,
             'Forgelance' : DEFAULT_SOFT_CAPS}

# Retro costs are per class (classes_fr.json b10..b15)
# Bounds per tier [1:2, 1:1, 2:1, 3:1, 4:1, 5:1]; '-' = no tier, None = unlimited
def _retro_soft_cap(bounds):
    out = []
    prev = 0
    done = False
    for b in bounds:
        if done:
            out.append(0)
        elif b == '-':
            out.append(prev)
        elif b is None:
            out.append(None)
            done = True
        else:
            out.append(b)
            prev = b
    return out

_RETRO_VIT = ['-', None, '-', '-', '-', '-']        # 1:1 to infinity
_RETRO_VIT_SACRIER = [None, '-', '-', '-', '-', '-']  # 1:2 to infinity
_RETRO_WIS = ['-', '-', '-', None, '-', '-']        # 3:1 to infinity
# Element bounds (str/int/cha/agi)
_R_100 = ['-', 100, 200, 300, 400, None]
_R_20 = ['-', 20, 40, 60, 80, None]
_R_50 = ['-', 50, 150, 250, 350, None]
_R_50_AGI = ['-', 50, 100, 150, 200, None]
_R_NO1TO1 = ['-', '-', 50, 150, 250, None]
_R_PANDAWA = ['-', 50, 200, None, '-', '-']
_R_SACRIER = ['-', '-', '-', 100, 150, None]
_R_ENUTROF_INT = ['-', 20, 60, 100, 150, None]
_R_ENUTROF_CHA = ['-', 100, 150, 230, 330, None]
_R_SADIDA_STR = ['-', 50, 250, 300, 400, None]

_RETRO_ELEMENTS = {
    'Cra':      {'str': _R_50,      'int': _R_50,        'cha': _R_20,          'agi': _R_50_AGI},
    'Ecaflip':  {'str': _R_100,     'int': _R_20,        'cha': _R_20,          'agi': _R_50_AGI},
    'Eniripsa': {'str': _R_NO1TO1,  'int': _R_100,       'cha': _R_20,          'agi': _R_20},
    'Enutrof':  {'str': _R_50,      'int': _R_ENUTROF_INT, 'cha': _R_ENUTROF_CHA, 'agi': _R_20},
    'Feca':     {'str': _R_NO1TO1,  'int': _R_100,       'cha': _R_20,          'agi': _R_20},
    'Iop':      {'str': _R_100,     'int': _R_20,        'cha': _R_20,          'agi': _R_20},
    'Osamodas': {'str': _R_NO1TO1,  'int': _R_100,       'cha': _R_100,         'agi': _R_20},
    'Pandawa':  {'str': _R_PANDAWA, 'int': _R_PANDAWA,   'cha': _R_PANDAWA,     'agi': _R_PANDAWA},
    'Sacrier':  {'str': _R_SACRIER, 'int': _R_SACRIER,   'cha': _R_SACRIER,     'agi': _R_SACRIER},
    'Sadida':   {'str': _R_SADIDA_STR, 'int': _R_100,    'cha': _R_100,         'agi': _R_20},
    'Sram':     {'str': _R_100,     'int': _R_NO1TO1,    'cha': _R_20,          'agi': _R_100},
    'Xelor':    {'str': _R_NO1TO1,  'int': _R_100,       'cha': _R_20,          'agi': _R_20},
}

SOFT_CAPS_RETRO = {}
for _cls, _elements in _RETRO_ELEMENTS.items():
    _caps = {'vit': _retro_soft_cap(_RETRO_VIT_SACRIER if _cls == 'Sacrier'
                                    else _RETRO_VIT),
             'wis': _retro_soft_cap(_RETRO_WIS)}
    for _stat, _bounds in _elements.items():
        _caps[_stat] = _retro_soft_cap(_bounds)
    SOFT_CAPS_RETRO[_cls] = _caps


# Touch kept the 2.x costs, one table for every class, Wisdom included
_TOUCH_ELEMENT_CAP = [0, 100, 200, 300, 400, None]
DEFAULT_SOFT_CAPS_TOUCH = {
    'vit': [0, None, 0, 0, 0, 0],
    'wis': [0, 100, 200, 300, 400, None],
    'str': _TOUCH_ELEMENT_CAP,
    'int': _TOUCH_ELEMENT_CAP,
    'cha': _TOUCH_ELEMENT_CAP,
    'agi': _TOUCH_ELEMENT_CAP,
}


def get_soft_caps_for(game_version, char_class):
    """Characteristic soft caps for a class, per game version."""
    if main_game(game_version) == 'retro':
        return SOFT_CAPS_RETRO.get(char_class, DEFAULT_SOFT_CAPS)
    if main_game(game_version) == 'touch':
        return DEFAULT_SOFT_CAPS_TOUCH
    return SOFT_CAPS.get(char_class, DEFAULT_SOFT_CAPS)


def scrolls_push_cost_curve(game_version):
    """Whether scrolled points use up the cheap cost tiers (Retro only, pre-2.48 rule)."""
    return main_game(game_version) == 'retro'


def tier_widths_after_scroll(caps_for_stat, scrolled):
    """Per-tier room left for characteristic points once scrolls are accounted for."""
    scrolled = scrolled or 0
    widths = []
    for i in range(6):
        lo = 0 if i == 0 else caps_for_stat[i - 1]
        hi = caps_for_stat[i]
        if hi is None:
            widths.append(None)
        elif lo is None:
            widths.append(0)
        else:
            consumed = max(0, min(scrolled, hi) - lo)
            widths.append(max(0, (hi - lo) - consumed))
    return widths


# Touch top three scroll tiers need PL>199
TOUCH_HIGH_SCROLL_LEVEL = 200


def max_scroll_for_version(game_version, char_level=None):
    """Highest a characteristic can be scrolled; char_level None gives the version max."""
    if main_game(game_version) == 'touch':
        if char_level is not None and char_level < TOUCH_HIGH_SCROLL_LEVEL:
            return 100
        return 150
    # Retro caps at 101: 100 of scrolls plus one of food
    if main_game(game_version) == 'retro':
        return 101
    return 100


ATTRIBUTE_TO_ELEMENT = {
    'int': 'fire',
    'cha': 'water',
    'agi': 'air',
    'str': 'earth'
}

def get_best_element(char_stats):
    best_element = 'str'
    best_element_val = char_stats['str']
    for element in ['int', 'cha', 'agi']:
        if char_stats[element] > best_element_val:
            best_element = element
            best_element_val = char_stats[element]
    return best_element

def get_equiped_weapon(char_stats):
    weapon = None
    for item in char_stats['items']:
        if item.slot == 'weapon':
            weapon = item
            break
    return weapon

# Hit types that move or drain instead of damaging (the spells page reads this list)
NON_ELEMENTAL_HIT_TYPES = ('pushes', 'steals', 'attracts', 'advances',
                           'steals_mp', 'removes_ap', 'removes_mp')


def raised_by_percent(base, percent):
    """base raised by percent, in integers: the float form turns 25 at +360% into 114."""
    product = base * (100 + percent)
    if isinstance(product, int):
        return product // 100
    return int(product / 100.0)


def calculate_damage(base_damage, char_stats, critical_hit, is_spell):
    damage_instances = []
    for dam in base_damage:
        if dam.element in NON_ELEMENTAL_HIT_TYPES:
            continue
        element = dam.element
        if element == 'best' or element == 'damage' or element == 'best-element': #best/damage/best-element = damage in best element
            element = ATTRIBUTE_TO_ELEMENT[get_best_element(char_stats)]
        element_val = max(char_stats[DAMAGE_TYPE_TO_MAIN_STAT[element]], 0)
        if not dam.heals:
            element_val = element_val + max(char_stats['pow'], 0)
            element_dam = char_stats[element.lower() + "dam"]
            element_dam = element_dam + char_stats['dam']
            if critical_hit:
                element_dam += char_stats['cridam']
        else:
            # Heals: no Power or damage bonus. % spell damage on heals is unconfirmed
            element_dam = char_stats['heals']
        minimum_damage = max(raised_by_percent(dam.min_dam, element_val)
                             + element_dam, 0)
        maximum_damage = max(raised_by_percent(dam.max_dam, element_val)
                             + element_dam, 0)
        if is_spell:
            minimum_damage = minimum_damage * (100 + char_stats['perspedam'])/100
            maximum_damage = maximum_damage * (100 + char_stats['perspedam'])/100
        else:
            minimum_damage = minimum_damage * (100 + char_stats['perweadam'])/100
            maximum_damage = maximum_damage * (100 + char_stats['perweadam'])/100
        damage = CalculatedDamage(min_dam=minimum_damage,
                                  max_dam=maximum_damage,
                                  element=element,
                                  steals=dam.steals,
                                  heals=dam.heals)
        
        damage_instances.append(damage)
    return damage_instances

class CalculatedDamage(BaseDamage):
    pass

class BuffEffect(BaseDamage):
    pass