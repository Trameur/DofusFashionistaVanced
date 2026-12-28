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
import pickle
from chardata.char_blobs import read_char_blob
from chardata.dracorune_locks import drop_changed_locks, record_lock
from chardata import piece_additions

from fashionistapulp.game_versions import get_game_version
from fashionistapulp.structure import (fits_the_class, fits_the_level,
                                       fits_the_wearer, get_structure)

logger = logging.getLogger(__name__)


# Forbidden by default on every version
# Versions reuse ankama ids for other items: only ids that are the same item everywhere
DEFAULT_EXCLUSION_ANKAMA_IDS = [
    9031,   # Gore Master's Ring (Gms Only)
    9202,   # Gore Master's Other Ring (Retro)
    6894,   # Ultra-powerful Combat Bow Meow (GM)
    6895,   # Small Combat Bow Meow (GM)
    7913,   # Animagi (GM)
    7920,   # Tournament Wand (GM)
    8511,   # Overpowered Uberleet Dark Crossbow of the Shadows (GM)
    2155,   # Jiva Necklace
    18853,  # Fiery Tongue Sword
    8575,   # First Blood Staff
    8854,   # Crack Sparrow's Own Withered Hat
    2154,   # De Sendar's Ring
    27645,  # Basic Broom
    27268,  # Khardboard Goultard
    27282,  # Khardboard Gobball Headgear
    27267,  # Khardboard Dazzling Cloak
    27265,  # Khardboard Celestial Brooch
    27284,  # Khardboard Gelano
    27278,  # Khardboard Getas
    27266,  # Khardboard Moowolf Belt
    27280,  # Khardboard Bowisse's Shield
    6713,   # Lordsoth Daggers
    13063,  # Split Splinter Sprinter
    8422,   # [wip] (Touch work-in-progress placeholder)
    12596,  # [!] WIP (Touch work-in-progress placeholder)
    31812,  # Anneau de Ghaston (beta dev item)
    34569,  # [!] Test Masquer effet (beta test item)
    16340,  # Abuselet (forgemagie fodder, cannot be equipped)
    16341,  # Bendant (forgemagie fodder)
]

