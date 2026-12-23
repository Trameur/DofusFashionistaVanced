# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Best turn of heals and shields on the caster itself: HP restored and shield points apart, the HP up to the max HP."""

import functools
import hashlib
import itertools
import json
import math
import os
from operator import itemgetter
from typing import FrozenSet, NamedTuple, Tuple

from chardata.spell_combo import (MAX_CASTS, Castable, _add_bonus_stats, _chosen_level, _variant_partners,
                                  apply_spell_modifiers, cast_cost, castable_spells, crit_chance, final_multiplier,
                                  row_value)
from chardata.spell_modifiers import base_damage_bonus
from chardata.targets import ELEMENTS, Target
from chardata.turn_limits import checkpoint
from fashionistapulp.combat import rules as combat_rules
from fashionistapulp.combat.mitigation import float32
from fashionistapulp.dofus_constants import (ATTRIBUTE_TO_ELEMENT, DAMAGE_TYPE_TO_MAIN_STAT, BaseDamage,
                                             Effects, Spell, get_best_element)
from fashionistapulp.game_versions import main_game

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta')
ROWS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'defense_rows')

HEALS = frozenset(('heal', 'heal_percent_max_hp'))
SHIELDS = frozenset(('shield', 'shield_percent_level', 'shield_percent_hp'))
STEAL = 'steal'
READ_STATS = ('str', 'int', 'cha', 'agi', 'heals', 'finalheals', 'ch', 'pow', 'dam', 'cridam', 'perspedam',
              'final', 'negfinal', 'neutdam', 'earthdam', 'firedam', 'waterdam', 'airdam')
# Casts whose states are few enough to try every set of them for the most a cast can land
MOST_STATES_TRIED = 6
# Sets of states few enough to look at every one the casts can leave standing
MOST_STANDINGS = 100
# Under this many points two turns are worth the same
LEAST_GAIN = 1e-6
# A heal and a steal grow with each of these as much or more when the others stand: ((roll + base) * stat + heals) * final
EVEN_STATS = ('heals', 'finalheals', 'base_heals', 'pow', 'dam')
# Casts that can raise a boost, over which it is counted on each of them and not once
MOST_RAISERS = 3
# Points the rounding of one row can hide
ROUNDING = 3.0
# What a state taken for granted costs a turn, to part turns of the same total
COST_OF_A_GUESS = 1e-3
LEFT_OUT = frozenset(('summon', 'enemy'))
NOTHING = frozenset()

LISTED_AS = {'ally': 'ally', 'later': 'later', 'random': 'chance', 'steal': 'steal'}
LISTED_KIND = {'vitality_percent': 'vitality', 'vitality_lost': 'vitality',
               'heals': 'boost', 'heals_received': 'boost', 'final_heals': 'boost',
               'final_heals_lost': 'boost', 'spell_base_heals': 'boost', 'heal_transfer': 'transfer',
               'heal_attacker': 'conditional', 'heal_percent_suffered': 'conditional',
               'heal_percent_inflicted': 'conditional', 'heal_splash': 'conditional',
               'shield_splash': 'conditional', 'shield_share_hp': 'conditional',
               'vitality_points': 'vitality', 'vitality_when_hurt': 'conditional', 'heal_or_harm': 'conditional',
               'steal_fixed': 'conditional'}


@functools.lru_cache(maxsize=None)
def _generated(game_version):
    with open(os.path.join(ROWS_DIR, '%s.json' % game_version), 'rb') as handle:
        text = handle.read()
    return dict(json.loads(text), key=hashlib.sha256(text).hexdigest()[:12])


def rows_key(game_version):
    """A short hash of this version's generated rows, for what is kept from them."""
    return _generated(game_version).get('key')


def defense_rows(game_version):
    """{class: entries} generated from this version's own files, None for a version without any."""
    return _generated(game_version)['classes'] if game_version in VERSIONS else None


@functools.lru_cache(maxsize=None)
def _shields(key, game_version):
    return any(row['kind'] in SHIELDS for entries in _generated(game_version)['classes'].values()
               for entry in entries for by_aim in entry['rows'] for faces in by_aim.values()
               for face in ('normal', 'critical') for row in faces.get(face) or ())


def has_shields(game_version):
    """Whether a class spell of this version gives shield points."""
    return _shields(rows_key(game_version), game_version)


def state_name(state, game_version):
    """The name this version's client gives a caster state, English but on Retro, None for one it keeps to itself."""
    return _generated(game_version)['states'].get(str(state))


def incurable_states(game_version):
    """The caster states this version's client flags as stopping heals, among those the class spells give."""
    return frozenset(_generated(game_version)['incurable_states'])


def heal_rounding(game_version):
    """How heal_stages of the version's combat record rounds the final heals stage: 'integer', 'float32' or 'none', None for a version without a sourced rule."""
    if game_version not in VERSIONS:
        return None
    if main_game(game_version) == 'dofus2':
        return 'integer'
    return 'none' if main_game(game_version) in ('touch', 'retro') else 'float32'


