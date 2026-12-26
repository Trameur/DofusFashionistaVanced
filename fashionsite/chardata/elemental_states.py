# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Huppermage elemental states, combinations and stat steals."""

import copy

from fashionistapulp.dofus_constants import DAMAGE_TYPE_TO_MAIN_STAT

from chardata.card_hand import with_hand_raise

# Key for the target's elemental state in the turn's caster states.
ELEMENTS = 'elements'
# After an unknown state, casts use no state and make no combination.
UNSURE = -1
NO_STEAL = (None, 0)
# (state, combinations made, combinations still boosting a spell, stat stolen). State 0 means no state.
START = (0, frozenset(), 0, NO_STEAL)


def read_elements(castable, table, level_index):
    """Attach the spell's state changes and effects to its cast data."""
    spell_id = castable.spell_id
    moves, reads = (table[key].get(spell_id) for key in ('moves', 'reads'))
    moves, reads = moves and moves[level_index], reads and reads[level_index]
    raises = table['raises'].get(spell_id)
    if not (moves or reads or raises):
        return
    castable.elements = {'moves': moves, 'reads': reads, 'raises': raises,
                         'made': [(entry['power'], entry['taken']) for entry in table['combinations']],
                         'names': [entry['name'] for entry in table['combinations']]}


def changes_element(castable):
    """Whether the cast changes an existing target state."""
    moves = (getattr(castable, 'elements', None) or {}).get('moves')
    return bool(moves) and moves[0] is None


def reads_element(castable):
    elements = getattr(castable, 'elements', None) or {}
    return bool(elements.get('reads') or elements.get('raises'))


def can_be_made(castable, now):
    """A cast that changes the target's state needs a known state."""
    return not changes_element(castable) or now[0] > 0


def after_cast(castable, now):
    elements = getattr(castable, 'elements', None)
    if not elements:
        return now
    place, made, raising, stolen = now
    if elements['reads'] and elements['reads'].get('steals') and place > 0:
        stolen = tuple(elements['reads']['steals'][place - 1])
    if elements['raises']:
        raising = 0
    if elements['moves'] and place != UNSURE:
        place, combined = elements['moves'][place]
        made = made.union(combined)
        raising += len(combined)
    return place, made, raising, stolen


def combined_by(castable, now):
    moves = (getattr(castable, 'elements', None) or {}).get('moves')
    return moves[now[0]][1] if moves and now[0] != UNSURE else []


def lift_at(combinations, now):
    """Return (Power, target damage multiplier, stat stolen). Each combination counts once."""
    taken = 1.0
    for one in sorted(now[1]):
        taken *= combinations[one][1] / 100.0
    return sum(combinations[one][0] for one in now[1]), taken, now[3]


def lift_stats(lift):
    """Return {stat: value} for the state bonuses."""
    power, _taken, (stat, value) = lift
    stats = {'pow': power}
    if stat:
        stats[stat] = value
    return stats


def face_at(castable, now):
    """Return ('state', target state), ('raise', damage bonus) or None."""
    elements = getattr(castable, 'elements', None) or {}
    if elements.get('reads'):
        return ('state', max(now[0], 0))
    if elements.get('raises'):
        return ('raise', raise_at(castable, now[2]))
    return None


def raise_at(castable, combinations):
    raises = castable.elements['raises']
    return raises['damage'] * min(combinations, raises['most'])


def as_face(castable, face):
    """Apply the target state or state bonus to a cast."""
    kind, value = face
    if kind == 'raise':
        kept = with_hand_raise(castable, value)
        kept.hand_raise, kept.element_raise = 0, value
        return kept
    kept = copy.copy(castable)
    reads = castable.elements['reads']
    wanted = reads['hits'][value - 1].lower() if value else None
    kept.plain_alternatives, kept.crit_alternatives = (
        [alternative for alternative in alternatives if all(row.element == wanted for row in alternative)]
        for alternatives in (castable.plain_alternatives, castable.crit_alternatives))
    kept.alternatives = kept.crit_alternatives if kept.crit else kept.plain_alternatives
    kept.hits = kept.alternatives[0] if kept.alternatives else []
    if value and reads.get('steals'):
        # The stat steal applies before damage from the same cast.
        stat, stolen = reads['steals'][value - 1]
        kept.bonus_stats = dict(castable.bonus_stats or {})
        kept.bonus_stats[stat] = kept.bonus_stats.get(stat, 0) + stolen
    return kept