# Forbidden by default for one version only
DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION = {
    # No source left: no drop, no recipe, no quest or achievement
    'dofus3': [
        # GM-only items
        7913,    # Animagi (GM)
        9031,    # Gore Master's Ring (Gms Only)
        # personal one-off gifts to a single player
        2154,    # De Sendar's Ring
        2155,    # Jiva Necklace
        2156,    # Sword of Justice
        # Dofus 2.0 Collector box codes
        10685,   # Haks Or Mask
        10686,   # Haks Or Cloak
        10687,   # Haks Or Ring
        10688,   # Haks Or Belt
        # manga/convention promo prizes
        16343,   # Paintbrush
        # Ankama Lottery rewards
        8941,    # Ecaflip Paw
        8956,    # Ecaflip Paw 2
        8957,    # Ecaflip Paw 3
        8958,    # Ecaflip Paw 4
        8959,    # Ecaflip Paw 5
        8960,    # Ecaflip Paw 6
        8961,    # Ecaflip Paw 7
        8962,    # Ecaflip Paw 8
        8963,    # Ecaflip Paw 9
        8964,    # Ecaflip Paw 10
        8965,    # Ecaflip Paw 11
        8966,    # Perfect Ecaflip Paw
        10054,   # Vampyre Ring
        10055,   # Vampyre Amulet
        10056,   # Vampyre Belt
        10058,   # Vampyre Cape
        10061,   # Vampyre Boots
        10102,   # Vampyre Mask
        11855,   # Stroud's Boots
        12465,   # Brown Varnished Shoes
        12466,   # Boracelet
        # rewards of removed tutorial/Incarnam quests
        6773,    # Tude Amulet
        10784,   # Intrepid Amulet
        10785,   # Intrepid Ring
        10794,   # Intrepid Boots
        10799,   # Intrepid Belt
        10800,   # Intrepid Cloak
        10801,   # Intrepid Hat
        12661,   # Handbag
        # one-off Temporis VII server rewards
        27267,   # Khardboard Dazzling Cloak
        27268,   # Khardboard Goultard
        27280,   # Khardboard Bowisse's Shield
        27282,   # Khardboard Gobball Headgear
        # one-off past contests and events
        1505,    # Flute
        8338,    # Kwismas Sword
        8627,    # Sarr Ys's Flute
        10158,   # Trophy Dark Vlad Shield
        10159,   # Trophy Moon Shield
        10160,   # Trophy Soft Oak Shield
        10161,   # Trophy Dragon Pig Shield
        10162,   # Trophy Minotoror Shield
        10163,   # Trophy Kimbo Shield
        10164,   # Trophy Wa Wabbit Shield
        10165,   # Trophy Koolich Shield
        10166,   # Trophy Sphincter Cell Shield
        10167,   # Trophy Bworker Shield
        11811,   # Prespic Skin Boots
        17456,   # Piney Shoes
        17457,   # Kwismas Ring
        21506,   # Plushy-Ball: Drheller
        21507,   # Plushy-Ball: Gobball
        21508,   # Plushy-Ball: Tofu
        21509,   # Plushy-Ball: Bow Meow
        21510,   # Plushy-Ball: Minikron
        # removed content leftovers (old quests, Frigost exchanges, migrations)
        1628,    # Fire Artefact
        1629,    # Earth Artefact
        1630,    # Air Artefact
        1631,    # Water Artefact
        1632,    # Light Artefact
        1633,    # Life Artefact
        6661,    # Fishing Rod for Quaquack
        6793,    # Tea Ring
        6800,    # Basic Cloak
        6840,    # Yanguru Sword
        6863,    # Astrub Mercenary Helmet
        6886,    # Astrub Mercenary Cloak
        7097,    # Training Shield
        11603,   # Tatty Bim Bonnet
        11610,   # Badly-made Kanigloo Loincloth
        11617,   # Worn-out Indigenous Boots
        11733,   # Clogged-up Turbine Belt
        11748,   # Thanos's Chewed-Up Staff
        # no source left in the live data
        677,     # Pirate Cloak
        856,     # Little Frog
        6713,    # Lordsoth Daggers
        8575,    # First Blood Staff
        8854,    # Crack Sparrow's Own Withered Hat
        13063,   # Split Splinter Sprinter
    ],
    # Same as dofus3
    'beta': [
        7913, 9031, 2154, 2155, 2156, 10685, 10686, 10687, 10688, 16343, 8941, 8956, 8957, 8958, 8959, 8960, 8961, 8962, 8963, 8964, 8965, 8966, 10054, 10055, 10056, 10058, 10061, 10102, 11855, 12465, 12466, 6773, 10784, 10785, 10794, 10799, 10800, 10801, 12661, 27267, 27268, 27280, 27282, 1505, 8338, 8627, 10158, 10159, 10160, 10161, 10162, 10163, 10164, 10165, 10166, 10167, 11811, 17456, 17457, 21506, 21507, 21508, 21509, 21510, 1628, 1629, 1630, 1631, 1632, 1633, 6661, 6793, 6800, 6840, 6863, 6886, 7097, 11603, 11610, 11617, 11733, 11748, 677, 856, 6713, 8575, 8854, 13063
    ],
    'dofus2': [],
    'touch': [
        # Quest and shop rewards have no drop or recipe either: check each id
        10076,  # Unique Hispanian Shield, not in the Touch encyclopedia
        12615,  # Escudo Epico, Spanish event, PC only
        21593,  # [!] Unshakeable test shield
        17304,  # Beakler, no Touch source
        9566,   # Raydi Shield, PC pack
        13158,  # Thousand Shield, Italian contest prize, PC
        # Ankama Lottery rewards
        8941,    # Ecaflip Paw
        8956,    # Ecaflip Paw
        8957,    # Ecaflip Paw
        8958,    # Ecaflip Paw
        8959,    # Ecaflip Paw
        8960,    # Ecaflip Paw
        8961,    # Ecaflip Paw
        8962,    # Ecaflip Paw
        8963,    # Ecaflip Paw
        8964,    # Ecaflip Paw
        8965,    # Ecaflip Paw
        8966,    # Perfect Ecaflip Paw
        10054,   # Vampyre Ring
        10055,   # Vampyre Amulet
        10056,   # Vampyre Belt
        10058,   # Vampyre Cape
        10061,   # Vampyre Boots
        10102,   # Vampyre Mask
        11855,   # Stroud's Boots
        12465,   # Brown Varnished Shoes
        12466,   # Boracelet
        # GM-only items
        7913,    # Animagi (GM)
        # PC-only events and removed content
        677,     # Pirate Cloak
        1628,    # Fire Artefact
        1629,    # Earth Artefact
        1630,    # Air Artefact
        1631,    # Water Artefact
        1632,    # Light Artefact
        1633,    # Life Artefact
        6713,    # Lordsoth Daggers
        6793,    # Tea Ring
        6800,    # Basic Cloak
        6886,    # Astrub Mercenary Cloak
        8338,    # Kwismas Sword
        8575,    # First Blood Staff
        8627,    # Sarr Ys's Flute
        11603,   # Tatty Bim Bonnet
        11610,   # Badly-made Kanigloo Loincloth
        11617,   # Worn-out Indigenous Boots
        11733,   # Clogged-up Turbine Belt
        11748,   # Thanos's Chewed-Up Staff
        11811,   # Prespic Skin Boots
        13063,   # Split Splinter Sprinter
        # Dofus 2.0 Collector box codes, PC only
        10687,   # Haks Or Ring
        10688,   # Haks Or Belt
        # PC tutorial quest rewards
        6773,    # Tude Amulet
        12661,   # Handbag
        # Ankama Lottery / PC promo set pieces
        9921,    # Slamdance Bracelet
        9922,    # Slamdance Belt
        9923,    # Slamdance Shoes
        9928,    # Siks Wonn Ein Boots
        9929,    # Siks Wonn Ein Belt
        9943,    # Pair o'Shuplins
        9944,    # The Chavate
        10155,   # Amlugo
        10156,   # Slugo
        10157,   # Belugo
        10168,   # Chisp Boots
        10171,   # Chisp Fingerless Gloves
        10180,   # The Esteban
        10181,   # Solaris Ring
        10189,   # Oxo Ring
        10190,   # Oxo Boots
        10191,   # Oxo Belt
        10557,   # Real Gobbly Glove
        # Magik Riktus incarnation weapons, never sold on Touch
        10125,   # Bandit Archer Bow
        10126,   # Swashbuckling Bandit Sword
        10127,   # Wandering Bandit Staff
        10133,   # Bandit Sorcerer's Wand
        # PC magazine/collector promo items
        9927,    # Bedazzling Boots
        # PC-only content
        9925,    # Bedazzling Fist
        9942,    # Ring of Death
        10186,   # Noke's Necklace
        # Shushumi / Great Emporium ogrine-shop weapons, never sold on Touch
        9711,    # Dagg' Hers
        9712,    # Dagg' Heirs
        9713,    # Dagger Nica
        9716,    # Dagger Khin
        9717,    # Dagger Rilla
        9724,    # Shovel Kroh
        9725,    # Shovel Hem
        9726,    # Shovel Vett
        9727,    # Shovel Ington
        9728,    # Shovel Conquistador
        9729,    # Hammer Maid
        9730,    # Hammer Rhor
        9731,    # Hammer Rigoround
        9735,    # Hammer Udeet
        9736,    # Hammer Leen
        9739,    # Bow Leeng
        9741,    # Mam Bow
        9742,    # Bow Ndjoor
        9743,    # Bow Nuss
        9744,    # Bow Gotta
        9745,    # Wand Erboy
        9746,    # Wand Enonly
        9747,    # Wand Rogenus
        9748,    # Wand Rohid
        9749,    # Wand Herfool
        9750,    # Tex Axe
        9751,    # Axe Enroziz
        9752,    # Axe Ident
        9753,    # Axe Hellerate
        9754,    # Axe Vegax
        9755,    # Staff Renzi
        9756,    # Staff Ro
        9757,    # Staff Ternoon
        9758,    # Staff Amished
        9759,    # Staff Igraf
        10172,   # Slugly Amulet
        10173,   # Slugly Boots
        10558,   # Lamechester United Glove
        # Ankama Lottery / Dofus Mag token prizes, PC-only
        2521,    # Megaboots
        2523,    # Megabelt
        8676,    # Wicked Sword
        8701,    # Nicked Sword
        9190,    # Cra's Burnt Headgear
        9191,    # Pym's Blade
        9402,    # Beezers
        9408,    # Lousy Ring
        9409,    # Lardine Belt
        9412,    # Eastern Wood Belt
        9413,    # Eastern Wood Boots
        9416,    # Zest Ring
        9452,    # Crystalline Ring
        9453,    # Crystalline Belt
        9454,    # Bobblamulet
        9455,    # Bobblering
        9662,    # Slait Ring
        9667,    # Slait Boots
        10559,   # Toot's Belt
        10560,   # Monty's Belt
        10561,   # Real Gobbly Boots
        # GM / staff-only items
        7753,    # Furnace Wand
        7920,    # Tournament Wand (GM)
        # Great Emporium ogrine-shop / Shushumi weapons, never on Touch
        9192,    # Fasstroid Belt
        9193,    # Tartamulet
        9198,    # Beanie Ring
        9199,    # Beanie Boots
        9655,    # Alowa Sandals
        9656,    # Slump Rollers
        9658,    # Alowa Amulet
        9659,    # Slump Necklace
        9706,    # Sword Inary
        9707,    # Nutyprofe Sword
        9708,    # Ascen Sword
        9709,    # Sword Onik
        9710,    # Sword Idd
        10562,   # Lamechester United Boots
        # PC magazine/subscription promo items
        9575,    # Black Wab Belt
        9576,    # Black Wab Boots
        # PC tournament ceremonial rewards
        8067,    # Champion Boots
        8070,    # Champion Belt
        # deprecated pre-revamp set shells
        7887,    # Worn Koolich Headgear
        7888,    # Worn Koolich Bag
        7889,    # Worn Koolich Boots
        7890,    # Worn Koolich Staff
        # deprecated trade-in placeholder shells (level 1, no stats)
        8645,    # Cape Ytal
        8646,    # Cape Anama
        8647,    # Cape Wuera
        8648,    # Cape Hulco
        8649,    # Cape Adossia
        8650,    # Cape Hernaum
        8651,    # Bloody Belt
        8652,    # Belt Sterous
        8653,    # Clinkin Belt
        8654,    # Sleepless Belt
        8655,    # Blub Belt
        8656,    # Belt Atio
        8657,    # Strap Pado
        8658,    # Diezzle Belt
        8659,    # Sticky Strap
        8660,    # Targ Belt
        8661,    # Girdle Belt
        8662,    # Belt Urgid
        8663,    # Boot-a-Hoop
        8664,    # Sleephairs
        8665,    # Boots Hox
        8666,    # Shal'Hal Boots
        8667,    # Antibooties
        8668,    # Boots Hanik
        8669,    # Nailed Thongs
        8670,    # Wawka Boots
        8713,    # Geta Bernacle
        8714,    # Honoh Ring
        8715,    # Blaber Ring
        8716,    # Lion Ring
        8717,    # Ring Bellious
        8718,    # Memo Ring
        8719,    # Rememb Ring
        8720,    # Chee Ring
        8721,    # Ear Ring
        8722,    # Elkebi Ring
        8723,    # Subma Ring
        8724,    # Hai Ring
        8725,    # Ring Neinwonwon
        8726,    # Crusuede Shoes
        8727,    # Relief Boots
        8728,    # Veggie Boots
        # Revamp tokens, meant to be traded in
        12385,   # Hoodwink Headgear
        12386,   # Arpone Mask
        12387,   # Hanging Cloak
        12388,   # Bangin' Cloak
        12389,   # Doc Post-Martems
        12390,   # Notts O'Clever Clogs
        12391,   # Glisserin Belt
        12392,   # Retchual Rope
        12393,   # Enig Mittens
        12394,   # Mithik Bracelet
        13261,   # Diving Bell End
        13262,   # Tanked Backpack
        13263,   # Roboots
        13264,   # Buoy's Belt
        13265,   # Pressure Ring
        14053,   # Flawed Cap
        14054,   # Flawed Ring
        14056,   # Flawed Boots
        # Boufbowl match rings, only lent during a match
        19961,   # [!] Bague de Boufbowl (Attaquant Bleu)
        19963,   # [!] Bague de Boufbowl (Attaquant Rouge)
        19965,   # [!] Bague de Boufbowl (Defenseur Bleu)
        19967,   # [!] Bague de Boufbowl (Defenseur Rouge)
        19995,   # [!] Samy Bague de Boufbowl (test)
        # Boufbowl match rings, no real stats
        18815,   # Gobbowl Ring
        19957,   # Gobbowl Ring (Blue Captain)
        19959,   # Gobbowl Ring (Red Captain)
        # Hispanic set, PC Goultarminator prize
        12616,   # Caschoygan
        12617,   # Cuarzomyr Masinko
        # Kwismas hats of a past year
        15823,   # Kwismas 648 Treetop
        16888,   # Kwismas 649 Treetop
        # [FM] marks Ankama's smithmagic workbench items
        18555,   # [FM] Capistil
        18557,   # [FM] Plantamulet
        18559,   # [FM] Cuttings
    ],
    'retro': [
        7043,   # Ice Dofus (a Dofus 2 item, not in 1.29)
        8697,   # Olol² Dofus
        13171,  # Nolifishield (Grobe dungeon key shield)
        11761,  # Le Divhugalch (unobtainable joke staff)
        11745,  # Epee Clipse (GM sword)
        7810,   # Ebony and Ivory Dragoturkey (tester mount, 1000 prospecting)
        20361,  # Zabelle Arms (unfinished cloak, no stat)
        8896,   # Game-Masters Ring (no stat, no source, absent from the French file)
    ],
    # Legacy rarity, out of the game's loot; checked against the data by
    # tests_the_wakfu_legacy_list_matches_the_data
    'wakfu': [
        5666, 5945, 6582, 9254, 9352, 9354, 9355, 9500, 9506, 9554, 9555, 9556,
        9628, 9942, 10037, 10273, 10287, 10291, 10562, 10563, 10564, 10566, 10572, 10574,
        10575, 10576, 10577, 10579, 10580, 10581, 10584, 10604, 10661, 10665, 10816, 10817,
        11030, 11281, 11282, 11283, 11284, 11393, 11398, 11407, 11408, 11425, 11576, 11875,
        12044, 12045, 12046, 12049, 12129, 12178, 12183, 12184, 12185, 12186, 12187, 12188,
        12189, 12190, 12191, 12192, 12193, 12194, 12195, 12196, 12197, 12477, 12568, 12576,
        12581, 12683, 12836, 13446, 13576, 13582, 13658, 13946, 13970, 14039, 14040, 14041,
        14042, 14043, 14044, 14045, 14046, 14047, 14648, 14842, 14851, 14859, 14860, 14861,
        14862, 14872, 14873, 14874, 14875, 14878, 14879, 14880, 14881, 14882, 14883, 14884,
        14888, 14889, 15015, 15017, 15019, 15020, 15021, 15022, 15023, 15024, 15025, 15026,
        15027, 15029, 15030, 15031, 15033, 15035, 15036, 15037, 15038, 15040, 15103, 15104,
        15284, 15285, 15286, 15287, 15288, 15289, 15290, 15291, 15292, 15293, 15294, 15295,
        15296, 15297, 15298, 15299, 15366, 15472, 15498, 15621, 16708, 16736, 17037, 17488,
        17577, 17605, 17753, 18691, 18693, 18709, 18710, 18711, 18712, 18776, 19111, 19237,
        19266, 19274, 19275, 19276, 19277, 19580, 19581, 19582, 19583, 19585, 20047, 20048,
        20274, 20376, 20377, 20378, 20379, 20380, 20381, 20382, 20383, 20384, 20385, 20548,
        20741, 20742, 20743, 20744, 20790, 20791, 20916, 20917, 20918, 20919, 20929, 20930,
        20931, 20932, 20973, 20974, 20975, 20977, 21126, 21127, 21128, 21130, 21151, 21152,
        21153, 21154, 21208, 21209, 21212, 21213, 21228, 21229, 21230, 21232, 21527, 21528,
        21529, 21531, 21621, 21708, 21711, 21713, 21718, 21785, 21792, 21800, 21807, 21873,
        21886, 21890, 21903, 22088, 22089, 22090, 22091, 22092, 22093, 22094, 22095, 22096,
        22097, 22098, 22099, 22100, 22101, 22102, 22103, 22172, 22175, 22178, 22183, 22209,
        22212, 22215, 22220, 22250, 22253, 22256, 22261, 22284, 22287, 22290, 22295, 22367,
        22370, 22373, 22378, 22398, 22401, 22404, 22409, 22595, 22598, 22601, 22606, 22633,
        22636, 22641, 22644, 22666, 22669, 22674, 22679, 22703, 22706, 22709, 22714, 22739,
        22742, 22745, 22749, 22809, 22812, 22815, 22820, 22846, 22849, 22852, 22857, 22882,
        22885, 22888, 22895, 22921, 22924, 22927, 22932, 22999, 23003, 23006, 23009, 23040,
        23043, 23046, 23051, 23078, 23081, 23084, 23089, 23114, 23117, 23120, 23125, 23235,
        23237, 23239, 23242, 23245, 23247, 23249, 23252, 23268, 23270, 23272, 23275, 23291,
        23293, 23295, 23298, 23307, 23309, 23311, 23314, 23337, 23339, 23341, 23344, 23355,
        23357, 23359, 23362, 23374, 23376, 23378, 23381, 23393, 23395, 23397, 23400, 23412,
        23414, 23416, 23419, 23452, 23453, 23463, 23465, 23468, 23482, 23484, 23486, 23489,
        23500, 23502, 23504, 23507, 23521, 23523, 23525, 23528, 23540, 23542, 23544, 23547,
        23558, 23560, 23562, 23565, 23613, 23619, 23621, 23623, 23626, 23639, 23641, 23644,
        23654, 23655, 23656, 23657, 23658, 23659, 23661, 23662, 23663, 23664, 23665, 23666,
        23667, 23668, 23670, 23671, 23672, 23674, 23675, 23774, 23776, 23778, 23886, 23887,
        23888, 23889, 23890, 23891, 23892, 23893, 23894, 23895, 23896, 23897, 23898, 23899,
        23900, 23901, 23902, 23903, 24031, 24157, 24158, 24159, 24160, 24162, 24163, 24259,
        24260, 24261, 24262, 24263, 24264, 24855, 24860, 25052, 25136, 25139, 25142, 25147,
        25249, 25252, 25255, 25260, 25291, 25294, 25297, 25302, 25333, 25336, 25339, 25344,
        25375, 25378, 25381, 25386, 25417, 25420, 25423, 25428, 25459, 25462, 25465, 25470,
        25501, 25504, 25507, 25512, 25539, 25542, 25545, 25550, 25603, 25607, 25611, 25618,
        25669, 25673, 25677, 25684, 25735, 25739, 25743, 25750, 25811, 25815, 25819, 25826,
        25877, 25885, 25943, 25947, 25951, 25958, 26009, 26013, 26017, 26024, 26516, 26519,
        26522, 26527, 26613, 26617, 26621, 26628, 26757, 26761, 26765, 26772, 26823, 26827,
        26831, 26838, 26884, 26894, 26898, 26902, 26909, 26963, 26967, 26971, 26978, 27451,
        27455, 27459, 27466, 27895, 27896, 27897, 27898, 27899, 28368, 28369, 28370, 28371,
        32720, 32721,
    ],
}
DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION['touchbeta'] = DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION['touch']
DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION['retrobeta'] = DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION['retro']