def heal_of_roll(roll, stats, element, game_version):
    """HP one roll of an elemental heal gives, by heal_stages of the version's combat record."""
    if element == 'best':
        element = ATTRIBUTE_TO_ELEMENT[get_best_element(stats)]
    stat = max(int(stats.get(DAMAGE_TYPE_TO_MAIN_STAT[element], 0) or 0), 0)
    value = max(roll * (100 + stat) // 100 + int(stats.get('heals', 0) or 0), 0)
    if heal_rounding(game_version) == 'none':
        return value
    final = max(100 + int(stats.get('finalheals', 0) or 0), 0)
    if heal_rounding(game_version) == 'integer':
        return value * final // 100
    return int(math.floor(float32(value * float32(final / 100.0))))


def percent_of_level(level, percent, game_version):
    """Shield points of a % of the caster's level, by shield_rules of the version's combat record."""
    if main_game(game_version) == 'dofus2':
        return (level * percent + 50) // 100
    if main_game(game_version) == 'touch':
        return level * percent // 100
    return round(level * percent / 100.0)


def percent_of_hp(hp, percent, game_version):
    """Shield points of a % of the caster's max HP, by shield_rules of the version's combat record."""
    if main_game(game_version) == 'dofus2':
        return hp * percent // 100
    return round(hp * percent / 100.0)


@functools.lru_cache(maxsize=None)
def _bare(game_version):
    """A target that resists nothing."""
    return Target(version=game_version, percent=(0,) * len(ELEMENTS))


def heal_of_steal(roll, stats, element, critical, share, game_version):
    """HP one roll of a steal gives back on a target without resistance, by steal_heal_share of the version's combat record."""
    if main_game(game_version) == 'touch':
        bare = dict(stats, perspedam=0)
        hit = row_value([BaseDamage(roll, roll, element, steals=True)], bare, critical, True, 1.0)
        healed = int(int(hit) * share) * (100 + (stats.get('perspedam', 0) or 0)) // 100
        return int(int(healed) * final_multiplier(stats))
    bare = _bare(game_version) if main_game(game_version) == 'dofus3' else None
    dealt = row_value([BaseDamage(roll, roll, element, steals=True)], stats, critical, True,
                      final_multiplier(stats), bare)
    if bare:
        return int(dealt * share)
    if main_game(game_version) == 'retro':
        return max(int(int(dealt) * share), min(int(dealt), 1))
    return int(int(dealt) * share) * max(100 + int(stats.get('finalheals', 0) or 0), 0) // 100


def row_worth(row, stats, level, game_version, critical=False, share=None, base_damage=0):
    """(mean HP restored, mean shield points) of one row, before any cap by missing life; a worn item's base damage raises a steal's roll."""
    kind = row['kind']
    hp = max(int(stats.get('hp', 0) or 0), 0)
    if kind == 'heal':
        points = lambda roll: heal_of_roll(roll + int(stats.get(row.get('base'), 0)), stats, row['element'],
                                           game_version)
    elif kind == STEAL and share:
        points = lambda roll: heal_of_steal(roll + base_damage, stats, row['element'], critical, share,
                                            game_version)
    elif kind == 'heal_percent_max_hp':
        points = lambda roll: hp * roll // 100
    elif kind == 'shield':
        points = int
    elif kind == 'shield_percent_level':
        points = lambda roll: percent_of_level(level, roll, game_version)
    elif kind == 'shield_percent_hp':
        points = lambda roll: percent_of_hp(hp, roll, game_version)
    else:
        return 0.0, 0.0
    rolls = range(row['min'], row['max'] + 1)
    mean = sum(points(roll) for roll in rolls) / float(len(rolls))
    return (0.0, mean) if kind in SHIELDS else (mean, 0.0)


class View(object):
    """What one cast lands at one aim, and the states it moves, while a set of states stands."""

    def __init__(self, aim, states, marks):
        self.faces = [[], None]
        self._parts = aim.tests
        for face in reversed(range(len(aim.roots))):
            self._landed = self.faces[face] = []
            self._held = {'self': set(states), 'enemy': set(marks)}
            self._lasting = {}
            self.boosts = []
            self.ap = 0
            self.strips = set()
            self.locks = set()
            self._play(aim.roots[face])
        self.gives, self.marks = (frozenset(state for (who, state), lasts in self._lasting.items()
                                            if who == side and lasts) for side in ('self', 'enemy'))
        self.takes, self.unmarks = (frozenset(state for (who, state), lasts in self._lasting.items()
                                              if who == side and not lasts) for side in ('self', 'enemy'))
        self.brief = frozenset(state for state in self.gives if self._lasting[('self', state)] == 1)

    def _play(self, part):
        # A level's rows all read the states standing when it starts
        own, enemy = (frozenset(self._held[side]) for side in ('self', 'enemy'))
        for held, absent, marked, unmarked, op, arg in self._parts[part]:
            if not (held <= own and marked <= enemy and absent.isdisjoint(own) and unmarked.isdisjoint(enemy)):
                continue
            if op == 'run':
                self._play(arg)
            elif op == 'row':
                self._landed.append((arg, arg.get('by') in self.strips))
            elif op == 'raise':
                self.boosts.append(arg)
            elif op == 'ap':
                self.ap += arg
            elif op == 'lock':
                self.locks.add(arg)
            elif op == 'strip':
                self.strips.add(arg)
                self.boosts = [boost for boost in self.boosts if boost['by'] != arg]
                self._landed[:] = [(row, anew) for row, anew in self._landed if row.get('by') != arg]
            elif op == 'give':
                who, state, duration = arg
                self._held[who].add(state)
                if duration:
                    self._lasting[(who, state)] = duration
                elif self._lasting.get((who, state)) == 0:
                    del self._lasting[(who, state)]
            else:
                who, states = arg
                for state in states:
                    self._held[who].discard(state)
                    self._lasting[(who, state)] = 0


class Aim(object):
    """One spell level cast at the caster or at the enemy, by the states standing."""

    def __init__(self, parts, roots, steals=False, one_of=()):
        self.roots = roots
        self.one_of = [{(0, state) for state in group} for group in one_of]
        self._set([[op for op in part if steals or op[2] != 'row' or op[3]['kind'] != STEAL] for part in parts])

    def _set(self, parts):
        """Reads these parts without the runs of empty ones."""
        while True:
            fuller = [[op for op in part if op[2] != 'run' or parts[op[3]]] for part in parts]
            if fuller == parts:
                break
            parts = fuller
        self.parts = parts
        self.tests = [[tuple(frozenset(abs(state) for state in states if (state > 0) == held)
                             for states in (mine, theirs) for held in (True, False)) + (op, arg)
                       for mine, theirs, op, arg in part] for part in parts]
        reached, waiting = set(), list(self.roots)
        while waiting:
            part = waiting.pop()
            if part not in reached:
                reached.add(part)
                waiting += [arg for _mine, _theirs, op, arg in self.parts[part] if op == 'run']
        self.ops = [op for part in sorted(reached) for op in self.parts[part]]
        self.rows = [arg for _mine, _theirs, op, arg in self.ops if op == 'row']
        self.boosts = [arg for _mine, _theirs, op, arg in self.ops if op == 'raise']
        self.reads = [frozenset(abs(state) for found in self.ops for state in found[side]) for side in (0, 1)]
        self._views = {}

    def at(self, states, marks):
        key = self.reads[0] & states, self.reads[1] & marks
        if key not in self._views:
            self._views[key] = View(self, *key)
        return self._views[key]

    def everything(self, face, wanted, own=True):
        """({(side, state)} asked of what stands before the cast, or with own=False of what it gives itself as well, row or boost) for each one a face can land, as often as its parts run."""
        given = set()

        def found(part, asked):
            before = frozenset(given)
            for held, _absent, marked, _unmarked, op, arg in self.tests[part]:
                needs = asked | ({(0, state) for state in held} | {(1, state) for state in marked}) - before
                if op == wanted:
                    yield needs, arg
                elif op == 'run':
                    yield from found(arg, needs)
                elif op == 'give' and own:
                    given.add((int(arg[0] == 'enemy'), arg[1]))
        return list(found(self.roots[face], NOTHING))

    def most_ap(self):
        """No less AP than a cast here gives back, whatever stands."""
        return max([0] + [sum(gain if wanted == 'ap' else gain['min'] if gain['stat'] == 'ap' else 0
                              for wanted in ('ap', 'raise') for _asked, gain in self.everything(0, wanted))])

    def keep_stats(self, stats):
        """Forgets the boosts of every stat no counted row reads."""
        self._set([[op for op in part if op[2] != 'raise' or op[3]['stat'] in stats] for part in self.parts])

    def keep_states(self, states):
        """Forgets the moves of every (side, state) nothing that counts hangs on."""
        def moved(op, arg):
            side = int(arg[0] == 'enemy')
            if op == 'give':
                return arg if (side, arg[1]) in states else None
            found = [state for state in arg[1] if (side, state) in states]
            return [arg[0], found] if found else None

        self._set([[[mine, theirs, op, kept] for mine, theirs, op, kept in (
            (mine, theirs, op, moved(op, arg) if op in ('give', 'take') else arg)
            for mine, theirs, op, arg in part) if kept is not None] for part in self.parts])


class Standing(NamedTuple):
    """What the casts so far leave: the caster's states, the enemy's, the ones the turn began in until a cast needs one, the ones removed, the HP healed, what each spell put on the caster, and the spells they lock for the turn."""
    known: FrozenSet = NOTHING
    marks: FrozenSet = NOTHING
    assumed: FrozenSet = NOTHING
    lost: FrozenSet = NOTHING
    healed: float = 0.0
    shields: Tuple = ()
    stacked: Tuple = ()
    boosts: Tuple = ()
    locked: FrozenSet = NOTHING


START = Standing()


def _with(pairs, more):
    """Sorted (key, amount) pairs with these amounts added."""
    out = dict(pairs)
    for key, amount in more:
        out[key] = out.get(key, 0) + amount
    return tuple(sorted(out.items()))


class Tally(object):
    """Counts HP and shield for _search: the states standing pick the rows, the max HP caps the heals."""

    def __init__(self, spells, stats, level, game_version, share=None, starts=(), standing=None):
        self.stats = stats
        self.level = level
        self.game_version = game_version
        self.share = share
        self.begins = [START] + list(starts)
        self.ticked = standing or {}
        self.max_hp = max(int(stats.get('hp', 0) or 0), 0)
        self.capped = True
        self.incurable = incurable_states(game_version)
        self.by_card = frozenset(state for spell in spells for aim in spell.defence.values()
                                 for row in aim.rows for state in row.get('by_card') or ())
        self.read = self.by_card.union(self.incurable, *(
            part for spell in spells for needs, forbids in spell.opens or () for part in (needs, forbids)),
            *(aim.reads[0] for spell in spells for aim in spell.defence.values()))
        self.marks_read = NOTHING.union(*(aim.reads[1] for spell in spells
                                          for aim in spell.defence.values()))
        self.stripped = {arg for spell in spells for aim in spell.defence.values()
                         for _mine, _theirs, op, arg in aim.ops if op == 'strip'}
        self._points = {}
        self.most_ap = [_most_ap(spell) for spell in spells]

    def starts(self):
        return [held._replace(known=held.known & self.read, assumed=held.assumed & self.read)
                for held in self.begins]

    def guessed(self, view, held):
        """How many states behind a card's rows this cast takes for granted."""
        return len(NOTHING.union(*(row.get('by_card') or () for row, _anew in view.faces[0])) - held.lost)

    def at_rest(self, held):
        """What a turn is worth if it stops here: nothing a turn that began in a state no cast needed can claim."""
        return float('-inf') if held.assumed else 0.0

    def opening(self, spell, held):
        """The states this cast needs, the ones a cast gave before the assumed ones, None when it cannot be cast."""
        found = None
        if spell.spell_id in held.locked:
            return None
        for needs, forbids in spell.opens or ():
            if needs <= held.known and not forbids & held.known:
                if found is None or len(needs & held.assumed) < len(found & held.assumed):
                    found = needs
        return found

    def allows(self, spell, held):
        return self.opening(spell, held) is not None

    def _raised(self, boosts, spell):
        stats = dict(self.stats)
        for (_by, _place, stat, amount), times in boosts:
            stats[stat] = stats.get(stat, 0) + amount * times
        return _add_bonus_stats(stats, spell)

    def _sum(self, rows, stats, spell, critical, lost=NOTHING, stacked=()):
        """(HP, shield, {stacked row: 1}, {spell: shield points effect 406 can take back}) of the rows landing."""
        hp = shield = 0.0
        landed, by_spell = {}, {}
        stacked = dict(stacked)
        for row, anew in rows:
            if lost & frozenset(row.get('by_card') or ()):
                continue
            if row.get('stack'):
                key = row['by'], row.get('place', -1)
                if (0 if anew else stacked.get(key, 0)) + landed.get(key, 0) >= row['stack']:
                    continue
                landed[key] = landed.get(key, 0) + 1
            more_hp, more_shield = row_worth(row, stats, self.level, self.game_version, critical, self.share,
                                             base_damage_bonus(getattr(spell, 'modifiers', None) or ()))
            hp += more_hp
            shield += more_shield
            if more_shield and row.get('by'):
                by_spell[row['by']] = by_spell.get(row['by'], 0.0) + more_shield
        return hp, shield, landed, by_spell

    def _odds(self, spell, stats):
        return 1.0 if spell.crit else crit_chance(spell.crit_rate, stats, self.game_version)

    def _landed(self, view, spell, held):
        """(HP, shield, stacked rows, shield points by spell) of one cast in this view, normal and critical weighted."""
        key = id(view), spell.name, held.boosts, held.stacked, held.lost
        found = self._points.get(key)
        if found is None:
            stats = self._raised(held.boosts, spell)
            hp, shield, landed, by_spell = self._sum(view.faces[0], stats, spell, False, held.lost, held.stacked)
            if view.faces[1] is not None:
                odds = self._odds(spell, stats)
                crit_hp, crit_shield, _landed, crit_by = self._sum(view.faces[1], stats, spell, True, held.lost,
                                                                   held.stacked)
                hp += (crit_hp - hp) * odds
                shield += (crit_shield - shield) * odds
                by_spell = {by: by_spell.get(by, 0.0) * (1 - odds) + crit_by.get(by, 0.0) * odds
                            for by in set(by_spell) | set(crit_by)}
            found = self._points[key] = (hp, shield, landed, by_spell)
        return found

    def bound(self, spells, casts):
        """Prepares hope(): the most each cast lands after the most boosts these numbers of casts leave room for."""
        met = self._met(spells)
        free, self._asking, self._each, raised = self._boosts_within(spells, casts, met)
        self._givers = [place for place, found in enumerate(raised) if found]
        every = {**free, **self._each, **{key: times for key, (_state, times) in self._asking.items()}}
        lands = [self._lands(spell, met) for spell in spells]
        self._free, self.few = free, met is not None
        # What one of each boost is worth to each cast on top of all the others
        self._worth = {}
        for key in (*self._asking, *self._each):
            more = {**every, key: every[key] + 100}
            self._worth[key] = [(place, gain) for place, (spell, found) in enumerate(zip(spells, lands))
                                if key[2] in _stats_read([spell])
                                for gain in [self._gain_of(spell, found, every, more) / 100.0] if gain > 0]
        self._raised_for = sorted({place for gains in self._worth.values() for place, _gain in gains})
        self._items, self._ways, self._opens = [], [], []
        for place, (spell, (ways, gates), back, found) in enumerate(zip(spells, lands, self.most_ap, raised)):
            rows = max(sum(map(len, filter(None, faces))) for faces, _boosts in ways)
            slack = ROUNDING * rows if place in self._raised_for else 0.0
            weighed = self._weighed(spell, free)
            best = {}
            for faces, boosts in ways:
                raises = tuple(sorted(boost for boost in boosts if boost in self._each))
                best[raises] = max(best.get(raises, 0.0), weighed(faces) + slack)
            self._ways.append([(points, raises) for raises, points in best.items()])
            self._items.append((cast_cost(spell, 0) - back, max(best.values()), _gives(spell) | found))
            weighed = self._weighed(spell, every)
            if gates:
                self._opens.append((place, {state: weighed(faces) for state, faces in gates.items()}))
        self._asked = frozenset(state for state, _times in self._asking.values())
        asked = self._asked.union(*(asked for _place, asked in self._opens))
        self._items = [(cost, points, gives & asked) for cost, points, gives in self._items]
        # The casts the bound can count
        self._worthy = [place for place, (cost, points, gives) in enumerate(self._items)
                        if points or gives or cost < 0 or place in dict(self._opens)
                        or any(raises for _points, raises in self._ways[place])]
        self._gains = {}
        self._needs = [_needs(spell, self.incurable) for spell in spells]
        self._rest = {}
        self._hopes = {}

    def hope(self, left, casts, held):
        """No fewer points than these casts can land with this much AP: whole casts by points per AP, the last one in part."""
        opens = [(place, asked) for place, asked in self._opens if casts[place]]
        raised = tuple(pair for pair in held.boosts if pair[0] in self._worth) if self._worth else ()
        raising = any(casts[place] for place in self._givers)
        asked = (self._asked if raising else NOTHING).union(*(asked for _place, asked in opens))
        stands = frozenset(found for found in asked if found[1] in (held.known, held.marks, ())[found[0]])
        key = left, tuple(casts[place] for place in self._worthy), len(opens), raising, stands, raised
        found = self._hopes.get(key)
        if found is None:
            found = self._hopes[key] = sum(self._gain(boost, casts, times) for boost, times in raised) + max(
                self._filled(left, casts, stands, raised, chosen, raising) for size in range(len(opens) + 1)
                for chosen in itertools.combinations(opens, size))
        return found

    def steps(self, spells, known, marks):
        """[(place, no fewer points than one cast lands before the boosts counted apart, the ones it raises, no less AP than it gives back, the states and marks after)] of the casts these let through."""
        out = []
        for place, spell in enumerate(spells):
            if not any(needs <= known and not forbids & known for needs, forbids in spell.opens or ()):
                continue
            weighed = self._weighed(spell, self._free)
            slack = ROUNDING if place in self._raised_for else 0.0
            for aim in spell.defence.values():
                view = aim.at(known, marks)
                raised = [self._boost_key(boost) for boost in view.boosts]
                points = weighed(view.faces) + slack * sum(map(len, filter(None, view.faces))) if aim.rows else 0.0
                out.append((place, points, tuple(sorted(boost for boost in raised if boost in self._worth)),
                            view.ap + sum(max(math.ceil(boost[3]), 0) for boost in raised if boost[2] == 'ap'),
                            ((known - view.takes) | view.gives) & self.read,
                            ((marks - view.unmarks) | view.marks) & self.marks_read))
        return out

    def worth(self, boosts, casts):
        """The points of these (boost, times) pairs to these casts."""
        return sum(gain * casts[place] * times for boost, times in boosts if boost in self._worth
                   for place, gain in self._worth[boost])

    def still_read(self, casts, held):
        """What stands without the states and boosts none of these casts reads."""
        open_now = tuple(map(bool, casts))
        found = self._rest.get(open_now)
        if found is None:
            needs = [need for need, times in zip(self._needs, casts) if times]
            found = self._rest[open_now] = (tuple(frozenset().union(*(need[part] for need in needs))
                                                  for part in range(3)), {})
        (states, marks, stats), rested = found
        rest = rested.get(held)
        if rest is None:
            rest = rested[held] = self._read_of(held, states, marks, stats)
        return rest

    @staticmethod
    def _read_of(held, states, marks, stats):
        return held._replace(known=held.known & (states | held.assumed), marks=held.marks & marks,
                             healed=held.healed if 'heal' in stats else 0.0,
                             boosts=tuple(pair for pair in held.boosts if pair[0][2] in stats))

    def _gain(self, boost, casts, times=1):
        """The points a boost standing this often is worth to these casts, one counted once as often as it can stand."""
        times = self._asking[boost][1] if boost in self._asking else times
        return times * sum(gain * casts[place] for place, gain in self._worth[boost])

    def _gained_by(self, raised, casts):
        """({state: the points the boosts still to come that ask for it are worth to these casts}, [(points for the turn, the most each cast lands)] with the boosts counted on casts, each a bound)."""
        key = raised, tuple(casts[place] for place in self._raised_for)
        if key not in self._gains:
            worth, full = {}, dict(raised)
            for boost, (state, _times) in self._asking.items():
                if boost not in full:
                    worth[state] = worth.get(state, 0.0) + self._gain(boost, casts)
            each = {boost: self._gain(boost, casts) if full.get(boost, 0) < times else 0.0
                    for boost, times in self._each.items()}
            # The common ones are counted on each cast that raises them, or once over the turn
            shared = sum(each[boost] * (times - full.get(boost, 0)) for boost, times in self._each.items()
                         if boost in self._common)
            self._gains[key] = worth, [(once, [
                max(points + sum(each[boost] for boost in raises if not (once and boost in self._common))
                    for points, raises in ways) for ways in self._ways]) for once in {shared, 0.0}]
        return self._gains[key]

    def _filled(self, left, casts, stands, raised, crowded, raising):
        """The bound when these crowded casts are the ones still cast, their AP kept, each state they or a boost still to come ask counted once."""
        worth, ways = self._gained_by(raised, casts)
        return min(shared + self._packed(left, casts, stands, worth if raising else (), crowded, most)
                   for shared, most in ways)

    def _packed(self, left, casts, stands, worth, crowded, most):
        """The points of these casts at the most each lands, by points per AP, with what each state is worth once."""
        total, worth, kept = 0.0, dict(worth), set()
        for place, asked in crowded:
            left -= self._items[place][0]
            total += most[place]
            kept.add(place)
            for state, more in asked.items():
                worth[state] = worth.get(state, 0.0) + more * casts[place]
        left -= sum(self._items[place][0] * (casts[place] - (place in kept)) for place in self._worthy
                    if casts[place] and self._items[place][0] < 0)
        if left < 0:
            return 0.0
        total += sum(more for state, more in worth.items() if state in stands)
        room, cheapest = [], {}
        for place in self._worthy:
            cost, _points, gives = self._items[place]
            points = most[place]
            times = casts[place] - (place in kept)
            if times <= 0:
                continue
            given = [state for state in gives if state in worth and state not in stands] if worth else ()
            more = sum(worth[state] for state in given)
            if cost <= 0:
                total += more + points * times
                continue
            if more and not points and len(given) == 1:
                cheapest[given[0]] = min(cost, cheapest.get(given[0], cost))
            elif more:
                room.append(((points + more) / cost, cost, points + more, 1))
                times -= 1
            if points and times:
                room.append((points / cost, cost, points, times))
        room += [(worth[state] / cost, cost, worth[state], 1) for state, cost in cheapest.items()]
        room.sort(reverse=True)
        for _density, cost, points, times in room:
            if cost * times >= left:
                return total + points * left / cost
            total += points * times
            left -= cost * times
        return total

    def _met(self, spells):
        """Every (states, marks) these casts can leave standing, in any number and order, None when they are many."""
        met = {(held.known, held.marks) for held in self.starts()}
        waiting = list(met)
        while waiting:
            known, marks = waiting.pop()
            for spell in spells:
                if not any(needs <= known and not forbids & known for needs, forbids in spell.opens or ()):
                    continue
                for aim in spell.defence.values():
                    view = aim.at(known, marks)
                    after = (((known - view.takes) | view.gives) & self.read,
                             ((marks - view.unmarks) | view.marks) & self.marks_read)
                    if after not in met:
                        met.add(after)
                        waiting.append(after)
            if len(met) > MOST_STANDINGS:
                return None
        return met

    def _boosts_within(self, spells, casts, met):
        """({boost: the most times it can stand}, {boost: (the state it is counted once on, times)}, {boost counted on each cast that raises it: times}, [the (2, boost) each cast raises])."""
        boosts, stack, asks, raised = {}, {}, {}, [set() for _spell in spells]
        fixed = not any(row.get('element') == 'best' for spell in spells for aim in spell.defence.values()
                        for row in aim.rows)
        for spell, times, mine in zip(spells, casts, raised):
            for aim in spell.defence.values():
                crowd = met is None and sum(map(len, aim.reads)) > MOST_STATES_TRIED
                for needs, boost in aim.everything(0, 'raise', own=False) if aim.boosts else ():
                    key = self._boost_key(boost)
                    if key[3] <= 0:
                        continue
                    boosts[key] = boosts.get(key, 0) + times
                    stack[key] = boost.get('stack') or float('inf')
                    if key[2].startswith(EVEN_STATS) or fixed and key[2] in DAMAGE_TYPE_TO_MAIN_STAT.values():
                        asks[key] = asks.get(key, needs) & needs if crowd else NOTHING
                        mine.add((2, key))
        boosts = {key: min(times, stack[key]) for key, times in boosts.items()}
        often = {key: [times for times, mine in zip(casts, raised) if (2, key) in mine] for key in asks}
        self._common = {key for key, needs in asks.items() if not needs and len(often[key]) > MOST_RAISERS}
        each = {key: boosts[key] for key, needs in asks.items()
                if key in self._common or not needs and max(often[key]) < 2}
        return ({key: times for key, times in boosts.items() if key not in asks},
                {key: (min(needs) if needs else (2, key), boosts[key]) for key, needs in asks.items()
                 if key not in each}, each, [{(2, key) for _two, key in mine if key not in each} for mine in raised])

    def _weighed(self, spell, boosts):
        """The points of one cast's faces with these boosts, the critical one by its odds when it lands more."""
        stats = self._raised(boosts.items(), spell)
        odds = self._odds(spell, stats)
        known = {}

        def weighed(faces):
            key = tuple(face if face is None else tuple((id(row), anew) for row, anew in face) for face in faces)
            if key not in known:
                points = sum(self._sum(faces[0], stats, spell, False)[:2])
                known[key] = points if faces[1] is None else max(
                    points, points + (sum(self._sum(faces[1], stats, spell, True)[:2]) - points) * odds)
            return known[key]
        return weighed

    def _gain_of(self, spell, lands, fewer, more):
        """The most any way a cast lands gains from the first boosts to the second, with all its gated rows."""
        ways, gates = lands
        fewer, more = self._weighed(spell, fewer), self._weighed(spell, more)
        return max(more(faces) - fewer(faces) for faces, _boosts in ways) + sum(
            more(faces) - fewer(faces) for faces in gates.values())

    def _lands(self, spell, met):
        """([(faces, the boosts raised)] one cast can land whatever stands, {state: the faces of the rows that ask for it, when too many are read to try them all})."""
        ways, gates = [([[], None], ())], {}
        for aim in spell.defence.values():
            if met is not None:
                views = {id(view): view for view in (aim.at(*standing) for standing in met)}.values()
                ways += [(view.faces, [self._boost_key(boost) for boost in view.boosts]) for view in views]
                continue
            states = [(side, state) for side in (0, 1) for state in aim.reads[side]]
            if len(states) <= MOST_STATES_TRIED:
                views = [aim.at(*(frozenset(state for side, state in held if side == wanted) for wanted in (0, 1)))
                         for size in range(len(states) + 1) for held in itertools.combinations(states, size)
                         if all(len(group.intersection(held)) < 2 for group in aim.one_of)]
                ways += [(view.faces, [self._boost_key(boost) for boost in view.boosts]) for view in views]
                continue
            faces = [[], None] if len(aim.roots) < 2 else [[], []]
            for face in range(len(aim.roots)):
                for needs, row in aim.everything(face, 'row'):
                    if needs:
                        gates.setdefault(min(needs), [[], None if len(aim.roots) < 2 else []])[face].append((row, False))
                    else:
                        faces[face].append((row, False))
            ways.append((faces, [self._boost_key(boost) for _needs, boost in aim.everything(0, 'raise')]))
        return ways, gates

    @staticmethod
    def _boost_key(boost):
        return boost['by'], boost['place'], boost['stat'], (boost['min'] + boost['max']) / 2.0

    def outcomes(self, spell, held):
        """[(HP within the max HP, shield, AP given back, aim, what stands after)] of one cast, one per aim."""
        needs = self.opening(spell, held)
        assumed = NOTHING if needs & held.assumed else held.assumed
        out = []
        for aim in sorted(spell.defence, reverse=True):
            view = spell.defence[aim].at(held.known, held.marks)
            hp, shield, landed, by_spell = self._landed(view, spell, held)
            if self.incurable & held.known:
                hp = 0.0
            elif self.capped:
                hp = min(hp, max(self.max_hp - held.healed, 0.0))
            shields, stacked, boosts = held.shields, held.stacked, held.boosts
            if view.strips:
                shield -= sum(points for by, points in shields if by in view.strips)
                shields = tuple(pair for pair in shields if pair[0] not in view.strips)
                stacked = tuple(pair for pair in stacked if pair[0][0] not in view.strips)
                boosts = tuple(pair for pair in boosts if pair[0][0] not in view.strips)
            if view.boosts:
                boosts = self._boosted(boosts, view, spell)
            gained = view.ap + _ap_in(boosts) - _ap_in(held.boosts)
            still = assumed - view.takes - view.gives
            if assumed and not still:
                continue
            out.append((hp, shield, gained, aim, Standing(
                ((held.known - view.takes) | view.gives) & self.read,
                ((held.marks - view.unmarks) | view.marks) & self.marks_read,
                still, (held.lost | view.takes & self.by_card) - view.gives,
                round(held.healed + hp, 9) if self.capped else 0.0,
                _with(shields, ((by, round(points, 9)) for by, points in by_spell.items()
                                if by in self.stripped)) if by_spell else shields,
                _with(stacked, landed.items()) if landed else stacked, boosts,
                held.locked | view.locks if view.locks else held.locked)))
        return out or ([(0.0, 0.0, 0, None, held._replace(assumed=assumed))] if not spell.defence else [])

    def _boosted(self, boosts, view, spell):
        ticked = self.ticked.get(spell.name, 0)
        standing = dict(boosts)
        for boost in view.boosts:
            key = self._boost_key(boost)
            if not boost.get('stack') or standing.get(key, 0) + ticked < boost['stack']:
                standing[key] = standing.get(key, 0) + 1
        return tuple(sorted(standing.items()))

    def options(self, spell, held):
        """[(points, AP given back, what stands after)] of one cast, the aims that leave the same states and AP as one."""
        best = {}
        for hp, shield, gained, aim, after in self.outcomes(spell, held):
            guesses = self.guessed(spell.defence[aim].at(held.known, held.marks), held) if aim else 0
            best[gained, after] = max(best.get((gained, after), float('-inf')),
                                      hp + shield - guesses * COST_OF_A_GUESS)
        return [(points, gained, after) for (gained, after), points in best.items()]


def _own_castable(entry, char_level, crit, levels, modifiers):
    """The cast of a spell the damage tables leave out."""
    spell = Spell(entry['name'], entry['levels'], Effects([], None, []), casting=entry['casting'],
                  spell_id=entry['spell_id'])
    return apply_spell_modifiers(Castable(spell, _chosen_level(levels, spell, char_level), crit),
                                 (modifiers or {}).get(entry['spell_id']))


def _ap_in(boosts):
    return int(sum(amount * times for (_by, _place, stat, amount), times in boosts if stat == 'ap'))


def _most_ap(castable):
    """No less AP than one cast gives its caster back."""
    return int(max([0] + [aim.most_ap() for aim in castable.defence.values()]))


def _needs(castable, incurable):
    """(the caster states, the marks, the stats) this cast reads, with the AP when it raises or strips some and 'heal' when it heals."""
    aims = castable.defence.values()
    stats = _stats_read([castable]) - {'ap'}
    stats |= {'ap' for aim in aims for _mine, _theirs, op, arg in aim.ops
              if op == 'strip' or op == 'raise' and arg['stat'] == 'ap'}
    heals = any(row['kind'] in HEALS or row['kind'] == STEAL for aim in aims for row in aim.rows)
    return (frozenset(state for found in castable.opens for states in found for state in states).union(
                *(aim.reads[0] for aim in aims), incurable if heals else NOTHING),
            frozenset().union(*(aim.reads[1] for aim in aims)), stats | ({'heal'} if heals else set()))


def _gives(castable):
    """{(side, state)} a cast can put on the caster (0) or on the enemy (1)."""
    return {(int(arg[0] == 'enemy'), arg[1]) for aim in castable.defence.values()
            for _mine, _theirs, op, arg in aim.ops if op == 'give'}


def _hopes(castable, wanted, unwanted):
    """({(side, state)} whose standing can help this cast, {(side, state)} whose absence can, whether it moves one that helps)."""
    helps = {(0, state) for needs, _forbids in castable.opens for state in needs}
    hurts = {(0, state) for _needs, forbids in castable.opens for state in forbids}

    def worth(op, arg, parts, seen):
        if op in ('row', 'raise', 'ap'):
            return True, False
        if op == 'strip':
            return False, True
        if op == 'lock':
            return False, False
        if op == 'run':
            if arg not in seen:
                seen[arg] = read(parts, arg, seen)
            return seen[arg]
        side = int(arg[0] == 'enemy')
        moved = {(side, state) for state in ((arg[1],) if op == 'give' else arg[1])}
        good, bad = (wanted, unwanted) if op == 'give' else (unwanted, wanted)
        return bool(moved & good), bool(moved & bad)

    def read(parts, part, seen):
        good = bad = False
        for mine, theirs, op, arg in parts[part]:
            does_good, does_bad = worth(op, arg, parts, seen)
            good, bad = good or does_good, bad or does_bad
            for side, states in enumerate((mine, theirs)):
                for state in states:
                    itself = op == 'give' and (side, abs(state)) == (int(arg[0] == 'enemy'), arg[1])
                    if does_good and not itself:
                        (helps if state > 0 else hurts).add((side, abs(state)))
                    if does_bad and not itself:
                        (hurts if state > 0 else helps).add((side, abs(state)))
        return good, bad

    for aim in castable.defence.values():
        seen = {}
        for root in aim.roots:
            read(aim.parts, root, seen)
    return helps, hurts, any(worth(op, arg, (), {})[0] for aim in castable.defence.values()
                             for _mine, _theirs, op, arg in aim.ops if op in ('give', 'take'))


def _stats_read(castables):
    """The stats a counted heal, steal or critical of these casts reads, and the AP."""
    stats = {'ap'}
    for castable in castables:
        for aim in castable.defence.values():
            kinds = {row['kind'] for row in aim.rows}
            stats |= {row['base'] for row in aim.rows if 'base' in row}
            if 'heal' in kinds or STEAL in kinds:
                stats |= set(READ_STATS if STEAL in kinds else READ_STATS[:READ_STATS.index('ch')])
            if kinds and len(aim.roots) > 1:
                stats.add('ch')
    return stats


def _useful(castables, incurable):
    """The casts landing a heal or shield on the caster, giving back more AP than they cost or a stat they read, or moving a state that can help one of these."""
    stats = _stats_read(castables)
    for castable in castables:
        for aim in castable.defence.values():
            aim.keep_stats(stats)
    kept = [castable for castable in castables
            if any(aim.rows or any(boost['stat'] != 'ap' for boost in aim.boosts) for aim in castable.defence.values())
            or _most_ap(castable) > cast_cost(castable, 0)]
    wanted, unwanted = set(), {(0, state) for state in incurable}
    while True:
        before = len(kept), len(wanted), len(unwanted)
        # What a cast needs can stand from the start
        stands = set().union(*map(_gives, kept), ((0, state) for castable in kept
                                                  for needs, _forbids in castable.opens for state in needs))
        for castable in kept:
            helps, hurts, _moves = _hopes(castable, wanted, unwanted & stands)
            wanted |= helps
            unwanted |= hurts
        kept += [castable for castable in castables
                 if castable not in kept and _hopes(castable, wanted, unwanted & stands)[2]]
        if before == (len(kept), len(wanted), len(unwanted)):
            break
    cards = {(0, state) for castable in kept for aim in castable.defence.values()
             for row in aim.rows for state in row.get('by_card') or ()}
    for castable in kept:
        for aim in castable.defence.values():
            aim.keep_states(wanted | unwanted | cards)
    return [castable for castable in castables if castable in kept]


def _class_casts(char_class, char_level, game_version, crit=False, levels=None, modifiers=None, steals=False):
    """Every class spell at this level with the rows, the states and the boosts its cast lands."""
    known = {castable.spell_id: castable for castable in
             castable_spells(char_class, char_level, game_version, crit, levels, modifiers)}
    out = []
    for entry in defense_rows(game_version).get(char_class, []):
        if char_level < entry['levels'][0]:
            continue
        castable = known.pop(entry['spell_id'], None)
        if castable is None:
            castable = _own_castable(entry, char_level, crit, levels, modifiers)
        level_index = _chosen_level(levels, Spell(entry['name'], entry['levels'], None), char_level)
        castable.defence = {aim: Aim(entry['parts'], found['cast'], steals, entry.get('one_of', ()))
                            for aim, found in entry['rows'][level_index].items()}
        castable.opens = [(NOTHING, NOTHING)]
        castable.begins_in = frozenset(entry.get('begins_in', ()))
        if entry.get('opens'):
            castable.opens = [(frozenset(needs), frozenset(forbids))
                              for needs, forbids in entry['opens'][level_index] or ()]
        out.append(castable)
    for castable in known.values():
        castable.defence = {}
        castable.begins_in = NOTHING
        castable.opens = [(NOTHING, NOTHING)]
        out.append(castable)
    for castable in out:
        castable.taken = None
        castable.state_view = castable.face_target_state = castable.push_target_state = None
        castable.counter_views = castable.counter_moves = None
        # The damage tables give a boost to the caster whoever its mask names: the rows carry the caster's own
        castable.buffs = []
        castable.recasts = None
    return out


def _left_by(castables, ap):
    """[[what stands once the turn is over], ...] for the turns of one cast, then for those of two."""
    def cast(castable, known, marks, brief, room, locked):
        if castable.spell_id not in locked and cast_cost(castable, 0) <= room and any(needs <= known and not forbids & known
                                                  for needs, forbids in castable.opens):
            for aim in castable.defence.values():
                view = aim.at(known, marks)
                yield ((known - view.takes) | view.gives, (marks - view.unmarks) | view.marks,
                       (brief - view.gives - view.takes) | view.brief,
                       room - cast_cost(castable, 0) + view.ap + sum(
                           boost['min'] for boost in view.boosts if boost['stat'] == 'ap'), locked | view.locks)

    givers = [castable for castable in castables if _gives(castable)]
    one = [(left, number) for number, castable in enumerate(givers)
           for left in cast(castable, NOTHING, NOTHING, NOTHING, ap, NOTHING)]
    two = [left for before, number in one for other, castable in enumerate(givers)
           if other != number or castable.limit != 1 for left in cast(castable, *before)]
    return [{known - brief for known, _marks, brief, _room, _locked in turns} for turns in ([left for left, _number in one], two)]


def turn_starts(castables, ap):
    """What the turn before leaves standing for each state a cast needs: what every shortest way to it leaves, one or two casts; a state no cast gives from nothing is taken alone."""
    needed = {needs for castable in castables for needs, _forbids in castable.opens} - {NOTHING}
    begun = frozenset().union(*(castable.begins_in for castable in castables))
    turns = _left_by(castables, ap) if needed else []
    starts = []
    for needs in sorted(needed, key=sorted):
        ways = next((found for found in ([left for left in turn if needs <= left] for turn in turns) if found), ())
        if needs & begun:
            ways = [needs]
        if ways and frozenset.intersection(*ways) not in starts:
            starts.append(frozenset.intersection(*ways))
    return [Standing(known=states, assumed=states) for states in starts]


def listed_apart(char_class, char_level, game_version, stats, levels=None, counted=frozenset(),
                 steals=False):
    """(rows kept out of the total with the group they are listed in, {reason: rows only a summon or an enemy gets})."""
    listed, left_out = [], {}
    for entry in defense_rows(game_version).get(char_class, []):
        if char_level < entry['levels'][0]:
            continue
        level_index = _chosen_level(levels, Spell(entry['name'], entry['levels'], None), char_level)
        seen = set()
        for rows in entry['rows'][level_index].values():
            for row in rows.get('normal') or []:
                reason = row.get('apart')
                key = json.dumps({name: value for name, value in row.items() if name != 'times'},
                                 sort_keys=True)
                if (key in seen or (not reason and row['kind'] in HEALS | SHIELDS)
                        or (steals and reason == STEAL)
                        or (entry['spell_id'], row['kind'], row['min'], row['max']) in counted):
                    continue
                seen.add(key)
                if reason in LEFT_OUT:
                    left_out[reason] = left_out.get(reason, 0) + 1
                    continue
                group = (LISTED_AS.get(reason, 'conditional') if reason
                         else LISTED_KIND.get(row['kind'], 'protection'))
                hp, shield = row_worth(row, stats, char_level, game_version)
                listed.append({'spell': entry['name'], 'spell_id': entry['spell_id'],
                               'group': group, 'reason': reason, 'kind': row['kind'],
                               'min': row['min'], 'max': row['max'], 'hp': hp, 'shield': shield})
    return listed, left_out


def _search(tally, spells, ap, game_version):
    """(points, names) of the best order of casts: branch and bound on what the tally counts, each guess taken off; the same turns with the casts that land nothing never running out bound it."""
    costs = [cast_cost(spell, 0) for spell in spells]
    nets = [cost - back for cost, back in zip(costs, tally.most_ap)]
    grows = [bool(getattr(spell, 'cost_growth', 0)) for spell in spells]
    partners = _variant_partners(spells, game_version)
    hope = functools.lru_cache(maxsize=None)(tally.hope)
    endless = [net > 0 and not grown and not any(aim.rows for aim in spell.defence.values())
               for spell, net, grown in zip(spells, nets, grows)]
    landing = [place for place, spell in enumerate(spells) if any(aim.rows for aim in spell.defence.values())]
    cheapest_first = sorted(range(len(spells)), key=costs.__getitem__)
    lockable = {arg for spell in spells for aim in spell.defence.values()
                for _mine, _theirs, op, arg in aim.ops if op == 'lock'}
    lockable = [spell.spell_id in lockable for spell in spells]
    exact, ceilings, options = ({}, {}), ({}, {}), {}

    @functools.lru_cache(maxsize=None)
    def open_casts(casts, left):
        """The casts left to each spell once those out of reach of this AP, with all the others give back, are gone."""
        payers = [(cost, net * times) for cost, net, times in zip(costs, nets, casts) if net < 0 and times]
        while any(cost <= left for cost, _back in payers):
            paid = [payer for payer in payers if payer[0] <= left]
            payers = [payer for payer in payers if payer[0] > left]
            left -= sum(back for _cost, back in paid)
        return tuple(0 if cost > left else times if grown or net <= 0 else min(times, left // net)
                     for times, cost, net, grown in zip(casts, costs, nets, grows))

    @functools.lru_cache(maxsize=None)
    def without(place, casts, loose):
        """The casts left once this one is cast, its variant gone with it."""
        after = list(casts)
        if not (loose and endless[place]):
            after[place] -= 1
        for other in partners.get(place, ()):
            if not (loose and (endless[place] or endless[other])):
                after[other] = 0
        return tuple(after)

    @functools.lru_cache(maxsize=None)
    def steps(known, marks):
        """The steps of the tally, of the casts that never run out the cheapest of those alike."""
        out, alike = [], {}
        for place, *step in tally.steps(spells, known, marks):
            if not endless[place] or lockable[place]:
                out.append((place, *step))
            elif step[1] or (known, marks) != tuple(step[3:]):
                step = tuple(step)
                alike[step] = min(place, alike.get(step, place), key=costs.__getitem__)
        return out + [(place,) + step for step, place in alike.items()]

    @functools.lru_cache(maxsize=None)
    def ahead(left, casts, known, marks):
        """No fewer points than these casts land when some never run out: each boost is counted as it is raised, on every cast still open, and forgotten."""
        top = 0.0
        if checkpoint():
            return top
        if any(casts[place] for place in landing):
            for place, points, boosts, back, known_after, marks_after in steps(known, marks):
                if not casts[place]:
                    continue
                room = left - (cast_cost(spells[place], limits[place] - casts[place]) if grows[place] else costs[place])
                if room < 0:
                    continue
                still = open_casts(without(place, casts, True), room + back)
                top = max(top, points + tally.worth(((boost, 1) for boost in boosts), still)
                          + ahead(room + back, still, known_after, marks_after))
        return top

    def options_at(place, held):
        """The options of the tally that change something, with what stands once no cast is locked, none when the cast is not allowed."""
        if not tally.allows(spells[place], held):
            return []
        return [(points, gained, stands, stands._replace(locked=NOTHING) if stands.locked else stands)
                for points, gained, stands in tally.options(spells[place], held)
                if points or stands != held or gained > costs[place]]

    @functools.lru_cache(maxsize=None)
    def options_of(left, casts, held, loose):
        out, reached = {}, {}
        for place in cheapest_first:
            times = casts[place]
            if not times:
                continue
            room = left - (cast_cost(spells[place], limits[place] - times) if grows[place] else costs[place])
            if room < 0:
                continue
            found = options.get((place, held))
            if found is None:
                found = options[(place, held)] = options_at(place, held)
            if not found:
                continue
            after = without(place, casts, loose)
            for points, gained, stands, unlocked in found:
                if loose and endless[place]:
                    # Where a cheaper one of the casts that never run out already leads
                    if reached.get((points, stands), -1) >= room + gained:
                        continue
                    reached[points, stands] = room + gained
                free = after if not stands.locked else tuple(
                    0 if spell.spell_id in stands.locked else times for spell, times in zip(spells, after))
                still = open_casts(free, room + gained)
                stands = tally.still_read(still, unlocked)
                key = room + gained, still, stands
                if key not in out or out[key][1] < points:
                    bound = (tally.worth(stands.boosts, still) + ahead(room + gained, still, stands.known, stands.marks)
                             if loose and tally.few else hope(*key))
                    out[key] = points + bound, points, place
        return sorted((found + key for key, found in out.items()), key=itemgetter(0), reverse=True)

    def best(left, casts, held, need, loose):
        """(points, order) when they beat what is needed, else (a bound not above it, None)."""
        key = left, casts, held
        known, ceiling = exact[loose], ceilings[loose]
        if key in known:
            return known[key]
        if ceiling.get(key, float('inf')) <= need:
            return ceiling[key], None
        stopped = checkpoint()
        if not loose and not stopped:
            most, _order = best(left, open_casts(tuple(
                limit if free and (times or not shut) else times
                for times, limit, free, shut in zip(casts, limits, endless, lockable)), left), held, need, True)
            if most <= need + LEAST_GAIN:
                ceiling[key] = most
                return most, None
        top, order, missed = tally.at_rest(held), (), float('-inf')
        for bound, points, place, room, after, stands in options_of(left, casts, held, loose):
            if bound <= max(top, need) + LEAST_GAIN:
                missed = max(missed, bound)
                break
            later, rest = best(room, after, stands, max(top, need) - points, loose)
            if rest is None:
                missed = max(missed, points + later)
            elif points + later > top:
                top, order = points + later, (place,) + rest
            if checkpoint():
                break
        if top <= need:
            ceiling[key] = max(top, missed)
            return ceiling[key], None
        known[key] = top, order
        return known[key]

    most = ap - sum(net * (spell.limit or MAX_CASTS) for spell, net in zip(spells, nets) if net < 0)
    limits = [spell.limit or (most // net if net > 0 else MAX_CASTS) for spell, net in zip(spells, nets)]
    casts = open_casts(tuple(limits), ap)
    tally.bound(spells, casts)
    points, order = 0.0, ()
    for held in tally.starts():
        guessed = len(held.assumed) * COST_OF_A_GUESS
        found, chosen = best(ap, casts, held, points + guessed, False)
        if chosen is not None and found - guessed > points:
            points, order = found - guessed, chosen
    return points, [spells[place].name for place in order]


def _played(tally, names, by_name, ap):
    """(points with each guess taken off, ((cast, castable, what stood), ...)) of the casts in this order at their best aims and start, None when one cannot be cast or paid."""
    castables = [by_name[name] for name in names]
    costs = [cast_cost(castable, names[:place].count(castable.name)) for place, castable in enumerate(castables)]

    @functools.lru_cache(maxsize=None)
    def rest(place, held, left):
        if place == len(names):
            return (0.0, ()) if tally.at_rest(held) == 0.0 else None
        castable = castables[place]
        left -= costs[place]
        if left < 0 or not tally.allows(castable, held):
            return None
        best = None
        for hp, shield, gained, aim, after in tally.outcomes(castable, held):
            later = rest(place + 1, after, left + gained)
            if later is None:
                continue
            points = hp + shield + later[0]
            if aim:
                points -= tally.guessed(castable.defence[aim].at(held.known, held.marks), held) * COST_OF_A_GUESS
            if best is None or points > best[0]:
                cast = {'spell': castable.name, 'spell_id': castable.spell_id, 'hp': hp, 'shield': shield,
                        'ap': costs[place], 'ap_back': gained, 'aim': aim if hp + shield or aim == 'enemy' else None}
                best = points, ((cast, castable, held),) + later[1]
        return best

    found = [(turn[0] - len(held.assumed) * COST_OF_A_GUESS, turn[1])
             for held in tally.starts() for turn in [rest(0, held, ap)] if turn is not None]
    return max(found, key=itemgetter(0)) if found else None


def _assumed(tally, turn, game_version):
    """The caster states the turn takes for granted, name None for one the client keeps to itself: the turn before left them, or the client's card implies them."""
    out = {}

    def take(states, spell, why):
        for state in sorted(states):
            out.setdefault(state, {'state': state, 'name': state_name(state, game_version), 'spell': spell,
                                   'why': why})

    began = turn[0][2].assumed if turn else NOTHING
    for cast, castable, held in turn:
        used = tally.opening(castable, held) & held.assumed
        if used:
            take(used, cast['spell'], 'needed')
            take(began - used, cast['spell'], 'with')
        if cast['aim'] and cast['hp'] + cast['shield']:
            rows = castable.defence[cast['aim']].at(held.known, held.marks).faces[0]
            take(NOTHING.union(*(row.get('by_card') or () for row, _anew in rows)) - held.lost, cast['spell'], 'card')
    return list(out.values())


def _rows_counted(turn):
    """{(spell id, kind, min, max)} of the rows the turn counted."""
    return {(cast['spell_id'], row['kind'], row['min'], row['max']) for cast, castable, held in turn
            if cast['aim'] for face in castable.defence[cast['aim']].at(held.known, held.marks).faces
            for row, _anew in face or ()}


def _not_counted(char_class, char_level, game_version, levels):
    """{why: the spells whose steps the total leaves out}: random draws, AP given back on a test nothing here answers, and what the generator cut."""
    out = {'by_chance': [], 'ap_on_condition': []}
    for entry in defense_rows(game_version).get(char_class, []):
        if char_level < entry['levels'][0]:
            continue
        level_index = _chosen_level(levels, Spell(entry['name'], entry['levels'], None), char_level)
        for why, spells in out.items():
            if why in entry and entry[why][level_index]:
                spells.append({'spell': entry['name'], 'spell_id': entry['spell_id']})
    for why, spells in _generated(game_version)['cut'].get(char_class, {}).items():
        out[why] = [{'spell': name, 'spell_id': spell_id} for spell_id, name in spells]
    return out


def _rules_and_steal_share(game_version):
    """(combat rules, share of the damage a steal heals), None for a version without rows or a sourced rule, the share None where it is not known."""
    rules = combat_rules.load_rules(game_version) if defense_rows(game_version) else None
    if rules is None or combat_rules.UNKNOWN in (rules.field('heal_stages'), rules.field('shield_rules')):
        return None
    share = rules.field('steal_heal_share')
    return rules, None if share == combat_rules.UNKNOWN else share


def may_assume_states(char_class, char_level, game_version):
    """Whether the class has a defensive cast that needs a state, which the turn before may have left."""
    return any(needs for castable in _class_casts(char_class, char_level, game_version, False, None, None, True)
               for needs, _forbids in castable.opens)


def turn_before_the_search(stats, char_class, char_level, game_version):
    """best_defensive_turn without its casts: the rows listed apart, a few of which the search may still count."""
    found = _rules_and_steal_share(game_version)
    if found is None:
        return None
    _rules, share = found
    stats = dict(dict.fromkeys(READ_STATS, 0), **stats)
    listed, _left_out = listed_apart(char_class, char_level, game_version, stats, steals=bool(share))
    return {'hp': 0, 'shield': 0, 'casts': [], 'assumed': (), 'ap_back': 0, 'steals': {'counted': bool(share)},
            'apart': listed}


def best_defensive_turn(stats, char_class, char_level, game_version, ap, crit=False, levels=None,
                        modifiers=None, standing=None):
    """The turn of most HP restored plus shield points on the caster, None for a version without rows or a sourced rule."""
    found = _rules_and_steal_share(game_version)
    if found is None:
        return None
    rules, share = found
    stats = dict(dict.fromkeys(READ_STATS, 0), **stats)
    known = _class_casts(char_class, char_level, game_version, crit, levels, modifiers, bool(share))
    starts = turn_starts(known, ap)
    spells = _useful(known, incurable_states(game_version))
    tally = Tally(spells, stats, char_level, game_version, share, starts, standing)
    by_name = {castable.name: castable for castable in spells}

    # The turn found with no cap is the best one when the cap takes nothing from it
    points, turn, names = float('-inf'), (), []
    for tally.capped in (False, True):
        total, order = _search(tally, spells, ap, game_version)
        capped, tally.capped = tally.capped, True
        played = _played(tally, order, by_name, ap)
        if not checkpoint() or played[0] > points:
            (points, turn), names = played, order
        if capped or points >= total - LEAST_GAIN:
            break
    unfinished = checkpoint()
    for fewer in (list(chosen) for size in range(len(names))
                  for chosen in itertools.combinations(names, size)):
        if checkpoint():
            break
        found = _played(tally, fewer, by_name, ap)
        if found is not None and found[0] >= points - LEAST_GAIN:
            turn = found[1]
            break
    casts = [cast for cast, _castable, _held in turn]
    listed, left_out = listed_apart(char_class, char_level, game_version, stats, levels,
                                    _rows_counted(turn), bool(share))
    hp = sum(cast['hp'] for cast in casts)
    return {'hp': hp, 'shield': sum(cast['shield'] for cast in casts),
            # A heal restores lost HP only: the turn supposes the caster has lost this much
            'missing_hp': hp, 'unfinished': unfinished, 'casts': casts,
            'assumed': _assumed(tally, turn, game_version),
            'ap_back': sum(cast['ap_back'] for cast in casts),
            'not_counted': _not_counted(char_class, char_level, game_version, levels),
            'steals': {'counted': bool(share), 'share': share, 'why_not': None if share else 'heal_share_unknown'},
            'apart': listed, 'left_out': left_out,
            'rules': rules.key()}