def faces_to_land(castable):
    """Return the possible ('state', state) pairs for a cast, or one ('raise', 0) pair."""
    if castable.elements['reads']:
        return [('state', place + 1) for place in range(len(castable.elements['reads']['hits']))]
    return [('raise', 0)]


def most_lift(combinations, spells):
    """Maximum stat gain from combinations and a steal."""
    steals = [amount for spell in spells if reads_element(spell)
              for _stat, amount in (spell.elements['reads'] or {}).get('steals') or ()]
    return sum(power for power, _taken in combinations) + max(steals, default=0)


def combinations_of(spells):
    return next((spell.elements['made'] for spell in spells if getattr(spell, 'elements', None)), None)


def elements_by_cast(spells, order):
    """Return target states before each cast and at turn end, or None for a class without them."""
    if combinations_of(spells) is None:
        return None
    by_name = {spell.name: spell for spell in spells}
    found = [START]
    for name, _damage in order or []:
        found.append(after_cast(by_name.get(name), found[-1]))
    return found


def add_elements(buffed, spells, found, place):
    if found is not None:
        for stat, value in lift_stats(lift_at(combinations_of(spells), found[place])).items():
            buffed[stat] = buffed.get(stat, 0) + value
    return buffed


class ElementCeilings(object):
    """Damage bounds for casts with elemental states.
    Each worth entry gives base damage, damage per stat point and the maximum state bonus."""

    def __init__(self, spells, costs, limits, caps, copies, tracked, blockers, waits, held_back, worth, room):
        self.spells, self.costs, self.limits, self.caps, self.copies = spells, costs, limits, caps, copies
        self.tracked, self.blockers, self.waits = tracked, blockers, waits
        self.held_back, self.worth, self.room = held_back, worth, room
        self.combinations = combinations_of(spells)
        powers = sorted((power for power, _taken in self.combinations), reverse=True)
        self.points = [sum(powers[:made]) for made in range(len(powers) + 1)]
        self.hurting = [one for one, (_power, taken) in enumerate(self.combinations) if taken != 100]
        self.hurts = self.combinations[self.hurting[0]][1] / 100.0 if self.hurting else 1.0
        self.moves = [(getattr(spell, 'elements', None) or {}).get('moves') for spell in spells]
        # Map a state-applying cast to whether combinations leave a state or raise damage taken.
        self.movers = {index: (any(made and left for left, made in moves),
                               any(one in self.hurting for _left, made in moves for one in made))
                       for index, moves in enumerate(self.moves)
                       if moves and moves[0] is not None and moves[0][0] > 0}
        self.drains = {index: (None, max(amount for _stat, amount in spell.elements['reads']['steals']))
                       for index, spell in enumerate(spells)
                       if reads_element(spell) and (spell.elements['reads'] or {}).get('steals')}
        self.raised = {index: spell.elements['raises']['most'] for index, spell in enumerate(spells)
                       if reads_element(spell) and spell.elements['raises']}
        self.read = [self._characteristics(spell) for spell in spells]
        self.kept = {}

    @staticmethod
    def _characteristics(spell):
        """Return the stats used by the hits, or None if unknown."""
        if not getattr(spell, 'is_spell', True) or (getattr(spell, 'elements', None) or {}).get('reads'):
            return None
        return {DAMAGE_TYPE_TO_MAIN_STAT.get(row.element) for alternative in spell.alternatives for row in alternative}

    def fits(self):
        return (len(self.hurting) <= 1 and self.hurts >= 1.0
                and all(self.costs[index] > 0 for index in set(self.movers) | set(self.tracked) | set(self.drains))
                and all(self.copies[index] == 1 for index in tuple(self.drains) + tuple(self.raised))
                and not set(self.tracked).intersection(tuple(self.drains) + tuple(self.raised)))

    def ceiling(self, left, combo, now):
        place, made, raising, stolen = now
        return self._from(left, combo, min(place, 1), len(made), any(one in self.hurting for one in made),
                          raising, stolen)

    def _from(self, left, combo, place, made, hurt, raising, stolen):
        key = (left, combo, place, made, hurt, raising, stolen)
        found = self.kept.get(key)
        if found is not None:
            return found
        scale = self.hurts if hurt else 1.0
        found = scale * self._others(combo, made, stolen, raising)[left]
        values, kinds = self._steps(combo, made, stolen)
        if place == 1 and not stolen[1]:
            for index, steal in self.drains.items():
                rest = left - self.costs[index]
                if rest >= 0 and self._open(index, combo):
                    found = max(found, scale * values[index] + self._from(
                        rest, combo, 1, made, hurt, raising, steal))
        for position, index in enumerate(self.tracked):
            rest = left - self.costs[index]
            if rest < 0 or index in self.waits and place != 1 or not self._open(index, combo, position):
                continue
            grown = combo[:position] + (min(combo[position] + 1, self.caps[index]),) + combo[position + 1:]
            if index in self.movers and place >= 0:
                continue
            moves = self.moves[index]
            after = place if moves is None or place < 0 else min(max(left_at for left_at, _made in filter(None, moves)), 1)
            found = max(found, scale * values[index] + self._from(rest, grown, after, made, hurt, raising, stolen))
        if place >= 0:
            for (cost, stays, hurting, position), value in kinds.items():
                rest = left - cost
                if rest < 0:
                    continue
                grown = combo if position is None else (
                    combo[:position] + (min(combo[position] + 1, self.caps[self.tracked[position]]),) + combo[position + 1:])
                if place == 0 or position is not None:
                    found = max(found, scale * value + self._from(rest, grown, 1, made, hurt, raising, stolen))
                if place == 1:
                    found = max(found, scale * value + self._from(
                        rest, grown, 1 if stays else 0, min(made + 1, len(self.combinations)),
                        hurt or hurting, raising + 1, stolen))
        self.kept[key] = found
        return found

    def _open(self, index, combo, position=None):
        if index in self.held_back or any(
                count and other in self.blockers[index] for other, count in zip(self.tracked, combo)):
            return False
        return position is None or not self.limits[index] or combo[position] < self.limits[index]

    def _value(self, combo, index, points, stolen, raised=0.0):
        base, point, raise_worth = self.worth[combo][index]
        stat, amount = stolen
        read = self.read[index]
        if amount and (stat is None or read is None or stat in read):
            points = points + amount
        return base + point * points + raise_worth * raised

    def _steps(self, combo, made, stolen):
        """Return damage bounds by cast and by (AP, leaves state, raises damage taken, tracked position)."""
        key = ('steps', combo, made, stolen)
        found = self.kept.get(key)
        if found is None:
            points = self.points[made]
            values = {index: self._value(combo, index, points, stolen)
                      for index in set(self.movers) | set(self.drains) | set(self.tracked)}
            kinds = {}
            for index, (stays, hurting) in self.movers.items():
                position = self.tracked.index(index) if index in self.tracked else None
                if self._open(index, combo, position):
                    kind = (self.costs[index], stays, hurting, position)
                    kinds[kind] = max(kinds.get(kind, 0.0), values[index])
            found = self.kept[key] = values, kinds
        return found

    def _others(self, combo, made, stolen, raising):
        """Return the damage bound for casts that change no state, indexed by AP."""
        share = min(raising, max(self.raised.values(), default=0))
        key = ('others', combo, made, stolen, share)
        bound = self.kept.get(key)
        if bound is None:
            bound = [0.0] * (self.room + 1)
            points = self.points[made]
            for index, worth in enumerate(self.worth[combo]):
                if index in self.drains or index in self.tracked or not any(worth) or not self._open(index, combo):
                    continue
                value = self._value(combo, index, points, stolen,
                                    share / float(self.raised[index]) if index in self.raised else 0.0)
                cost = self.costs[index]
                for _copy in range(self.copies[index]):
                    for left in range(self.room, cost - 1, -1):
                        bound[left] = max(bound[left], bound[left - cost] + value)
            self.kept[key] = bound
        return bound
