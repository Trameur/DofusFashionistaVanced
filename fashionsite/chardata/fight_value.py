# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search aimed at one monster grade: the weights read on a set against it, and which set fights it best."""

import math
from collections import namedtuple

from chardata.attackers import read_attacker, strongest_turn
from chardata.char_blobs import read_char_blob
from chardata.crit_curve import _set_view, _solution_of, crit_hinges
from chardata.own_value import priced_input
from chardata.presets import (PERCENT_RESIST_KEYS, _standard_weights, counts_damage, effective_hp, solved_aspects,
                              stored_choices)
from chardata.range_hinges import range_hinges
from chardata.smart_build import get_char_aspects
from chardata.targets import ELEMENTS, build_target, read_target
from chardata.turn_reach import HIT_REACH, MIXED, at_reach, turn_reach
from chardata.weapon_terms import weapon_hit_terms
from chardata.weight_table import DAMAGE_STATS
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import percent_resist_cap
from fashionistapulp.game_versions import main_game
from fashionistapulp.item_effects import played_characteristics

AIM_OPTION = 'aim'
AIMED_GAMES = ('dofus3',)
#: How many aimed solves follow the plain one, each read on the set before it
ROUNDS = 2
ATTACK_KEYS = ('pow',) + DAMAGE_STATS + ('perspedam', 'perweadam', 'ch', 'cridam')
STAT_STEP = 20
RESIST_STEP = 10
RATIO_BOUNDS = (0.25, 4.0)
#: A turn taking this share of the build's HP, twenty to kill, is as good as none
HARMLESS = 0.05
#: How much better than the plain set an aimed one has to fight to replace it, in ln
WORTH_A_CHANGE = math.log(1.01)

#: The shown figures count the % of the build's reach as the spells page does, the search does not price it
Fight = namedtuple('Fight', 'dealt taken hp effective_hp range dealt_shown taken_shown', defaults=(0, None, None))
#: What 1% more HP and 1% less damage taken are worth against 1% more damage dealt
Trade = namedtuple('Trade', 'hp taken')
EVEN_TRADE = Trade(0.25, 0.25)


class Aim(namedtuple('Aim', 'target attacker rules')):
    """One monster grade a search is aimed at, with what its own turn is made of."""

    __slots__ = ()

    def key_parts(self):
        return self.target.key_parts() + (self.rules.version, self.rules.revision)

    def __reduce__(self):
        return _aim_at, (self.target.version, self.target.token())


def _aim_at(version, token):
    target = read_target(version, token)[0]
    return Aim(target, read_attacker(version, *target.ref[1:]), load_rules(version))


def read_aim(char):
    """(the Aim the build's options hold or None, why they give none: '' when nothing is asked)."""
    asked = read_char_blob(char.options, {}, 'options', char).get(AIM_OPTION)
    if not asked:
        return None, ''
    version = char.game_version
    if not isinstance(asked, dict) or not isinstance(asked.get('target'), str):
        return None, 'malformed'
    if main_game(version) not in AIMED_GAMES or asked.get('version') != version:
        return None, 'version'
    target, refusal = read_target(version, asked['target'])
    if target is None:
        return None, refusal or 'malformed'
    if target.kind != 'monster':
        return None, 'kind'
    attacker = read_attacker(version, *target.ref[1:])
    if attacker is None or target.unknown or not target.hp:
        return None, 'characteristics'
    if not counts_damage(char):
        return None, 'weights'
    return Aim(target, attacker, load_rules(version)), ''


def _taken(aim, build, reach=MIXED):
    spells, held, stats = aim.attacker
    turn = strongest_turn(spells, held, at_reach(stats, reach, build.version), build, aim.rules)
    return sum(cast.now * times for cast, times in turn.casts)


def read_fight(char, solution, aim):
    """The Fight of a set: its best turn on the monster and the monster's strongest turn on it."""
    from chardata.spells_view import _best_combo

    def turn(count_reach):
        combo = _best_combo(char, solution, char.game_version, note_without_buffs=False, target=aim.target,
                            count_reach=count_reach)
        return combo['total'] if combo else 0
    totals, build = solution.get_stats_total(), build_target(char, solution, char.game_version)
    dealt, reach = turn(False), turn_reach(char)
    reached = dealt and HIT_REACH in at_reach(totals, reach, char.game_version)
    return Fight(dealt, _taken(aim, build), totals.get('hp', 0), effective_hp(totals), totals.get('range', 0),
                 turn(True) if reached else dealt, _taken(aim, build, reach))


def own_trade(char, weights, solution):
    """The Trade the build's own weights make on a set; EVEN_TRADE when its turn cannot be read."""
    view = _set_view(char, solution)
    played = played_characteristics(weights)
    if view is None or not played:
        return EVEN_TRADE
    turn, per_point = view.reader.full(view.worn), view.per_point(played)
    paid = sum(weights[key] for key in played) / float(len(played))
    if min(turn, per_point, paid) <= 0:
        return EVEN_TRADE
    totals = solution.get_stats_total()
    resisted = sum(totals.get(key, 0) for key in PERCENT_RESIST_KEYS) / 5.0
    whole_turn = turn / per_point * paid
    return Trade(weights.get('hp', 0) * totals.get('hp', 0) / whole_turn,
                 sum(weights.get(key, 0) for key in PERCENT_RESIST_KEYS) * (100 - resisted) / whole_turn)


def harmless_turn(fights):
    """The damage under which the monster's turn is as good as none on every one of these sets, read on the first; 0 when it hits none of them."""
    return HARMLESS * fights[0].hp if any(fight.taken for fight in fights) else 0


