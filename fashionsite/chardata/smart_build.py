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

import logging

logger = logging.getLogger(__name__)

from django.utils.translation import gettext_lazy
from itertools import product, combinations
import pickle
from chardata.char_blobs import read_char_blob
from chardata.min_stats import MAXIMUMS_KEY

from chardata.options import get_options, set_options
from chardata.weight_table import apply_weight_table
from fashionistapulp.dofus_constants import (DAMAGE_TYPES, STAT_KEY_TO_NAME, MAIN_STATS,
                                             NON_STAT_WEIGHT_KEYS)
from fashionistapulp.game_versions import GAME_VERSIONS
from fashionistapulp.modelresult import characteristic_passives, wisdom_per_ap_mp_dodge_point


ALL_ASPECTS_LIST = ['str', 'int', 'cha', 'agi',
                    'vit', 'res', 'omni', 'wis',
                    'glasscannon', 'dam', 'crit', 'noncrit', 'heal',
                    'aprape', 'mprape',
                    'pvp', 'duel',
                    'trap', 'summon', 'pushback',
                    'pp', 'pods']

# Per-version overrides of the weight engine (tuned for Dofus 3)
# 1.29: wisdom is the AP/MP dodge and removal stat, % res gear is rare
VERSION_WEIGHT_TUNING = {
    'dofus3': {
        'ap_per_char': {1: 184, 2: 371, 3: 570, 4: 581},
        'vit_share_by_level': ((50, 1), (60, 1.5), (80, 1.5), (100, 1.25), (150, 1.25), (170, 1)),
    },
    'beta': {
        'ap_per_char': {1: 184, 2: 371, 3: 570, 4: 581},
        'ap_per_char_last_level': 199,
    },
    'dofus2': {},
    'touch': {
        'zero_stats': ('ref', 'trapdam', 'trapdamper',
                       'permedam', 'perrandam', 'perweadam', 'perspedam',
                       'respermee', 'resperran', 'resperwea'),
        'dodge_from': 'cha',
        'pp_from_cha': False,
        'pods_from_str': False,
    },
    'retro': {
        # No 1.29 item carries these
        'zero_stats': ('cridam', 'apred', 'mpred', 'apres', 'mpres',
                       'lock', 'dodge', 'pshdam', 'pshres', 'crires',
                       'permedam', 'perrandam', 'perweadam', 'perspedam',
                       'respermee', 'resperran', 'resperwea',
                       'neutdam', 'earthdam', 'firedam', 'waterdam', 'airdam'),
        'res_per_factor': lambda level_pct: 2 + 4 * level_pct,
        'wis_base': 4,
        'wis_rape_floor': 12,
        'init_mult': 3,
    },
}
VERSION_WEIGHT_TUNING['touchbeta'] = VERSION_WEIGHT_TUNING['touch']
VERSION_WEIGHT_TUNING['retrobeta'] = VERSION_WEIGHT_TUNING['retro']

# Hand-set weight literals of _set_weights, which keeps its own operand order;
# pairs and triples are read by position
ENGINE_PARAMS = {
    'b': 20,
    'ap_weight': (20, 100),
    'mp_weight': (20, 100),
    'range_weight': (16, 80),
    'attack_factor': {0: 0, 1: 6, 2: 5, 3: 3, 4: 2},
    'glasscannon_attack': 1.5,
    'ap_floor_divisor': 120,
    'dam_box': 2,
    'res_per_factor': (2, 10),
    'lock_dodge_mult': 10,
    'vit_box': 1.5,
    'vit_offset': 0.5,
    'wis_box': 25,
    'wis_base': 2,
    'pow_per_elements': {0: 0, 1: 4, 2: 8, 3: 8, 4: 8.5},
    'glasscannon_pow': 1.5,
    'res_box': 3,
    'glasscannon_res': 0.5,
    'fireres_bonus': (0.5, 0.5),
    'reduction_mult': 12,
    'apres': (5, 1),
    'mpres': (2, 1),
    'reduction_floor': (20, 5),
    'rape_mult': 2.5,
    'dam_box_floor': 30,
    'heals_mult': 8,
    'heal_box': (4, 1.5),
    'int_per_heals': 5,
    'trapdam': (10, 3),
    'trapdamper': (3, 1),
    'pp': (10, 0.2, 0),
    'init': (0.3, 0.1, 0.03),
    'pods_box': 10,
    'pshdam': (15, 10),
    'summon': ((40, 10), (20, 0)),
    'pshres': 0.1,
    'crires': (2, 0.2),
    'ch': {'crit': 140, 'noncrit': -4, 'plain': 12},
    'crit_box_cridam': 1.85,
    'final_damage_effect': (2, 12),
    'melee_attack_share': (0.1, 0.7),
    'weapon_share': (0.0, 0.25),
    'melee_defense_share': (0.2, 0.4),
    'final_res_mult': 5,
}

ALL_ASPECTS = set(ALL_ASPECTS_LIST)

# Stat each aspect raises, the wizard hides the aspect when it's zeroed
ASPECT_CORE_STAT = {
    'aprape': 'apred',
    'mprape': 'mpred',
    'pushback': 'pshdam',
    'trap': 'trapdam',
}


def inert_aspects(game_version):
    """The aspects that cannot change a build in this version."""
    zeroed = set(VERSION_WEIGHT_TUNING.get(game_version, {}).get('zero_stats', ()))
    return sorted(aspect for aspect, stat in ASPECT_CORE_STAT.items()
                  if stat in zeroed)