def default_exclusion_ankama_ids(game_version):
    """Ankama ids forbidden when a build is created; the all-version list is for Dofus only."""
    shared = DEFAULT_EXCLUSION_ANKAMA_IDS if get_game_version(game_version).dofus else []
    return shared + DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION.get(game_version, [])


def get_default_exclusions(char):
    s = get_structure()
    ankama_ids = default_exclusion_ankama_ids(s.game_version)
    item_ids = []
    for ankama_id in ankama_ids:
        item = s.get_item_by_ankama_id(ankama_id)
        # Some ids are in both lists: store them once
        if item is not None and item.id not in item_ids:
            item_ids.append(item.id)
    return item_ids

def set_exclusions_list_and_check_inclusions(char, excluded_items):
    assert type(excluded_items) == list
    for item in excluded_items:
        assert type(item) == int
    _remove_inclusions_by_id(char, excluded_items)
    _save_exclusion_list(char, excluded_items)

def _as_item_id(value):
    """Posted slot value as an item id, '' if not a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return ''

def the_build_can_wear(char, item, beside=()):
    """Whether the build's class, level, sex and name can wear the piece, next to the pieces in beside."""
    level = getattr(char, 'level', None)
    return (fits_the_class(item, getattr(char, 'char_class', None))
            and (level is None or fits_the_level(item, level))
            and fits_the_wearer(item, getattr(char, 'gender', None) or 0,
                                getattr(char, 'char_name', None) or '')
            and not set(beside).intersection(getattr(item, 'not_worn_with', ())))

