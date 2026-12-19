# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The resistances a lasting protection leaves on its caster through the opponent's next turn."""

from typing import NamedTuple

from chardata import defense_turn
from chardata.spell_combo import _chosen_level
from chardata.targets import ELEMENTS
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import NEUTRAL, Spell

RAISED = ('resist_percent', 'resist_elements', 'resist_kind')
LOWERED = ('resist_percent_lost', 'resist_kind_lost')
NO_READING = ('hit_reduction', 'damage_reduction', 'received_multiplier', 'damage_shared', 'interception',
              'blow_dodged', 'spell_reflected')
ON_SOMEBODY_ELSE = defense_turn.LEFT_OUT | {'ally'}


class Protection(NamedTuple):
    """One spell's % per element, None where its text leaves the element in doubt, and its critical resistance."""
    spell: str
    spell_id: int
    percent: tuple
    crit_flat: int

    def on(self, build):
        """The build under it, twice when an element is in doubt: without it and with it."""
        most = max(points or 0 for points in self.percent)
        return [build.replace(percent=tuple((held or 0) + (doubt if points is None else points)
                                            for held, points in zip(build.percent, self.percent)),
                              crit_flat=(build.crit_flat or 0) + self.crit_flat)
                for doubt in ((0, most) if None in self.percent else (0,))]


def _raises(row, rules):
    """(% per element, critical resistance) of one row, None when the incoming turn does not read it."""
    if row['min'] != row['max']:
        return None
    against, points = row.get('against'), row['min']
    if row['kind'] == 'resist_kind':
        read = (against == 'critical' and rules.enabled('F')
                and rules.field('crit_flat_on_crit_only') is True)
        return ((0,) * len(ELEMENTS), points) if read else None
    if not rules.enabled('P'):
        return None
    if row['kind'] == 'resist_elements':
        return tuple(None if element == NEUTRAL else points for element in ELEMENTS), 0
    if against != 'all' and against not in ELEMENTS:
        return None
    return tuple(points if against in ('all', element) else 0 for element in ELEMENTS), 0


def _left_by(rows, rules):
    """(% per element, critical resistance) a cast surely leaves for the next turn, None when it leaves none or more than that."""
    if any(row['kind'] in LOWERED and row.get('apart') not in ON_SOMEBODY_ELSE for row in rows):
        return None
    found = [_raises(row, rules) for row in rows
             if row['kind'] in RAISED + NO_READING and not row.get('apart') and row.get('duration')]
    if not found or None in found:
        return None
    percents = [percent for percent, _critical in found]
    return (tuple(None if None in points else sum(points) for points in zip(*percents)),
            sum(critical for _percent, critical in found))


def lasting_protections(char_class, char_level, game_version):
    """[Protection] of the class spells whose rows the incoming turn can read, at the rank the panel lists."""
    rules = load_rules(game_version)
    found = []
    for entry in (defense_turn.defense_rows(game_version) or {}).get(char_class, []) if rules else []:
        if char_level < entry['levels'][0]:
            continue
        by_aim = entry['rows'][_chosen_level(None, Spell(entry['name'], entry['levels'], None), char_level)]
        for aim in ('self', 'enemy'):
            left = _left_by(by_aim.get(aim, {}).get('normal') or [], rules)
            if left is not None:
                found.append(Protection(entry['name'], entry['spell_id'], *left))
                break
    return found
