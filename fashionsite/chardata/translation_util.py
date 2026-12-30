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

from django.utils.translation import gettext_lazy
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from fashionistapulp.game_versions import main_game


# Retro effect 226 gives percent trap damage. Dofus 2 and 3 use a characteristic.
# The translation catalog uses the game version as context.
VERSION_STAT_NAMES = {
    ('retro', '% Trap Damage'),
    # Retro effect 138 gives percent damage. The model stores it under pow.
    ('retro', 'Power'),
}


def localized_stat_name(name, game_version=None):
    if game_version is None:
        from fashionistapulp.structure import get_current_game_version
        game_version = get_current_game_version()
    if (main_game(game_version), name) in VERSION_STAT_NAMES:
        return pgettext(main_game(game_version), name)
    return _(name)


COUNTED_STAT_NAMES = frozenset((
    'Summon', 'Summons', 'Heals', 'Damage', 'Neutral Damage', 'Earth Damage',
    'Fire Damage', 'Water Damage', 'Air Damage', 'Critical Hits',
))


def singular_stat_label(name, count):
    """Return the singular label for 1 or -1, or None."""
    if name in COUNTED_STAT_NAMES and abs(count) == 1:
        return pgettext('one', name)
    return None


def value_with_label(value, label):
    return '%s%s%s' % (value, '' if label.startswith('%') else ' ', label)


def stat_label_for_count(name, count, game_version=None):
    return singular_stat_label(name, count) or localized_stat_name(name, game_version)


LOCALIZED_CHARACTER_CLASSES = {
    'Eniripsa': gettext_lazy('Eniripsa'),
    'Iop': gettext_lazy('Iop'),
    'Xelor': gettext_lazy('Xelor'),
    'Osamodas': gettext_lazy('Osamodas'),
    'Feca': gettext_lazy('Feca'),
    'Sacrier': gettext_lazy('Sacrier'),
    'Ecaflip': gettext_lazy('Ecaflip'),
    'Enutrof': gettext_lazy('Enutrof'),
    'Sram': gettext_lazy('Sram'),
    'Sadida': gettext_lazy('Sadida'),
    'Cra': gettext_lazy('Cra'),
    'Pandawa': gettext_lazy('Pandawa'),
    'Rogue': gettext_lazy('Rogue'),
    'Masqueraider': gettext_lazy('Masqueraider'),
    'Foggernaut': gettext_lazy('Foggernaut'),
    'Eliotrope': gettext_lazy('Eliotrope'),
    'Huppermage': gettext_lazy('Huppermage'),
    'Ouginak': gettext_lazy('Ouginak'),
    'Forgelance': gettext_lazy('Forgelance'),
    'Bellaphone': gettext_lazy('Bellaphone'),
}

LOCALIZED_ELEMENTS = {
    'fire': gettext_lazy('Fire'),
    'earth': gettext_lazy('Earth'),
    'neut': gettext_lazy('Neutral'),
    'water': gettext_lazy('Water'),
    'air': gettext_lazy('Air'),
    'best': gettext_lazy('Best element'),
}

OTHERS = {
    'project': gettext_lazy('project'),
    'min_stats_all_but_neut': _('Sum of all % Resists except neutral'),
    'min_stats_all': _('Sum of all % Resists'),
    'min_stats_all_lin': _('Sum of all Linear Resists'),
    'min_stats_all_lin_but_neut': _('Sum of all Linear Resists except neutral'),
}

LOCALIZED_STATS = {
    'HP': gettext_lazy('HP'),
    'Vitality': gettext_lazy('Vitality'),
    'Wisdom': gettext_lazy('Wisdom'),
    'Strength': gettext_lazy('Strength'),
    'Intelligence': gettext_lazy('Intelligence'),
    'Chance': gettext_lazy('Chance'),
    'Agility': gettext_lazy('Agility'),
    'Power': gettext_lazy('Power'),
    'AP': gettext_lazy('AP'),
    'MP': gettext_lazy('MP'),
    'Range': gettext_lazy('Range'),
    'Summons': gettext_lazy('Summons'),
    'Summon': gettext_lazy('Summon'),
    'Critical Hits': gettext_lazy('Critical Hits'),
    'Initiative': gettext_lazy('Initiative'),
    'Prospecting': gettext_lazy('Prospecting'),
    'Lock': gettext_lazy('Lock'),
    'Dodge': gettext_lazy('Dodge'),
    'AP Reduction': gettext_lazy('AP Reduction'),
    'MP Reduction': gettext_lazy('MP Reduction'),
    'AP Loss Resist': gettext_lazy('AP Loss Resist'),
    'MP Loss Resist': gettext_lazy('MP Loss Resist'),
    'Pushback Resist': gettext_lazy('Pushback Resist'),
    'Critical Resist': gettext_lazy('Critical Resist'),
    'Pods': gettext_lazy('Pods'),
    'Reflects': gettext_lazy('Reflects'),
    'Trap Damage': gettext_lazy('Trap Damage'),
    '% Trap Damage': gettext_lazy('% Trap Damage'),
    'Damage': gettext_lazy('Damage'),
    'Neutral Damage': gettext_lazy('Neutral Damage'),
    'Earth Damage': gettext_lazy('Earth Damage'),
    'Fire Damage': gettext_lazy('Fire Damage'),
    'Water Damage': gettext_lazy('Water Damage'),
    'Air Damage': gettext_lazy('Air Damage'),
    'Critical Damage': gettext_lazy('Critical Damage'),
    'Pushback Damage': gettext_lazy('Pushback Damage'),
    'Heals': gettext_lazy('Heals'),
    'Neutral Resist': gettext_lazy('Neutral Resist'),
    'Earth Resist': gettext_lazy('Earth Resist'),
    'Fire Resist': gettext_lazy('Fire Resist'),
    'Water Resist': gettext_lazy('Water Resist'),
    'Air Resist': gettext_lazy('Air Resist'),
    '% Melee Damage': gettext_lazy('% Melee Damage'),
    '% Ranged Damage': gettext_lazy('% Ranged Damage'),
    '% Weapon Damage': gettext_lazy('% Weapon Damage'),
    '% Spell Damage': gettext_lazy('% Spell Damage'),
    '% Melee Resist': gettext_lazy('% Melee Resist'),
    '% Ranged Resist': gettext_lazy('% Ranged Resist'),
    '% Weapon Resist': gettext_lazy('% Weapon Resist'),
}

LOCALIZED_WEAPON_TYPES = {
    'Hammer': gettext_lazy('Hammer'),
    'Axe': gettext_lazy('Axe'),
    'Shovel': gettext_lazy('Shovel'),
    'Staff': gettext_lazy('Staff'),
    'Sword': gettext_lazy('Sword'),
    'Dagger': gettext_lazy('Dagger'),
    'Bow': gettext_lazy('Bow'),
    'Wand': gettext_lazy('Wand'),
    'Pickaxe': gettext_lazy('Pickaxe'),
    'Scythe': gettext_lazy('Scythe'),
    'Lance': gettext_lazy('Lance'),
    'Crossbow': gettext_lazy('Crossbow'),
    'Magic Weapon': gettext_lazy('Magic Weapon'),
}
"""
OTHER_STRINGS = {
    'shield_violation': _("Can't equip a two handed weapon and a shield.")
}
"""