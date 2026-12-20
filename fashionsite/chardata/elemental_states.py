# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The elemental state a turn's casts leave on the target, the combinations they make of two of them and what they steal from it (Huppermage)."""

import copy

from fashionistapulp.dofus_constants import DAMAGE_TYPE_TO_MAIN_STAT

from chardata.card_hand import with_hand_raise

# Marks in a turn's caster states where the target and its combinations stand, as read_elements counts them
ELEMENTS = 'elements'
# A place nothing tells: casts after it are counted on no state, and make no combination
UNSURE = -1
NO_STEAL = (None, 0)
# (place: 0 for no state, the combinations made, how many of them still raise a spell, the characteristic stolen)
START = (0, frozenset(), 0, NO_STEAL)


def read_elements(castable, table, level_index):
    """Hangs on a castable what its cast does to the state of the target and reads in it."""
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
    """Whether the cast only turns a state of the target into another one."""
    moves = (getattr(castable, 'elements', None) or {}).get('moves')
    return bool(moves) and moves[0] is None


def reads_element(castable):
    elements = getattr(castable, 'elements', None) or {}
    return bool(elements.get('reads') or elements.get('raises'))


def can_be_made(castable, now):
    """Whether the cast is counted from there: one changing the state of the target asks for one that is told."""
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
    """[the combinations] this cast makes."""
    moves = (getattr(castable, 'elements', None) or {}).get('moves')
    return moves[now[0]][1] if moves and now[0] != UNSURE else []


def lift_at(combinations, now):
    """(Power, what the damage the target takes is multiplied by, the characteristic stolen) of the combinations made and the steal; a combination made again adds nothing."""
    taken = 1.0
    for one in sorted(now[1]):
        taken *= combinations[one][1] / 100.0
    return sum(combinations[one][0] for one in now[1]), taken, now[3]


def lift_stats(lift):
    """{stat: value} of a lift_at."""
    power, _taken, (stat, value) = lift
    stats = {'pow': power}
    if stat:
        stats[stat] = value
    return stats


def face_at(castable, now):
    """What the cast reads there: the place for one landing the element of the state, else its raise."""
    elements = getattr(castable, 'elements', None) or {}
    if elements.get('reads'):
        return ('state', max(now[0], 0))
    if elements.get('raises'):
        return ('raise', raise_at(castable, now[2]))
    return None


def raise_at(castable, combinations):
    """The base damage this many combinations add to the cast."""
    raises = castable.elements['raises']
    return raises['damage'] * min(combinations, raises['most'])


def as_face(castable, face):
    """The castable as it lands at a face_at."""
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
        # The steal lands before the hit of the same cast
        stat, stolen = reads['steals'][value - 1]
        kept.bonus_stats = dict(castable.bonus_stats or {})
        kept.bonus_stats[stat] = kept.bonus_stats.get(stat, 0) + stolen
    return kept


def faces_to_land(castable):
    """Every face_at of a cast landing the element of a state, the one with no raise for a cast they raise."""
    if castable.elements['reads']:
        return [('state', place + 1) for place in range(len(castable.elements['reads']['hits']))]
    return [('raise', 0)]


def most_lift(combinations, spells):
    """The most characteristic the combinations and a steal can add to a cast."""
    steals = [amount for spell in spells if reads_element(spell)
              for _stat, amount in (spell.elements['reads'] or {}).get('steals') or ()]
    return sum(power for power, _taken in combinations) + max(steals, default=0)


def combinations_of(spells):
    return next((spell.elements['made'] for spell in spells if getattr(spell, 'elements', None)), None)


def elements_by_cast(spells, order):
    """[where the target and its combinations stand at each cast of the order] and at its end, None for a class without elemental states."""
    if combinations_of(spells) is None:
        return None
    by_name = {spell.name: spell for spell in spells}
    found = [START]
    for name, _damage in order or []:
        found.append(after_cast(by_name.get(name), found[-1]))
    return found


def add_elements(buffed, spells, found, place):
    """Adds to the stats what the combinations and steals of elements_by_cast give there."""
    if found is not None:
        for stat, value in lift_stats(lift_at(combinations_of(spells), found[place])).items():
            buffed[stat] = buffed.get(stat, 0) + value
    return buffed


class ElementCeilings(object):
    """No turn lands more than its ceiling: the casts moving what the others are lifted by are taken in order, as often as the AP pays them, and those left land last.

    worth is {casts standing: [(what a cast lands with no lift, what one point of characteristic adds to it, what the most raise adds to it)]}; waits are the casts whose buff asks for a state."""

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
        # {cast leaving a state: whether a combination leaves one too, whether one it makes raises the damage taken}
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
        """The characteristics its hits read, None when nothing tells."""
        if not getattr(spell, 'is_spell', True) or (getattr(spell, 'elements', None) or {}).get('reads'):
            return None
        return {DAMAGE_TYPE_TO_MAIN_STAT.get(row.element) for alternative in spell.alternatives for row in alternative}

    def fits(self):
        """Whether the ceilings read every move the casts make."""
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
        """Whether the cast can still be made beside those standing."""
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
        """({cast: what it lands}, {(AP, whether it leaves a state, whether it can raise the damage taken, its place among those standing): the most such a cast lands})."""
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
        """[the most the casts moving nothing more land] for each AP."""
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
