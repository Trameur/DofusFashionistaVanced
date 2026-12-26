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

"""Wakfu equipment slot rules."""

# Character sheet order comes from equipmentItemTypes.json.
SLOTS = (
    'HEAD',
    'NECK',
    'CHEST',
    'SHOULDERS',
    'BACK',
    'BELT',
    'LEGS',
    'LEFT_HAND',
    'RIGHT_HAND',
    'FIRST_WEAPON',
    'SECOND_WEAPON',
    'ACCESSORY',
)

# doubleBonusPosition uses the ordinals of client enum fnQ.
EQUIPMENT_POSITION_IDS = {
    0: 'HEAD',
    1: 'HAIR',
    2: 'FACE',
    3: 'SHOULDERS',
    4: 'NECK',
    5: 'CHEST',
    6: 'ARMS',
    7: 'LEFT_HAND',
    8: 'RIGHT_HAND',
    9: 'SKIRT',
    10: 'BELT',
    11: 'TROUSERS',
    12: 'LEGS',
    13: 'BACK',
    14: 'WING',
    15: 'FIRST_WEAPON',
    16: 'SECOND_WEAPON',
    17: 'ACCESSORY',
    18: 'BAG_1',
    19: 'BAG_2',
    20: 'BAG_3',
    21: 'BAG_4',
    22: 'PET',
    23: 'COSTUME',
    24: 'MOUNT',
}

COMPANION_SLOTS = ('PET', 'MOUNT')
SOLVED_SLOTS = SLOTS + COMPANION_SLOTS

# The costume applies a state and gives no characteristic
NOT_GEAR = ('COSTUME',)

# Two-handed types list it in equipmentDisabledPositions
BLOCKED_BY_TWO_HANDED = 'SECOND_WEAPON'

# The item_flags value of an item that empties the off hand
TWO_HANDED_FLAG = 'two_handed'

# The limit is one item per exclusive property. Rarity alone does not set the limit.
EXCLUSIVE_PROPERTIES = {
    8: 'relic',
    12: 'epic',
}

# Tier 0 marks legacy equipment.
RARITIES = {
    0: 'legacy',
    1: 'unusual',
    2: 'rare',
    3: 'mythical',
    4: 'legendary',
    5: 'relic',
    6: 'souvenir',
    7: 'epic',
}

LEGACY_RARITY = 0


def blocks_the_off_hand(disabled_positions):
    return BLOCKED_BY_TWO_HANDED in (disabled_positions or ())


def exclusivity_of(properties):
    """Return 'relic', 'epic' or None for the item's property list."""
    for number, group in EXCLUSIVE_PROPERTIES.items():
        if number in (properties or ()):
            return group
    return None
