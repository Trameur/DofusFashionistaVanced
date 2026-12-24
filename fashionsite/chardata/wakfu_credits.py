# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Who found each Wakfu constant the game data does not hold, for the credits page."""

from collections import namedtuple

from django.utils.translation import gettext, gettext_noop

from chardata.wakfu_guide_tables import number, percent
from fashionistapulp import wakfu_presets
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS
from fashionistapulp.wakfu_value_rules import RULES

Source = namedtuple('Source', 'name url lines')
# `constant` is a key of RULES, or a name in OTHER_CONSTANTS
Line = namedtuple('Line', 'constant text values')

OTHER_CONSTANTS = ('OUT_OF_COMBAT_CAPS', 'LEVEL_BRACKETS')


def _value(name):
    return RULES[name].value


def _plain(name):
    return lambda language: {'value': number(_value(name), language, 2)}


def _as_percent(name, scale=1):
    return lambda language: {'value': percent(scale * _value(name), language)}


def _bonus(name):
    return lambda language: {'value': percent(100 * (_value(name) - 1), language)}


def _none(_language):
    return {}


def _removal(language):
    share = _value('removal_share_at_equal_willpower')
    return {'value': percent(100 * share['at_equal'], language),
            'step': percent(1000 * share['per_point'], language)}


def _caps(language):
    return {'ap': number(OUT_OF_COMBAT_CAPS['AP'], language),
            'mp': number(OUT_OF_COMBAT_CAPS['MP'], language),
            'wp': number(OUT_OF_COMBAT_CAPS['WP'], language)}


def _brackets(language):
    return {'value': number(len(wakfu_presets._read()[0]), language)}


SOURCES = (
    Source('MethodWakfu', 'https://methodwakfu.com/en/getting-started/general-information/', (
        Line('mastery_percent_per_point',
             gettext_noop('1 point of mastery adds {value} damage or healing'),
             _as_percent('mastery_percent_per_point')),
        Line('critical_hit_cap_percent',
             gettext_noop('critical hit chance stops counting at {value}'),
             _as_percent('critical_hit_cap_percent')),
        Line('resistance_base',
             gettext_noop("each 100 points of resistance multiply the damage received by {value}, "
                          "a formula MethodWakfu takes from Ectawem's calculator"),
             _plain('resistance_base')),
        Line('block_multiplier', gettext_noop('a blocked hit keeps {value} of its damage'),
             _as_percent('block_multiplier', 100)),
        Line('melee_mastery_up_to_cells',
             gettext_noop('melee mastery counts up to {value} cells, distance mastery beyond'),
             _plain('melee_mastery_up_to_cells')),
        Line('side_hit_multiplier', gettext_noop('a hit from the side deals {value} more damage'),
             _bonus('side_hit_multiplier')),
        Line('rear_hit_multiplier', gettext_noop('a hit from behind deals {value} more damage'),
             _bonus('rear_hit_multiplier')),
        Line('critical_resistance_adds_to_raw',
             gettext_noop('critical resistance adds to the elemental resistance on a critical hit'),
             _none),
        Line('rear_resistance_adds_to_raw',
             gettext_noop('rear resistance adds to the elemental resistance on a hit from behind'),
             _none),
        Line('armor_cap_share_of_life',
             gettext_noop('armor stops at {value} of the maximum health points'),
             _as_percent('armor_cap_share_of_life', 100)),
        Line('self_heal_uses_melee_mastery',
             gettext_noop('a heal you can only cast on yourself uses melee mastery'), _none),
        Line('removal_share_at_equal_willpower',
             gettext_noop('at equal willpower, {value} of the AP, MP or range asked for is removed; '
                          'each 10 points of difference move that share by {step}'), _removal),
        Line('OUT_OF_COMBAT_CAPS',
             gettext_noop('out of combat, AP stop at {ap}, MP at {mp} and WP at {wp}'), _caps),
        Line('LEVEL_BRACKETS',
             gettext_noop('the {value} level brackets behind the weights of each role'), _brackets),
    )),
    Source('WakForge', 'https://github.com/Tmktahu/WakForge', (
        Line('base_life', gettext_noop('a character starts from {value} health points'),
             _plain('base_life')),
        Line('life_per_level', gettext_noop('each level adds {value} health points'),
             _plain('life_per_level')),
        Line('base_critical_hit_percent',
             gettext_noop('a character with no gear has {value} critical hit chance'),
             _as_percent('base_critical_hit_percent')),
    )),
    Source('wakautosolver', 'https://github.com/mikeshardmind/wakfu-utils', (
        Line('base_critical_hit_percent',
             gettext_noop('a character with no gear has {value} critical hit chance'),
             _as_percent('base_critical_hit_percent')),
    )),
)


def sources(language):
    return [{'name': source.name, 'url': source.url,
             'lines': [gettext(line.text).format(**line.values(language))
                       for line in source.lines]} for source in SOURCES]