def repeats_ring(char, slot, item_id, locks):
    if slot not in ('ring1', 'ring2') or not item_id:
        return False
    other = locks.get('ring2' if slot == 'ring1' else 'ring1')
    structure = _structure_of(char)
    if not other or item_id not in _every_row_of(structure, [other]):
        return False
    item = structure.get_item_by_id(item_id) if structure else None
    return (not get_game_version(char.game_version).rings_can_double
            or getattr(item, 'set', None) is not None)

def _without_new_locks_it_cannot_wear(char, included):
    """The posted locks, less the new ones the build cannot wear. A stored lock stays."""
    structure = _structure_of(char)
    if structure is None:
        return included
    stored = get_inclusions_dict(char)
    if not isinstance(stored, dict):
        stored = {}
    kept = {slot: item_id for slot, item_id in included.items()
            if item_id == '' or stored.get(slot) == item_id}
    for slot, item_id in included.items():
        if slot in kept:
            continue
        if repeats_ring(char, slot, item_id, kept):
            kept[slot] = stored.get(slot, '')
            continue
        item = structure.get_item_by_id(item_id)
        beside = {other for other in kept.values() if other != ''}
        wearable = item is not None and the_build_can_wear(char, item, beside)
        kept[slot] = item_id if wearable else ''
    return {slot: kept[slot] for slot in included}

