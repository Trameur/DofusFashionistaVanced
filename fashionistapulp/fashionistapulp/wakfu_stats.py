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

"""Wakfu equipment stats keyed by client characteristic name."""

# The four elements gear can buy, in the order Ankama uses to break ties.
ELEMENTS = ('FIRE', 'WATER', 'EARTH', 'AIR')

# No gear grants mastery or resistance for these spell elements.
DAMAGE_ELEMENTS_NO_GEAR_SELLS = ('LIGHT', 'NEUTRAL')

PRIMARY = 'primary'
MASTERY = 'mastery'
RESISTANCE = 'resistance'
SECONDARY = 'secondary'

WAKFU_STATS = {
    'AP': PRIMARY,
    'MP': PRIMARY,
    'WP': PRIMARY,
    'RANGE': PRIMARY,
    'HP': PRIMARY,

    # Generic mastery also labels lines that cover a fixed number of elements.
    'DMG_IN_PERCENT': MASTERY,
    'DMG_FIRE_PERCENT': MASTERY,
    'DMG_WATER_PERCENT': MASTERY,
    'DMG_EARTH_PERCENT': MASTERY,
    'DMG_AIR_PERCENT': MASTERY,
    'MELEE_DMG': MASTERY,
    'RANGED_DMG': MASTERY,
    'BERSERK_DMG': MASTERY,
    'CRITICAL_BONUS': MASTERY,
    'BACKSTAB_BONUS': MASTERY,
    'HEAL_IN_PERCENT': MASTERY,

    'RES_IN_PERCENT': RESISTANCE,
    'RES_FIRE_PERCENT': RESISTANCE,
    'RES_WATER_PERCENT': RESISTANCE,
    'RES_EARTH_PERCENT': RESISTANCE,
    'RES_AIR_PERCENT': RESISTANCE,
    'RES_BACKSTAB': RESISTANCE,
    'CRITICAL_RES': RESISTANCE,
    'ARMOR_GIVEN_PERCENT': RESISTANCE,
    'ARMOR_RECEIVED_PERCENT': RESISTANCE,

    'FEROCITY': SECONDARY,       # critical hit chance
    'BLOCK': SECONDARY,
    'DODGE': SECONDARY,
    'TACKLE': SECONDARY,         # lock
    'INIT': SECONDARY,
    'WILLPOWER': SECONDARY,      # force of will
    'WISDOM': SECONDARY,
    'PROSPECTION': SECONDARY,
    # These stats occur on older item revisions only.
    'CONTROL': SECONDARY,
}

NOT_ON_GEAR_TODAY = ('CONTROL',)

# Caps on base plus gear, out of combat only. Not in Ankama's data: they come
# from methodwakfu.com, credit them if they ever show on a page
OUT_OF_COMBAT_CAPS = {
    'AP': 16,
    'MP': 8,
    'WP': 20,
}

SPREAD_FAMILIES = {
    'dmg_in_percent': ('dmg_fire_percent', 'dmg_water_percent',
                       'dmg_earth_percent', 'dmg_air_percent'),
    'res_in_percent': ('res_fire_percent', 'res_water_percent',
                       'res_earth_percent', 'res_air_percent'),
}