ASPECT_TO_NAME = {
    'str': gettext_lazy('Strength'),
    'int': gettext_lazy('Intelligence'),
    'cha': gettext_lazy('Chance'),
    'agi': gettext_lazy('Agility'),
    'vit': gettext_lazy('Vitality'),
    'res': gettext_lazy('Resists'),
    'omni': gettext_lazy('Omni-Elemental'),
    'wis': gettext_lazy('Leeching'),
    'dam': gettext_lazy('Linear Damage'),
    'crit': gettext_lazy('Critical Hits'),
    'noncrit': gettext_lazy('Avoid Critical Hits'),
    'heal': gettext_lazy('Linear Heals'),
    'aprape': gettext_lazy('AP Removal'),
    'mprape': gettext_lazy('MP Removal'),
    'pvp': gettext_lazy('Group PVP'),
    'duel': gettext_lazy('Duel PVP'),
    'trap': gettext_lazy('Traps'),
    'summon': gettext_lazy('Summons'),
    'pushback': gettext_lazy('Pushback'),
    'pp': gettext_lazy('Prospecting'),
    'pods': gettext_lazy('Pods'),
    'balanced': gettext_lazy('Balanced'),
    'glasscannon': gettext_lazy('Glass-Cannon'),
}

ASPECT_TO_SHORT_NAME = {
    'str': 'Str',
    'int': 'Int',
    'cha': 'Cha',
    'agi': 'Agi',
    'vit': 'Vit',
    'res': 'Res',
    'omni': 'Omni',
    'wis': 'Leecher',
    'dam': 'Dam',
    'crit': 'Crit',
    'noncrit': 'Non-Crit',
    'heal': 'Heals',
    'aprape': 'AP Red',
    'mprape': 'MP Red',
    'pvp': 'PVP',
    'duel': 'Duel',
    'trap': 'Traps',
    'summon': 'Summons',
    'pushback': 'Pushback',
    'pp': 'PP',
    'pods': 'Pods',
    'glasscannon': 'Glass Cannon',
}