def set_inclusions_dict_and_check_exclusions(char, inclusions_dict):
    included = _without_new_locks_it_cannot_wear(
        char, {slot: _as_item_id(value)
               for slot, value in inclusions_dict.items()})
    remove_items_from_exclusions(char, [item_id for item_id
                                        in included.values() if item_id != ''])
    before = get_inclusions_dict(char)
    _save_inclusion_dict(char, included)
    for slot, item_id in get_inclusions_dict(char).items():
        if item_id and before.get(slot) != item_id:
            record_lock(char, slot, item_id)
            piece_additions.record_lock(char, slot, item_id)

def get_all_inclusions_en_names(char):
    item_dict = get_inclusions_dict(char)
    return {key: _item_id_to_local_or_name(value, 'en')
            for key, value in list(item_dict.items())}

def _structure_of(char):
    try:
        return get_structure(getattr(char, 'game_version', None) or None)
    except Exception:
        return None


def get_inclusions_dict(char):
    inclusions = read_char_blob(char.inclusions, {}, 'inclusions', char)
    structure = _structure_of(char)
    if structure is None or not isinstance(inclusions, dict):
        return inclusions
    return {slot: structure.current_item_id(value)
            for slot, value in inclusions.items()}

def set_exclusions_list_by_name(char, excluded_items):
    s = get_structure()

    items = []
    for item_name in excluded_items:
        item = s.get_item_by_name(item_name)
        if item is None:
            result = s.get_or_item_by_name(item_name)
            if result:
                item = result[0]
            else:
                logger.warning('Item %s does not exist and cannot be excluded', item_name)

        if item is not None:
            item_id = item.id
            items.append(item_id)
        else:
            logger.warning('Item %s does not exist and cannot be excluded', item_name)
    set_exclusions_list_and_check_inclusions(char, items)
    
