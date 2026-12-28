# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The best turn of a Wakfu build: the result page and the spell pages both read it here,
with the same spells, critical values and cast limits."""

import collections
import itertools
import types

from django.utils.translation import gettext, gettext_lazy as _, ngettext

from chardata import wakfu_deck
from chardata import wakfu_spells_data as data
from fashionistapulp import (wakfu_defense, wakfu_presets, wakfu_sublimations, wakfu_turn,
                             wakfu_value)

BOTH = 'mixed'
MULE = 'mule'
REACHES = ('melee', 'distance')
DAMAGE, HEAL, SELF_ARMOR, ALLY_ARMOR = 'damage', 'heal', 'self_armor', 'ally_armor'
GOALS = collections.OrderedDict((
    (DAMAGE, _('Damage dealt')),
    (HEAL, _('Healing done')),
    (SELF_ARMOR, _('Armor for the caster')),
    (ALLY_ARMOR, _('Armor for allies')),
))
#: What a support gives to its allies; the greatest figure tells what its set does
HELP = (ALLY_ARMOR, HEAL)
RECIPIENT = {SELF_ARMOR: 'caster', ALLY_ARMOR: 'allies'}
GOAL_OF_PRESET = {'heal': HEAL, 'tank': SELF_ARMOR, 'support': ALLY_ARMOR}

#: turn: a wakfu_turn.Turn. worths: {spell id: what one cast gives}. reach: melee or distance.
#: goal: a key of GOALS
Found = collections.namedtuple('Found', 'turn worths reach targets goal', defaults=(DAMAGE,))


def aura_condition(aura, reach):
    if aura is not None and wakfu_turn.rule('targets_in_the_aura').get(reach):
        return (wakfu_turn.AURA,)
    return ()


def reach_of(preset, class_id):
    """The range a preset plays at: its own, else the one of the class."""
    asked = wakfu_presets.PRESETS[preset]['reach'] if preset in wakfu_presets.PRESETS else None
    return asked or wakfu_presets.class_reach(class_id)


def target_of(preset):
    return wakfu_presets.PRESETS.get(preset, {}).get('target', 'single')


def shows_damage(preset):
    """Whether the result page gives the damage of the turn of a set made for that preset."""
    return preset in wakfu_presets.DAMAGE_PRESETS


def shows_figure(preset):
    """Whether the result page gives a figure for the turn of a set made for that preset."""
    return shows_damage(preset) or preset in GOAL_OF_PRESET


def comes_first(preset):
    """Whether that figure is the first of a page or a card: a tank reads its HP first."""
    return shows_figure(preset) and preset != 'tank'


def whole(found):
    """The damage, heal or armor of a turn as the pages write it."""
    return int(round(found.turn.damage))


def in_a_row(casts):
    """[(spell id, casts in a row)] of a turn, in the order its class resource asks for."""
    return [(ident, len(list(same))) for ident, same in itertools.groupby(casts)]


def resource_name(key, most):
    return {'huppermage_resource': gettext('Quadramental Breeze'),
            'sp': ngettext('Stasis Point', 'Stasis Points', most)}[key]


def gauge(found):
    """What a turn takes of the resource of its class, as the pages write it, None for nothing."""
    spent = found and found.turn.settings.get('gauge')
    if not spent:
        return None
    return dict(spent, name=resource_name(spent['name'], spent['start']),
                refilled=spent['spent'] > spent['start'])


def damage_turn(class_id, level, elements, reach, totals, target='single', movement=None,
                orientation='front', berserk=False, only=None):
    """The Found of the best damage turn, None without an element or a range; both ranges give
    the better of the two. only: ids of the spells of a deck, None for every spell of the
    class."""
    if not elements or reach is None:
        return None
    level = min(level, data.TOP_LEVEL)
    figures = data.figures(class_id, level)
    spells = tuple(one for one in figures.damage if only is None or one.id in only)
    limits = wakfu_sublimations.cast_limits()
    slots = wakfu_sublimations.active_slots_open(level) or None

    def at(reach):
        conditions = aura_condition(figures.aura, reach)
        if berserk:
            conditions += (wakfu_turn.BERSERK,)
        role = wakfu_value.Role(elements, reach, target, movement=movement)
        turn = wakfu_turn.best_turn(
            spells, role, totals, conditions, orientation, class_mechanics=figures.mechanics,
            aura=figures.aura, limits=limits, slots=slots)
        accepted = frozenset(turn.settings['conditions'])
        inflicted = wakfu_turn.inflicted_on(role, totals, accepted, figures.aura)
        targets = wakfu_turn.targets_of(role)
        return Found(turn, {one.id: wakfu_turn.cast_damage(
            one, totals, reach, orientation, accepted, inflicted, targets)[0]
            for one in spells if one.id in turn.casts}, reach, targets)

    return max((at(one) for one in (('melee', 'distance') if reach == BOTH else (reach,))),
               key=lambda found: found.turn.damage)


def best_turn(asked, totals, class_id, level, deck, limits=None):
    """The Found of the settings, None when they miss an element or a reach.
    limits: {spell id: casts}, from cast_limits."""
    if asked.reach is None:
        return None
    if asked.goal == DAMAGE:
        return damage_turn(
            class_id, level, asked.elements, asked.reach, totals, asked.target, asked.movement,
            asked.orientation, asked.berserk, deck.actives if asked.deck_only else None)
    if asked.reach == BOTH:
        return max((best_turn(types.SimpleNamespace(**dict(vars(asked), reach=one)),
                              totals, class_id, level, deck, limits) for one in REACHES),
                   key=lambda found: found.turn.damage)
    figures = data.figures(class_id, level)
    conditions = aura_condition(figures.aura, asked.reach)
    if asked.berserk:
        conditions += (wakfu_turn.BERSERK,)
    source = figures.heal if asked.goal == HEAL else figures.armor
    spells = tuple(one for one in source if not asked.deck_only or one.id in deck.actives)
    slots = wakfu_deck.slots_open(level)[0] or None
    family = HEAL if asked.goal == HEAL else 'armor'
    role = types.SimpleNamespace(reach=asked.reach, elements=(), movement=asked.movement)
    recipient = RECIPIENT.get(asked.goal)
    turn = wakfu_turn.family_turn(
        spells, family, role, totals, conditions, deck=deck.passives,
        class_mechanics=figures.mechanics, recipient=recipient, aura=figures.aura,
        limits=limits, slots=slots)
    accepted = frozenset(turn.settings['conditions'])
    areas = figures.aura.areas if figures.aura and wakfu_turn.AURA in accepted else frozenset()
    worths = {one.id: wakfu_turn.family_cast(
        one, family, totals, asked.reach, accepted,
        wakfu_turn._context(one, family, asked.reach, {}, deck.passives, areas),
        recipient, figures.aura)[0] for one in spells if one.id in turn.casts}
    if family == 'armor':
        gain = wakfu_defense.armor_gain(totals, recipient)
        turn = turn._replace(damage=turn.damage * gain, elements={
            key: value * gain for key, value in turn.elements.items()})
        worths = {ident: worth * gain for ident, worth in worths.items()}
    return Found(turn, worths, asked.reach, 1, asked.goal)


def with_an_answer(asked, totals, class_id, level, deck, limits=None):
    """The settings on their own goal when it gives a figure, else on the armor for allies or the
    heal that gives the most, else on the armor for the caster, else on the damage. A support
    opens on the greatest of its armor for allies and its heals.
    The range is the one that gives the most and, when both give the same, the one the set has
    the most mastery of."""
    for goals in (HELP if asked.goal == ALLY_ARMOR else (asked.goal,), HELP,
                  (SELF_ARMOR,), (DAMAGE,)):
        answers = []
        for goal, reach in ((goal, reach) for goal in goals for reach in (
                (asked.reach,) if asked.reach in REACHES else
                (BOTH,) if goal == DAMAGE else REACHES)):
            tried = types.SimpleNamespace(**dict(vars(asked), goal=goal, reach=reach))
            found = best_turn(tried, totals, class_id, level, deck, limits)
            if found is not None and found.turn.casts and whole(found):
                mastery = totals.get(wakfu_value.REACH_MASTERY.get(reach), 0)
                answers.append(((whole(found), mastery), tried))
        if answers:
            return max(answers, key=lambda one: one[0])[1]
    return asked


def turn_of_set(solution):
    """The Found of a WakfuSolution at its own totals, passives included, None for a mule."""
    if solution.preset not in wakfu_presets.PRESETS or solution.preset == MULE:
        return None
    level = min(solution.level, data.TOP_LEVEL)
    totals = collections.Counter(solution.totals)
    limits = wakfu_sublimations.cast_limits()
    deck = wakfu_deck.Deck((), solution.passives)
    asked = types.SimpleNamespace(
        goal=GOAL_OF_PRESET.get(solution.preset, DAMAGE), elements=solution.elements,
        reach=reach_of(solution.preset, solution.class_id), target=target_of(solution.preset),
        movement=solution.movement, orientation='front', berserk=False, deck_only=False)
    if asked.goal != DAMAGE:
        if asked.reach == BOTH:
            asked.reach = None
        asked = with_an_answer(asked, totals, solution.class_id, level, deck, limits)
    return best_turn(asked, totals, solution.class_id, level, deck, limits)