RACE_TO_BUILD_PROFILE = {
    'default': {
        'endgame_mins': (11, 6), # Min AP and MP for level 200.
        'meleeness': 0.5, # Importance of melee attacks (0.0-1.0)
        'neutdam': 0.1, # Neutral damage w. as a fraction of earth damage w.
        'range_importance': 1.0, # Percentage of range required, relative to a highly range
                                 # dependent build.
        'apred_importance': 0.0, # Percentage of importance of AP Reduction.
        'mpred_importance': 0.0, # Percentage of importance of MP Reduction.
        'lock_importance': 0.4, # Percentage of importance of Lock.
        'dodge_importance': 0.4, # Percentage of importance of Dodge.
        'vit_importance': 0.5, # Percentage of importance of Vitality.
        'pshdam_importance': 0.0, # Percentage of importance of Pushback Damage.
        'heals_importance': 0.0, # Percentage of heals importance.
        'summons_are_important': False, # Whether summons weight should scale.
        'min_summons_low_level': 1, # Minimum summons at level 40-149.
        'min_summons_high_level': 1, # Minimum summons at level 150+.
        'pow_power': 1.0, # Percentage of how effective power is.
        'traps_are_important': False, # Whether trap damage matters.
        'earthdam': 0.0, # Importance of earth damage as multiple of Strength.
        'firedam': 0.0, # Importance of fire damage as multiple of Intelligence.
        'waterdam': 0.0, # Importance of water damage as multiple of Chance.
        'airdam': 0.0, # Importance of air damage as multiple of Agility.
        'cridam': 0.45, # Importance of Critical Damage for 1/2 crit chars relative to Damage.
        'fireres': 0.0, # Increase % of Linear Fire Resist
        '%fireres': 0.0, # Increase % of % Fire Resist
    },
    'Cra': {
        'all': {
            'mpred_importance': 0.6,
            'lock_importance': 0.1,
            'dodge_importance': 0.9,
            'vit_importance': 0.4,
            'pshdam_importance': 0.2,
            'meleeness': 0.0,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Ecaflip': {
        'all': {
            'range_importance': 0.5,
            'cridam': 0.4,
            'vit_importance': 0.6,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Eniripsa': {
        'all': {
            'apred_importance': 0.1,
            'mpred_importance': 0.1,
            'lock_importance': 0.1,
            'pshdam_importance': 0.05,
            'heals_importance': 0.05,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Enutrof': {
        'all': {
            'apred_importance': 0.1,
            'mpred_importance': 1.0,
            'dodge_importance': 0.5,
            'min_summons_low_level': 2,
            'min_summons_high_level': 2,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Feca': {
        'all': {
            'range_importance': 0.5,
            'neutdam': 1.0,
            'apred_importance': 0.2,
            'mpred_importance': 0.2,
            'lock_importance': 0.6,
            'cridam': 0.25,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Foggernaut': {
        'all': {
            'range_importance': 0.5,
            'lock_importance': 0.2,
            'dodge_importance': 0.5,
            'vit_importance': 0.7,
            'heals_importance': 0.15,
            'mpred_importance': 0.1,
            'cridam': 0.3,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Iop': {
        'all': {
            'range_importance': 0,
            'mpred_importance': 0.1,
            'lock_importance': 0.6,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Masqueraider': {
        'all': {
            'meleeness': 0.8,
            'range_importance': 0.5,
            'mpred_importance': 0.1,
            'dodge_importance': 0.1,
            'vit_importance': 0.8,
            'pshdam_importance': 0.1,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Osamodas': {
        'all': {
            'lock_importance': 0.5,
            'dodge_importance': 0.6,
            'vit_importance': 0.6,
            'range_importance': 0.0,
            'summons_are_important': True,
            'min_summons_low_level': 2,
            'min_summons_high_level': 3,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Pandawa': {
        'all': {
            'range_importance': 0.5,
            'dodge_importance': 0.3,
            'min_summons_high_level': 2,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Rogue': {
        'all': {
            'meleeness': 0.0,
            'vit_importance': 0.6,
            'range_importance': 0.5,
            'cridam': 0.25,
            'pow_power': 1.2, # Power important for bomb damage
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Sacrier': {
        'all': {
            'meleeness': 1.0,
            'range_importance': 0.25,
            'lock_importance': 0.7,
            'vit_importance': 0.7,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Sadida': {
        'all': {
            'range_importance': 0.0,
            'mpred_importance': 0.5,
            'dodge_importance': 0.6,
            'min_summons_low_level': 2,
            'min_summons_high_level': 3,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Sram': {
        'all': {
            'range_importance': 1.0,
            'mpred_importance': 0.2,
            'lock_importance': 0.8,
            'traps_are_important': True,
            'cridam': 0.35,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Xelor': {
        'all': {
            'meleeness': 0.4,
            'range_importance': 0.5,
            'apred_importance': 1.0,
            'dodge_importance': 0.5,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Eliotrope': {
        'all': {
            'meleeness': 0.1,
            'range_importance': 0.0,
            'dodge_importance': 0.5,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Huppermage': {
        'all': {
            'dodge_importance': 0.3,
            'lock_importance': 0.5,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
        'agi/int': {
            'airdam': 6.0,
            'firedam': 6.0,
        },
        'agi/str': {
            'earthdam': 6.0,
            'airdam': 6.0,
        },
        'cha/int': {
            'firedam': 6.0,
            'waterdam': 6.0,
        },
        'cha/str': {
            'earthdam': 6.0,
            'waterdam': 6.0,
        },
    },
    'Ouginak': {
        'all': {
            'vit_importance': 0.7,
            'range_importance': 0.0,
            'dodge_importance': 0.3,
            'lock_importance': 0.6,
            'mpred_importance': 0.3,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    'Forgelance': {
        'all': {
            'meleeness': 0.5,
            'range_importance': 0.5,
            'dodge_importance': 0.5,
            'lock_importance': 0.5,
            'mpred_importance': 0.2,
            'vit_importance': 0.6,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
        },
    },
    # Reach and vitality read by class_reach: no damage spell takes range and its AP removal cannot be dodged.
    # Dodge and heals are judged on the kit (meta/dofus3_3.8/bellaphone_kit_0812.md in the loop folder). On the
    # 3.8.2.5 door bench (bellaphone_variants_grid_0812.json) a cridam of 0.25 and a pushback weight of 0.1 cost
    # water up to 4.4% of the turn, and air without range lost 1.8% (plain) and 11.5% (glass cannon)
    'Bellaphone': {
        'all': {
            'meleeness': 0.0,
            'range_importance': 0.0,
            'vit_importance': 0.7,
            'dodge_importance': 0.3,
            'heals_importance': 0.05,
            'pow_power': 1.0,
        },
        'str': {
            'earthdam': 6.0,
        },
        'int': {
            'firedam': 6.0,
        },
        'cha': {
            'waterdam': 6.0,
        },
        'agi': {
            'airdam': 6.0,
            # Its range pieces carry its best air sets: +11.3% turn plain, 0 in glass cannon
            'range_importance': 0.5,
        },
    },
}

RACES_WITH_HYBRID_PROFILES = ['Huppermage']

# Per-version class profiles, same shape as RACE_TO_BUILD_PROFILE
RACE_PROFILE_OVERRIDES_BY_VERSION = {
    # How the crit curve is read, by class, element and style (see crit_curve.class_reading)
    'dofus3': {
        'default': {'crit_reading': None},
        'Xelor': {
            'agi/int': {'crit_reading': {'all_presets': {'anchor': 'weapon_envelope'}}},
        },
    },
    'beta': {},
    'dofus2': {},
    'touch': {
        # Its own 22-spell kit, reach and vitality read by class_reach
        'Bellaphone': {
            'all': {'meleeness': 0.5, 'range_importance': 0.5, 'vit_importance': 0.5},
        },
        # Barricade Arrow (33-36) leads the kit; the air kit tops at 26-28.
        'Cra': {
            'str': {'earthdam': 6.5},
            'agi': {'airdam': 5.0},
        },
        # Healer on Touch; Troubling Word (42-44) leads, air tops at 28-30
        'Eniripsa': {
            'all': {'heals_importance': 0.5},
            'int': {'firedam': 6.5},
            'agi': {'airdam': 5.0},
        },
        # The fire path lacks power; earth and water kits are even (34-38).
        'Enutrof': {
            'int': {'firedam': 5.5},
        },
        # Furnace (33-37) leads a small, even kit.
        'Feca': {
            'int': {'firedam': 6.5},
        },
        # Ecume (38-42) leads, with 5 water spells.
        'Foggernaut': {
            'cha': {'waterdam': 6.5},
        },
        # Sword of Fate (41-45) leads the kit.
        'Iop': {
            'int': {'firedam': 6.5},
        },
        # The Touch Zobal is restricted to the air pathway; water tops at 26-30.
        'Masqueraider': {
            'agi': {'airdam': 6.5},
            'cha': {'waterdam': 5.5},
        },
        # Pandatak (42-46) leads the kit.
        'Pandawa': {
            'str': {'earthdam': 6.5},
        },
        # Carnage (41-45) leads; the earth kit tops at 28-32.
        'Sacrier': {
            'agi': {'airdam': 6.5},
            'str': {'earthdam': 5.0},
        },
        # Aggressive Brambles (41-46) leads the kit.
        'Sadida': {
            'str': {'earthdam': 6.5},
        },
        # Deadly Attack (50-54) leads; the fire kit tops at 32-36.
        'Sram': {
            'str': {'earthdam': 6.5},
            'int': {'firedam': 5.0},
        },
    },
    'retro': {
        # Expiation (37-39 water) hits hardest, earth has two spells, air is PvP
        'Cra': {
            'str': {
                'earthdam': 5.0,
            },
            'cha': {
                'waterdam': 6.5,
            },
            'agi': {
                'airdam': 5.5,
            },
        },
        # 2 HP per vitality point; Dissolution (22-26 water steal) for PvM
        'Sacrier': {
            'all': {
                'vit_importance': 1.0,
            },
            'cha': {
                'waterdam': 6.5,
            },
        },
        # Storm of Power (36-40 fire) and Iop's Wrath (51-70 earth) lead, air is weak
        'Iop': {
            'int': {
                'firedam': 6.5,
            },
            'agi': {
                'airdam': 4.5,
            },
        },
        # Heals scale with intelligence; water is Vampiric Word (31-40 steal)
        'Eniripsa': {
            'all': {
                'heals_importance': 0.6,
            },
            'cha': {
                'waterdam': 6.5,
            },
        },
        # Pelle Massacrante (45-50 water) is the biggest hit
        'Enutrof': {
            'cha': {
                'waterdam': 6.5,
            },
        },
        # Earth traps early, then Deadly Attack (41-60)
        'Sram': {
            'str': {
                'earthdam': 6.5,
            },
        },
        # Burning Glyph and the armors scale with int; water is weak (Bubble 16-24)
        'Feca': {
            'int': {
                'firedam': 6.5,
            },
            'str': {
                'earthdam': 5.0,
            },
            'cha': {
                'waterdam': 5.5,
            },
        },
        # Crackler Punch (18-37 fire), int also boosts heals
        'Osamodas': {
            'int': {
                'firedam': 6.5,
            },
        },
        # Fire early; earth hits hardest late (Xelor Punch 41-45)
        'Xelor': {
            'int': {
                'firedam': 6.5,
            },
            'cha': {
                'waterdam': 5.5,
            },
        },
        # Earth: 6 spells, topped by Feline Spirit (36-50)
        'Ecaflip': {
            'str': {
                'earthdam': 6.5,
            },
        },
        # Mostly earth (Aggressive Brambles), fire tops at 11-20
        'Sadida': {
            'str': {
                'earthdam': 6.5,
            },
            'int': {
                'firedam': 5.0,
            },
        },
    },
}
RACE_PROFILE_OVERRIDES_BY_VERSION['touchbeta'] = RACE_PROFILE_OVERRIDES_BY_VERSION['touch']
RACE_PROFILE_OVERRIDES_BY_VERSION['retrobeta'] = RACE_PROFILE_OVERRIDES_BY_VERSION['retro']


def _class_profile(race):
    """A class with no profile of its own (new in a beta) takes the default one."""
    return RACE_TO_BUILD_PROFILE.get(race) or {'all': {}}


def _version_profile(race, game_version):
    return RACE_PROFILE_OVERRIDES_BY_VERSION.get(game_version, {}).get(race)


def param_for_build(race, elements, param, policy='max', game_version='dofus3'):
    if len(elements) == 0:
        return _param_for_race(race, param, game_version)
    elif len(elements) == 1:
        return _param_for_profile_element(race, elements[0], param,
                                          is_combination=False,
                                          game_version=game_version)
    else:
        values = []

        if race in RACES_WITH_HYBRID_PROFILES:
            for element_combination in combinations(elements, 2):
                combination = '/'.join(sorted(element_combination))
                param_for_element = _param_for_profile_element(race, combination, param,
                                                               is_combination=True,
                                                               game_version=game_version)
                if param_for_element is not None:
                    # Weight 2 for combinations.
                    for _ in  range(2):
                        values.append(param_for_element)

        for element in elements:
            param_for_element = _param_for_profile_element(race, element, param,
                                                           is_combination=False,
                                                           game_version=game_version)
            # Weight 1 for single elements.
            values.append(param_for_element)

        if policy == 'max':
            return max(values)
        elif policy == 'float_avg':
            return sum(values) / float(len(values))
        else:
            logger.warning('Unknown aggregation policy %s', policy)

def _param_for_profile_element(race, element, param, is_combination, game_version='dofus3'):
    override = _version_profile(race, game_version)
    if override is not None:
        val = (override.get(element) or {}).get(param)
        if val is not None:
            return val

    profile = _class_profile(race)
    element_profile = profile.get(element, None)
    if element_profile is not None:
        val = element_profile.get(param, None)
        if val is not None:
            return val

    if is_combination:
        return None
    else:
        return _param_for_race(race, param, game_version)

def _param_for_race(race, param, game_version='dofus3'):
    override = _version_profile(race, game_version)
    if override is not None:
        val = (override.get('all') or {}).get(param)
        if val is not None:
            return val

    profile = _class_profile(race)
    val = profile['all'].get(param, None)
    if val is not None:
        return val

    default_override = _version_profile('default', game_version)
    if default_override is not None and param in default_override:
        return default_override[param]
    return RACE_TO_BUILD_PROFILE['default'][param]

def _is_mule_or_leech(aspects):
    elements = get_elements(aspects)
    is_mule = not elements and ('pp' in aspects or 'pods' in aspects)
    is_leech = not elements and 'wis' in aspects and 'pp' not in aspects and 'pods' not in aspects
    return is_mule, is_leech

MULE_STATS = {'wis': 'wis', 'pp': 'pp', 'pods': 'pod'}
# A Strength weight turns on model.py's special Dofus prices
MULE_STATS_PRICED_THROUGH_CHARACTERISTIC = ('pp',)
# Stored mule weights carry these at 0 too
MULE_ZERO_KEYS = ('ref', 'trapdam', 'trapdamper')

def mule_stats(aspects):
    """The stats a build without an element weighs alone: Wisdom, Prospecting, Pods for their boxes."""
    if get_elements(aspects):
        return set()
    return {stat for aspect, stat in MULE_STATS.items() if aspect in aspects}

def _mule_weights(w, stats, game_version):
    """Every weight 0 but the mule's stats and the Chance that gives Prospecting."""
    kept = {stat: w[stat] for stat in stats}
    for stat, characteristic, per, gain in characteristic_passives(game_version):
        if stat in stats and stat in MULE_STATS_PRICED_THROUGH_CHARACTERISTIC:
            kept[characteristic] = kept.get(characteristic, 0) + w[stat] * gain / float(per)
    for key in set(w).union(MULE_ZERO_KEYS):
        if key not in NON_STAT_WEIGHT_KEYS:
            w[key] = kept.get(key, 0)

def level_minimums(char, aspects):
    """{stat name: minimum} for AP, MP, Range and Summons at the char's level, class and aspects."""
    race = char.char_class
    game_version = getattr(char, 'game_version', 'dofus3') or 'dofus3'
    level = char.level
    elements = get_elements(aspects)
    is_mule, is_leech = _is_mule_or_leech(aspects)

    mins = {}

    # AP/MP/Range/Summons
    if is_mule or is_leech:
        mins['ap'] = 0
        mins['mp'] = 0
        mins['range'] = 0
    elif level < 60:
        mins['ap'], mins['mp'] = 6, 3
        mins['range'] = 0
    elif level < 120:
        mins['ap'] = 8
        mins['mp'] = 5 if level >= 100 and game_version in ('dofus3', 'beta') else 4
        mins['range'] = 2
    elif level < 160:
        mins['ap'], mins['mp'] = 9, 5
        mins['range'] = 3
    elif level < 199:
        mins['ap'], mins['mp'] = 10, 5
        mins['range'] = 4
    elif level < 200:
        mins['ap'], mins['mp'] = 11, 5
        mins['range'] = 4
    else:
        mins['ap'], mins['mp'] = param_for_build(race, elements, 'endgame_mins', game_version=game_version)
        mins['range'] = 4

    if not (is_mule or is_leech):
        mins['range'] = round(mins['range']
                              * param_for_build(race, elements, 'range_importance', 'float_avg', game_version=game_version))

    if not is_mule and not is_leech and char.minimum_stats:
        saved = read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)
        for stat_key, stat_name in [('ap', 'AP'), ('mp', 'MP'), ('range', 'Range')]:
            if stat_name in saved:
                mins[stat_key] = max(mins[stat_key], saved[stat_name])
    
    if level < 40:
        mins['summon'] = 1
    elif level < 180:
        mins['summon'] = param_for_build(race, elements, 'min_summons_low_level', game_version=game_version)
    else:
        mins['summon'] = param_for_build(race, elements, 'min_summons_high_level', game_version=game_version)

    if 'summon' in aspects:
        mins['summon'] += 1

    return {STAT_KEY_TO_NAME[k]: int(v) for k, v in mins.items()}

def recomputed_minimums(char, aspects):
    """The minimums a recompute stores: the level minimums, and the saved maximums kept."""
    mins_by_name = level_minimums(char, aspects)
    if char.minimum_stats:
        saved = read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)
        if saved.get(MAXIMUMS_KEY):
            mins_by_name[MAXIMUMS_KEY] = saved[MAXIMUMS_KEY]
    return mins_by_name

def _set_minimums(char, aspects):
    mins_by_name = recomputed_minimums(char, aspects)
    is_mule, is_leech = _is_mule_or_leech(aspects)

    # Options
    options = get_options(char)
    # TODO: Implement soft mode and hard mode. In soft mode, avoid switching options.
    # if level == 200:
    #    options['ap_exo'] = (level == 200)
    #    options['mp_exo'] = True if level == 200 else 'gelano' if level >= 120 else False
    #    options['turq_dofus'] = (level >= 190)
    #options['shields'] = ('duel' in aspects)
    if is_mule or is_leech:
        # Prysmaradites are combat only, Cawwot is the wisdom Dofus
        if is_leech:
            options['dofus'] = 'cawwot'
        options['prysmaradite'] = False
    else:
        options['dofus'] = 'cawwot' if ('wis' in aspects) else True
    set_options(char, options)

    # Set result in char
    char.minimum_stats = pickle.dumps(mins_by_name)

WAKFU_MULE = 'mule'


def _wakfu_elements(value):
    """The elements of a char as a tuple: a string is one element, or several separated by commas."""
    if value is None:
        return ()
    if isinstance(value, str):
        value = value.split(',')
    return tuple(name.strip() for name in value if name.strip())


class WakfuChoicesMissing(ValueError):
    """A Wakfu build without the class, preset or elements its weights are read from."""


def _wakfu_standard_weights(char):
    """The weights of the Wakfu registry for the class, level, preset and elements the char carries."""
    class_id = getattr(char, 'wakfu_class_id', None)
    preset = getattr(char, 'wakfu_preset', None)
    elements = _wakfu_elements(getattr(char, 'wakfu_elements', None))
    missing = [name for name, value in (('wakfu_class_id', class_id), ('wakfu_preset', preset))
               if value is None or value == '']
    if preset != WAKFU_MULE and not elements:
        missing.append('wakfu_elements')
    if not char.level:
        missing.append('level')
    if missing:
        raise WakfuChoicesMissing('a Wakfu build needs %s to be weighed' % ', '.join(missing))
    import importlib
    wakfu_presets = importlib.import_module('fashionistapulp.wakfu_presets')
    return wakfu_presets.standard_weights(
        class_id, char.level, preset, () if preset == WAKFU_MULE else elements,
        getattr(char, 'wakfu_content', None) or 'pvm')


def vit_follows_the_level(char):
    """Whether the version weighs vitality by level at the level of the build, which it did not always do."""
    points = VERSION_WEIGHT_TUNING.get(char.game_version, {}).get('vit_share_by_level')
    return bool(points) and _share_at(char.level, points) != 1


def get_standard_weights(char, table=True, vit_by_level=True):
    known = GAME_VERSIONS.get(getattr(char, 'game_version', None))
    if known is not None and not known.dofus:
        return _wakfu_standard_weights(char)
    w = _set_weights(char, get_char_aspects(char), apply=False, table=table,
                     vit_by_level=vit_by_level)
    return w

def _dodge_lock_floors(w, tuning, keys=None):
    """Agility (or the version's dodge stat) is worth a tenth of the dodge and lock it brings."""
    if tuning.get('dodge_from', 'agi') == 'agi':
        floors = [('agi', (w['dodge'] + w['lock']) / 10)]
    else:
        floors = [('agi', w['lock'] / 10), (tuning['dodge_from'], w['dodge'] / 10)]
    for stat, floor in floors:
        if keys is None or stat in keys:
            w[stat] = max(w[stat], floor)

def _prospecting_floor(w, tuning, keys=None):
    """Chance is worth a tenth of the prospecting it brings, and the prospecting weight comes on top."""
    if tuning.get('pp_from_cha', True) and (keys is None or 'cha' in keys):
        w['cha'] = max(w['cha'], w['pp'] / 10.0)
        w['cha'] += 0.1 * w['pp']

def _characteristic_floors(w, tuning, keys):
    """The floors of the characteristics in `keys`, once the table has written their weights."""
    _dodge_lock_floors(w, tuning, keys)
    _prospecting_floor(w, tuning, keys)

def _set_weights(char, aspects, apply=True, table=True, vit_by_level=True):
    race = char.char_class
    level = char.level
    level_pct = level / 200.0
    elements = get_elements(aspects)
    element_count = len(elements)
    game_version = getattr(char, 'game_version', 'dofus3') or 'dofus3'
    tuning = VERSION_WEIGHT_TUNING.get(game_version, {})
    params = ENGINE_PARAMS

    def pfb(*args, **kwargs):
        kwargs.setdefault('game_version', game_version)
        return param_for_build(*args, **kwargs)

    w = {}

    # Weights
    b = params['b']

    ap_base, ap_slope = params['ap_weight']
    mp_base, mp_slope = params['mp_weight']
    range_base, range_slope = params['range_weight']
    w['ap'] = (ap_base + ap_slope * level_pct) * b
    w['mp'] = (mp_base + mp_slope * level_pct) * b
    range_importance = pfb(race, elements, 'range_importance', 'float_avg')
    w['range'] = (range_base + range_slope * level_pct) * range_importance * b
    attack_factor = params['attack_factor'][element_count]
    if 'glasscannon' in aspects:
        attack_factor *= params['glasscannon_attack']
    ap_per_char = tuning.get('ap_per_char', {}).get(element_count, 0)
    if level > tuning.get('ap_per_char_last_level', level):
        ap_per_char = 0
    ap_floor_divisor = params['ap_floor_divisor']
    if ap_per_char * attack_factor * w['ap'] / ap_floor_divisor > w['ap']:
        w['ap_before_floor'] = w['ap']
        w['ap'] = ap_per_char * attack_factor * w['ap'] / ap_floor_divisor
    dam_mult = params['dam_box'] if 'dam' in aspects else 1
    if 'res_per_factor' in tuning:
        res_per_factor = tuning['res_per_factor'](level_pct)
    else:
        res_base, res_slope = params['res_per_factor']
        res_per_factor = res_base + (res_slope * level_pct * level_pct)
    w['lock'] = (pfb(race, elements, 'lock_importance', 'float_avg')
                 * params['lock_dodge_mult'] * b)
    w['dodge'] = (pfb(race, elements, 'dodge_importance', 'float_avg')
                  * params['lock_dodge_mult'] * b)
    if 'vit' in aspects:
        w['vit'] = params['vit_box'] * b
    else:
        w['vit'] = (pfb(race, elements, 'vit_importance', 'float_avg')
                    + params['vit_offset']) * b
    if elements and vit_by_level and 'vit_share_by_level' in tuning:
        w['vit'] *= _share_at(level, tuning['vit_share_by_level'])
    w['hp'] = w['vit']

    w['wis'] = (params['wis_box'] if 'wis' in aspects
                else tuning.get('wis_base', params['wis_base'])) * b
    w['str'] = attack_factor * b if 'str' in elements else 0
    w['int'] = attack_factor * b if 'int' in elements else 0
    w['agi'] = attack_factor * b if 'agi' in elements else 0
    w['cha'] = attack_factor * b if 'cha' in elements else 0
    _dodge_lock_floors(w, tuning)
    # Power counts for every element played
    w['pow'] = params['pow_per_elements'][element_count] * b
    if 'glasscannon' in aspects:
        w['pow'] *= params['glasscannon_pow']
    w['pow'] *= pfb(race, elements, 'pow_power', 'float_avg')

    w['earthdam'] = w['str'] * pfb(race, elements, 'earthdam') * dam_mult
    w['firedam'] = w['int'] * pfb(race, elements, 'firedam') * dam_mult
    w['airdam'] = w['agi'] * pfb(race, elements, 'airdam') * dam_mult
    w['waterdam'] = w['cha'] * pfb(race, elements, 'waterdam') * dam_mult
    w['neutdam'] = pfb(race, elements, 'neutdam') * w['earthdam']
    w['dam'] = w['neutdam'] + w['earthdam'] + w['firedam'] + w['airdam'] + w['waterdam']
    res_w = ((params['res_box'] if 'res' in aspects else 1)
             * (params['glasscannon_res'] if 'glasscannon' in aspects else 1)
             * b)
    resper_w = res_per_factor * res_w
    for damage_type in DAMAGE_TYPES:
        w['%sres' % damage_type] = res_w
        w['%sresper' % damage_type] = resper_w
    
    fireres_slope, fireres_base = params['fireres_bonus']
    linear_res_bonus_factor = (fireres_slope * level_pct + fireres_base)
    w['fireres'] *= (1 + pfb(race, elements, 'fireres', 'float_avg') * linear_res_bonus_factor)
    w['fireresper'] *= (1 + pfb(race, elements, '%fireres', 'float_avg'))
    
    w['apred'] = (pfb(race, elements, 'apred_importance', 'float_avg')
                  * params['reduction_mult'] * b)
    w['mpred'] = (pfb(race, elements, 'mpred_importance', 'float_avg')
                  * params['reduction_mult'] * b)
    apres_pvp, apres_pve = params['apres']
    mpres_pvp, mpres_pve = params['mpres']
    w['apres'] = apres_pvp * b if 'pvp' in aspects else apres_pve * b
    w['mpres'] = mpres_pvp * b if 'pvp' in aspects else mpres_pve * b
    
    reduction_floor_bare, reduction_floor_played = params['reduction_floor']
    minimum_red = (reduction_floor_bare * b if len(elements) == 0
                   else reduction_floor_played * b)
    if 'aprape' in aspects:
        w['apred'] = max(params['rape_mult'] * w['apred'], minimum_red)
    if 'mprape' in aspects:
        w['mpred'] = max(params['rape_mult'] * w['mpred'], minimum_red)
    w['wis'] = max(w['wis'], (w['apred'] + w['mpred'] + w['apres'] + w['mpres'])
                   / float(wisdom_per_ap_mp_dodge_point(game_version)))
    # In 1.29 wisdom is itself the AP/MP defense stat.
    if 'wis_rape_floor' in tuning and ('aprape' in aspects or 'mprape' in aspects):
        w['wis'] = max(w['wis'], tuning['wis_rape_floor'] * b)
    
    if 'dam' in aspects:
        w['dam'] = max(w['dam'], params['dam_box_floor'] * b)

    w['heals'] = pfb(race, elements, 'heals_importance', 'float_avg') * params['heals_mult'] * b
    if 'heal' in aspects:
        heal_box, heal_share = params['heal_box']
        w['heals'] = heal_box * b + w['heals'] * heal_share
        int_per_heals_factor = params['int_per_heals'] # TODO: Depend on class
        w['int'] = max(w['int'], w['heals'] / int_per_heals_factor)

    if pfb(race, elements, 'traps_are_important'):
        trapdam_box, trapdam_base = params['trapdam']
        trapdamper_box, trapdamper_base = params['trapdamper']
        if 'trap' in aspects:
            w['trapdam'] = trapdam_box * b
            w['trapdamper'] = trapdamper_box * b
        else:
            w['trapdam'] = trapdam_base * b
            w['trapdamper'] = trapdamper_base * b

    pp_box, pp_base, pp_pvp = params['pp']
    w['pp'] = pp_box * b if 'pp' in aspects else pp_base * b if 'pvp' not in aspects else pp_pvp
    _prospecting_floor(w, tuning)

    init_duel, init_pvp, init_base = params['init']
    w['init'] = (init_duel * b if 'duel' in aspects else
                 init_pvp * b if 'pvp' in aspects else init_base * b)
    w['init'] *= tuning.get('init_mult', 1)

    if 'pods' in aspects:
        w['pod'] = params['pods_box'] * b
        if tuning.get('pods_from_str', True):
            w['str'] = max(w['str'], w['pod'] / 5.0)

    pshdam_box, pshdam_base = params['pshdam']
    if 'pushback' in aspects:
        w['pshdam'] = pshdam_box * b
    else:
        w['pshdam'] = pfb(race, elements, 'pshdam_importance', 'float_avg') * pshdam_base * b

    summons_important, summons_minor = params['summon']
    if pfb(race, elements, 'summons_are_important'):
        w['summon'] = summons_important[0] * b if 'summon' in aspects else summons_important[1] * b
    else:
        w['summon'] = summons_minor[0] * b if 'summon' in aspects else summons_minor[1] * b

    w['pshres'] = params['pshres'] * b
    crires_pvp, crires_base = params['crires']
    w['crires'] = crires_pvp * res_w if 'pvp' in aspects else crires_base * res_w

    # Retro has "vs players" resistances, gone from Dofus 3.
    if 'pvp' in aspects or 'duel' in aspects:
        for elem, suffix in product(DAMAGE_TYPES, ['', 'per']):
            w['pvp%sres%s' % (elem, suffix)] = w['%sres%s' % (elem, suffix)]


    # Crits
    if 'crit' in aspects:
        w['ch'] = params['ch']['crit'] * b
        w['cridam'] = (params['crit_box_cridam'] * w['dam']
                       * pfb(race, elements, 'cridam', 'float_avg'))
    elif 'noncrit' in aspects:
        w['ch'] = params['ch']['noncrit'] * b
        w['cridam'] = 0
    else:
        w['ch'] = params['ch']['plain'] * b
        w['cridam'] = w['dam'] * pfb(race, elements, 'cridam', 'float_avg')

    marginal_final_damage_effect = _lerp(*params['final_damage_effect'], level_pct)
    marginal_final_damage_w = w['pow'] * marginal_final_damage_effect
    meleeness = pfb(race, elements, 'meleeness', 'float_avg')

    # Melee vs ranged % final damage
    chance_of_melee_atk_for_cras, chance_of_melee_atk_for_sacs = params['melee_attack_share']
    chance_of_melee_atk = _lerp(chance_of_melee_atk_for_cras,
                                chance_of_melee_atk_for_sacs,
                                meleeness)
    w['permedam'] = chance_of_melee_atk * marginal_final_damage_w
    w['perrandam'] = (1.0 - chance_of_melee_atk) * marginal_final_damage_w
    
    # Weapon vs spell % final damage
    chance_of_weapon = _lerp(*params['weapon_share'], level_pct)
    w['perweadam'] = chance_of_weapon * marginal_final_damage_w
    w['perspedam'] = (1.0 - chance_of_weapon) * marginal_final_damage_w

    # Melee vs ranged % final damage taken
    chance_of_melee_def_for_cras, chance_of_melee_def_for_sacs = params['melee_defense_share']
    chance_of_melee_def = _lerp(chance_of_melee_def_for_cras,
                                chance_of_melee_def_for_sacs,
                                meleeness)
    final_res_mult = params['final_res_mult']
    w['respermee'] = chance_of_melee_def * resper_w * final_res_mult
    w['resperran'] = (1.0 - chance_of_melee_def) * resper_w * final_res_mult
    
    w['meleeness'] = meleeness

    w['resperwea'] = chance_of_melee_def * resper_w * final_res_mult

    if table:
        tabled = dict(w)
        try:
            written = apply_weight_table(tabled, char, aspects, attack_factor * b, tuning)
        except Exception:
            logger.exception('unreadable weight table cell for %s: the engine weighs it', race)
            written = []
        else:
            w.update(tabled)
        _characteristic_floors(w, tuning, written)

    mule = mule_stats(aspects)
    if mule:
        _mule_weights(w, mule, game_version)

    # Zeroed, not removed: the tuning page expects every key
    for zero_key in tuning.get('zero_stats', ()):
        if zero_key in w:
            w[zero_key] = 0

    # Discretize w
    for k in w:
        w[k] = int(round(w[k]))
        
    # Set result in char
    if apply:
        char.stats_weight = pickle.dumps(w)
    else:
        return w

def _lerp(a, b, t):
    return a * (1.0 - t) + b * t

def _share_at(level, points):
    """The share at `level`: a straight line between the (level, share) points around it, flat past both ends."""
    for (low, first), (high, last) in zip(points, points[1:]):
        if level <= high:
            return _lerp(first, last, max(0.0, (level - low) / float(high - low)))
    return points[-1][1]

def _apply_aspects(char, aspects, set_minimums):
    if set_minimums:
        _set_minimums(char, aspects)
    _set_weights(char, aspects)
    
def reapply_weights(char):
    _set_weights(char, get_char_aspects(char))
   
def get_elements(aspects):
    elements = []
    if 'omni' in aspects:
        elements.extend(MAIN_STATS)
    else:
        for el in MAIN_STATS:
            if el in aspects:
                elements.append(el)
    return elements

def get_char_aspects(char):
    return read_char_blob(char.aspects, set(), 'aspects', char)
    
def set_char_aspects(char, aspects, reset, set_minimums=True):
    char.aspects = pickle.dumps(aspects)
    if reset:
        _apply_aspects(char, aspects, set_minimums)
    char.char_build = _generate_build_line(aspects)
    char.save()

def char_has_aspect(char, aspect):
    return aspect in get_char_aspects(char)

def _generate_build_line(aspects):
    sections = [[] for _ in range(3)]
    for aspect in aspects:
        if aspect in MAIN_STATS:
            sections[0].append(aspect)
        elif aspect in ['crit', 'noncrit']:
            sections[1].append(aspect)
        elif aspect != 'omni':
            sections[2].append(aspect)

    if 'omni' in aspects:
        sections[0] = ['omni']

    sections = list(filter(bool, sections))
    for section in sections:
        section.sort(key=lambda x: ALL_ASPECTS_LIST.index(x))
        
    return ' '.join(['/'.join([ASPECT_TO_SHORT_NAME[a] for a in section])
        for section in sections])