def remove_invalid_inclusions(char, level, char_class=None):
    """Unlocks what the level or the class cannot wear; {slot: the item unlocked}."""
    unlocked = {}
    structure = get_structure()
    inclusions = get_inclusions_dict(char)
    for item_type, equip in inclusions.items():
        if equip != '':
            item = structure.get_item_by_id(equip)
            if (item is None or not fits_the_level(item, level)
                    or (char_class is not None
                        and not fits_the_class(item, char_class))):
                inclusions[item_type] = ''
                if item is not None:
                    unlocked[item_type] = item

    _save_inclusion_dict(char, inclusions)
    return unlocked

def set_item_included(char, item_id, slot, included):
    """False when the build cannot wear the piece there, and nothing is locked."""
    inclusions = get_inclusions_dict(char)
    
    if included:
        if _as_item_id(item_id) == '':
            return False
        if inclusions.get(slot) != _as_item_id(item_id):
            if repeats_ring(char, slot, _as_item_id(item_id), inclusions):
                return False
            structure = _structure_of(char)
            item = (structure.get_item_by_id(_as_item_id(item_id))
                    if structure else None)
            beside = {other for other_slot, other in inclusions.items()
                      if other_slot != slot and other != ''}
            if item is not None and not the_build_can_wear(char, item, beside):
                return False
        inclusions[slot] = item_id
        set_excluded(char, item_id, False)
    else:
        rows = _every_row_of(_structure_of(char), [_as_item_id(item_id)])
        if inclusions.get(slot, '') in rows - {''}:
            inclusions[slot] = ''

    _save_inclusion_dict(char, inclusions)
    if included:
        record_lock(char, slot, _as_item_id(item_id))
        piece_additions.record_lock(char, slot, _as_item_id(item_id))
    return True