def fight_score(fight, trade, harmless):
    """ln of the damage dealt, plus what the trade pays for HP and for a smaller turn taken, or for the % resistances when the monster hits none of the compared sets; None without a turn."""
    if fight.dealt <= 0 or fight.hp <= 0:
        return None
    taken = max(fight.taken, harmless) or fight.hp / fight.effective_hp
    return math.log(fight.dealt) + trade.hp * math.log(fight.hp) - trade.taken * math.log(taken)


def _typed_by_hand(char, weights):
    """The weight keys that are neither the engine's nor the version table's for the boxes and priority of the build."""
    aspects = solved_aspects(get_char_aspects(char), stored_choices(char)[0])
    standards = [_standard_weights(char, aspects, table) for table in (True, False)]
    return {key for key, value in weights.items()
            if all(value != standard.get(key, 0) for standard in standards)}


def _attack_ratios(plain, aimed, keys):
    """{stat key: how much more of the turn a point of it adds on the monster than on no target}, {} without a turn to read."""
    turns = [(view, view.reader.full(view.worn)) for view in (plain, aimed)]
    if min(turn for _view, turn in turns) <= 0:
        return {}
    low, high = RATIO_BOUNDS
    ratios = {}
    for key in keys:
        before, after = (view.reader.full(view.worn, {key: STAT_STEP}) / turn - 1 for view, turn in turns)
        if before > 1e-9:
            ratios[key] = min(max(after / before, low), high)
    return ratios


def _raised(build, field, index, points):
    values = list(getattr(build, field) or (0,) * len(ELEMENTS))
    values[index] += points
    return build.replace(**{field: tuple(values)})


def _shares_saved(aim, build):
    """(per element, per element, number): the share of the monster's turn a point of % resistance, of flat resistance and of critical resistance takes off."""
    whole = _taken(aim, build)
    if whole <= 0:
        return None
    whole = max(whole, HARMLESS * (build.hp or 0))
    cap = percent_resist_cap(build.version)

    def saved(before, after):
        return max(_taken(aim, before) - _taken(aim, after), 0) / RESIST_STEP / whole

    percent, flat = [], []
    for index, held in enumerate(build.percent):
        start = _raised(build, 'percent', index, min(held, cap - RESIST_STEP) - held)
        percent.append(saved(start, _raised(start, 'percent', index, RESIST_STEP)))
        flat.append(saved(build, _raised(build, 'flat', index, RESIST_STEP)))
    return percent, flat, saved(build, build.replace(crit_flat=(build.crit_flat or 0) + RESIST_STEP))


def aimed_weights(char, weights, solution, aim):
    """The weights of damage and resistances read on a set against the monster, less those typed by hand; every other weight stays."""
    version = char.game_version
    kept = _typed_by_hand(char, weights)
    aimed = dict(weights)
    views = _set_view(char, solution), _set_view(char, solution, aim.target)
    if None not in views:
        keys = [key for key in tuple(played_characteristics(weights)) + ATTACK_KEYS
                if weights.get(key) and key not in kept]
        for key, ratio in _attack_ratios(*views, keys).items():
            aimed[key] = weights[key] * ratio
    build = build_target(char, solution, version)
    shares = _shares_saved(aim, build)
    if shares is None:
        return aimed
    percent, flat, critical = shares
    # What a point of % resistance saves when the five elements weigh the same
    even = 1.0 / (5 * (100 - sum(build.percent) / 5.0))
    point = sum(weights.get(key, 0) for key in PERCENT_RESIST_KEYS) / 5.0 / even
    defense = {'crires': point * critical}
    for index, element in enumerate(ELEMENTS):
        defense[element + 'resper'] = weights.get(element + 'resper', 0) * percent[index] / even
        defense[element + 'res'] = point * flat[index]
    aimed.update((key, value) for key, value in defense.items() if key in weights and key not in kept)
    return aimed


def aimed_input(char, model_input, result, aim):
    """model_input weighed and priced against the monster on the set of result."""
    solution = _solution_of(char, result)
    weighed = priced_input(model_input)
    weighed.objective_values = aimed_weights(char, model_input.objective_values, solution, aim)
    reach_hinges = range_hinges(char, result, weighed, target=aim.target)
    reached = {'range_total': max(total for total, _value in reach_hinges)} if reach_hinges else {}
    terms = weapon_hit_terms(char, result, weighed, target=aim.target, **reached)
    reading = crit_hinges(char, result, weighed, terms, target=aim.target)
    priced = priced_input(weighed, terms, reading, reach_hinges)
    priced.aim = aim
    return priced


def best_fight(char, weights, tried, aim, finished):
    """The solve of tried whose set fights the monster best, the first unless one is WORTH_A_CHANGE better.

    An aimed set is neither proven nor unproven on the build's own weights: its proven is None."""
    solutions = [_solution_of(char, result) for _status, _stats, result in tried]
    trade = own_trade(char, weights, solutions[0])
    fights = [read_fight(char, solution, aim) for solution in solutions]
    harmless = harmless_turn(fights)
    scores = [-math.inf if score is None else score
              for score in (fight_score(fight, trade, harmless) for fight in fights)]
    kept = max(range(len(tried)), key=scores.__getitem__)
    if scores[kept] < scores[0] + WORTH_A_CHANGE:
        kept = 0
    results = [result for _status, _stats, result in tried]
    proven = finished and all(getattr(result, 'proven', None) for result in results)
    result = results[kept]
    result.aim = {'target': aim.target.token(), 'kept': kept, 'solves': len(tried), 'finished': finished, 'proven': proven,
                  'trade': trade._asdict(), 'fights': [fight._asdict() for fight in fights],
                  'other_seconds': sum(getattr(one, 'solve_seconds', None) or 0 for one in results if one is not result)}
    if kept:
        result.proven = None
    return tried[kept]