def get_all_exclusions_with_names(char, language):
    item_list = []
    for item_id in _get_all_exclusions(char):
        item = {'id':  item_id,
                'name': _item_id_to_local_or_name(int(item_id), language)}
        item_list.append(item)
    return item_list

def get_all_exclusions_ids(char):
    return _get_all_exclusions(char)

def get_every_excluded_row(char):
    """The ids the solver may not wear: the excluded items with every other row of the same piece."""
    return _every_row_of(_structure_of(char), _get_all_exclusions(char))

def get_all_exclusions_en_names(char):
    return [_item_id_to_local_or_name(int(item_id), 'en')
            for item_id in _get_all_exclusions(char)]

def set_excluded(char, item_id, forbidden):
    item_ids = [int(item_id)]
    if forbidden:
        add_items_to_exclusions(char, item_ids)
    else:
        remove_items_from_exclusions(char, item_ids)
   
def _item_id_to_local_or_name(item_id, language):
    structure = get_structure()
    item = structure.get_item_by_id(item_id)

    if item is None:
        # Legacy pickles can reference retired items
        for candidate in structure.get_items_by_or_id(item_id):
            if candidate is not None:
                item = candidate
                break

    if item is None:
        return f"Unknown item #{item_id}"

    localized_names = getattr(item, 'localized_names', {}) or {}
    if language in localized_names:
        return localized_names[language]

    if 'en' in localized_names:
        return localized_names['en']

    if localized_names:
        return next(iter(localized_names.values()))
    if getattr(item, 'name', None):
        return item.name

    return str(item_id)

def _every_row_of(structure, item_ids):
    """The ids with every other row of the same piece, as the solver forbids them."""
    rows = set(item_ids)
    if structure is None:
        return rows
    for item_id in item_ids:
        if not isinstance(item_id, int):
            continue
        rows.update(row.id for row in structure.get_items_by_or_id(item_id)
                    if row is not None)
        rows.update(structure.get_rows_of_the_same_item(item_id))
    return rows

def _save_inclusion_dict(char, inclusions):
    inclusions = {slot: int(value)
                  for slot, value in list(inclusions.items()) if value != ''}
    if inclusions and getattr(char, 'empty_slots', None):
        empty = get_empty_slots(char)
        if any(slot in inclusions for slot in empty):
            char.empty_slots = pickle.dumps([slot for slot in empty if slot not in inclusions])
    drop_changed_locks(char, inclusions)
    piece_additions.drop_changed_locks(char, inclusions)
    char.inclusions = pickle.dumps(inclusions)
    char.save()

def _remove_inclusions_by_id(char, item_ids):
    inclusions = get_inclusions_dict(char)

    unwanted = _every_row_of(_structure_of(char), item_ids)
    changed = False
    for slot in list(inclusions):
        if inclusions.get(slot, '') in unwanted:
            inclusions[slot] = ''
            changed = True
    
    if changed:
        _save_inclusion_dict(char, inclusions)

def _save_exclusion_list(char, excluded_items):
    char.exclusions = pickle.dumps(excluded_items)
    char.save()

def _get_all_exclusions(char):
    exclusions = read_char_blob(char.exclusions, [], 'exclusions', char)
    structure = _structure_of(char)
    if structure is None or not isinstance(exclusions, list):
        return exclusions
    # Dedupe translated ids only, keep the stored list as is
    stored, current = set(exclusions), []
    for item_id in exclusions:
        live_id = structure.current_item_id(item_id)
        if live_id != item_id:
            if live_id in stored:
                continue
            stored.add(live_id)
        current.append(live_id)
    return current

def add_items_to_exclusions(char, item_ids):
    exclusions = get_all_exclusions_ids(char)
    
    changed = False
    for item_id in item_ids:
        if item_id not in exclusions:
            exclusions.append(item_id)
            changed = True

    if changed:
        set_exclusions_list_and_check_inclusions(char, exclusions)

def remove_items_from_exclusions(char, item_ids):
    exclusions = get_all_exclusions_ids(char)

    # Old builds can hold an id twice, remove every copy
    unwanted = _every_row_of(_structure_of(char), item_ids)
    kept = [item_id for item_id in exclusions if item_id not in unwanted]
    changed = len(kept) != len(exclusions)
    exclusions = kept

    if changed:
        _save_exclusion_list(char, exclusions)

def get_empty_slots(char):
    return read_char_blob(char.empty_slots, [], 'empty_slots', char)

def set_empty_slot(char, slot, is_empty):
    empty = get_empty_slots(char)
    if is_empty:
        if slot not in empty:
            empty.append(slot)
    else:
        if slot in empty:
            empty.remove(slot)
    char.empty_slots = pickle.dumps(empty)
    if is_empty:
        inclusions = get_inclusions_dict(char)
        if slot in inclusions:
            del inclusions[slot]
            _save_inclusion_dict(char, inclusions)
            return
    char.save()

def get_stat_overrides(char):
    overrides = read_char_blob(char.stat_overrides, {}, 'stat_overrides', char)
    structure = _structure_of(char)
    if structure is None or not isinstance(overrides, dict):
        return overrides
    current, retired = {}, []
    for item_id, item_overrides in overrides.items():
        live_id = structure.current_item_id(item_id)
        if live_id == item_id:
            current[item_id] = item_overrides
        else:
            retired.append((live_id, item_overrides))
    # A roll saved under the live id is newer
    for live_id, item_overrides in retired:
        merged = dict(item_overrides)
        merged.update(current.get(live_id, {}))
        current[live_id] = merged
    return current

def set_item_stat_override(char, item_id, stat_id, value):
    overrides = get_stat_overrides(char)
    if item_id not in overrides:
        overrides[item_id] = {}
    overrides[item_id][stat_id] = value
    char.stat_overrides = pickle.dumps(overrides)
    char.save()

def remove_item_stat_override(char, item_id, stat_id):
    overrides = get_stat_overrides(char)
    if item_id in overrides:
        overrides[item_id].pop(stat_id, None)
        if not overrides[item_id]:
            del overrides[item_id]
    char.stat_overrides = pickle.dumps(overrides)
    char.save()

def set_stat_overrides(char, overrides):
    """Merge a whole {item_id: {stat_id: value}} map in one save."""
    fusion = get_stat_overrides(char)
    for item_id, per_item in overrides.items():
        fusion.setdefault(item_id, {}).update(per_item)
    char.stat_overrides = pickle.dumps(fusion)
    char.save()

def clear_item_stat_overrides(char, item_id):
    overrides = get_stat_overrides(char)
    overrides.pop(item_id, None)
    char.stat_overrides = pickle.dumps(overrides)
    char.save()
    