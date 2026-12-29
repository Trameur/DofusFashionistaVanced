# -*- coding: utf-8 -*-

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

"""Best order of casts in one turn: one target, no positioning."""

import copy
import hashlib
import itertools
import math
import re
from functools import lru_cache
from operator import itemgetter

from django.conf import settings

from fashionistapulp.combat.mitigation import expected_hit, needs_every_roll
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import (AIR, DAMAGE_TYPE_TO_MAIN_STAT, EARTH, FIRE, NEUTRAL,
                                             BaseDamage, NON_ELEMENTAL_HIT_TYPES, WATER,
                                             DamageDigest, Effects, EffectsDigest, Range,
                                             Spell, WEAPON_BASE_BOOST, calculate_damage, get_stat_maximum)
from fashionistapulp.game_versions import main_game
from fashionistapulp.structure import get_current_game_version

from chardata.card_hand import (EMPTY, HAND, asks_an_empty_hand, best_raise, can_hold_straight, hand_after,
                                hand_by_cast, hand_raise, read_hand, with_hand_raise)
from chardata.elemental_states import (ELEMENTS, NO_STEAL, START, ElementCeilings, add_elements, after_cast,
                                       as_face, can_be_made, changes_element, combinations_of, elements_by_cast,
                                       face_at, faces_to_land, lift_at, lift_stats, most_lift, raise_at,
                                       read_elements, reads_element)
from chardata.pushback import pushback_damage
from chardata.removal_marks import (MARK, counters_fed_by, fed_counters, marked_next, read_marks, set_off,
                                    set_off_by_cast, without_idle_removals)
from chardata.spell_buffs import (_buff_amount, _buff_share, _buff_value, _decide_spell_level,
                                  get_damage_spells_for_version, retro_spell_module, touch_spell_module)
from chardata.spell_modifiers import (SpellModifier, base_damage_bonus,
                                      bonus_stats, modified_cast, modified_range, raised_row)
from chardata.spell_variants import variant_of
from chardata.turn_limits import UnfinishedTurn, checkpoint, kept_answer
from chardata.turn_reach import (DEALT_AT, HIT_REACH, MIN_DISTANCE, MIXED, dealt_at_reach,
                                 range_of, received_at_reach, weapon_resisted, within_reach, without_reach)

MAX_CASTS = 8
CEILING_SCORES = 4096
CEILING_MARGIN = 1 + 1e-9
# Units the successive roundings of a hit can add to a raise of its base damage
ROUNDINGS = 6
SINGLE_PRECISION_MARGIN = 1 + 1e-6

# Retro spells that can only hit a summon, with the words of their description
ONLY_HITS_A_SUMMON = {
    'dofus3': {},
    'beta': {},
    'dofus2': {},
    'touch': {},
    'retro': {
        30: 'punir une invocation',        # Osamodas, Fouet
        46: 'aux invocations',             # Enutrof, Desinvocation
        198: 'punissant une invocation',   # Sadida, Sacrifice Poupesque
    },
}
ONLY_HITS_A_SUMMON['touchbeta'] = ONLY_HITS_A_SUMMON['touch']
ONLY_HITS_A_SUMMON['retrobeta'] = ONLY_HITS_A_SUMMON['retro']


def summon_only_spells(game_version):
    """{spell id: words} of the spells that only hit a summon: the version's own entry, then its main game's."""
    return ONLY_HITS_A_SUMMON.get(game_version, ONLY_HITS_A_SUMMON.get(main_game(game_version))) or {}


# Spells whose pushback row ends their late rows, with the words of their description
PUSH_ENDS_THE_LATE_ROWS = {
    'dofus3': {32448: 'retire les effets du sort'},   # Cra, Tyrannical Arrow
    'beta': {32448: 'retire les effets du sort'},
    'dofus2': {},
    'touch': {},
    'retro': {},
}
PUSH_ENDS_THE_LATE_ROWS['touchbeta'] = PUSH_ENDS_THE_LATE_ROWS['touch']
PUSH_ENDS_THE_LATE_ROWS['retrobeta'] = PUSH_ENDS_THE_LATE_ROWS['retro']

# Starting AP, for builds saved without base stats
BASE_AP = 6


def combat_ap(total_ap, game_version, temporix=False):
    """AP of a turn, capped except in Retro and TemporiX."""
    total = total_ap or BASE_AP
    cap = get_stat_maximum(game_version, temporix=temporix).get('AP')
    return min(total, cap) if cap else total


def _run_that_hurts(runs, effects):
    """First run that hits, else the first (Tout ou Rien heals first)."""
    def frappe(run):
        return any(not getattr(effects[index], 'heals', False)
                   and (effects[index].min_dam or effects[index].max_dam)
                   for groupe in run for index in groupe)

    for run in runs:
        if frappe(run):
            return run
    return runs[0]


# Must match itemscraper/get_spells_touch.py
BEST_ELEMENT_LABEL = 'Hit in best element'
# Must match itemscraper/get_spells_retro.py
RANDOM_ELEMENT_LABEL = 'Hit in one random element'
WORST_ELEMENT_LABEL = 'Hit in worst element'
# Must match DRAWN_LABEL in itemscraper/generate_damage_spells.py
DRAWN_LABEL = 'Drawn at random'

# The generator heads the rows of a placed thing; must match PLACED_LABELS there
PLACED_LABEL = re.compile(
    r'^((?:Trap|Glyph|Bomb) (?:damage|heals))(?: - (.+))?$')
# Must match COUNTER_LABEL in itemscraper/generate_damage_spells.py
COUNTER_LABEL = re.compile(r'^Counter \d+[=<>]\d+(?: - .+)?$')
# What the generator names a group the caster lands in a given state
STATE_LABEL = re.compile(r'^State !?\d+(,!?\d+)*$')
# The best-element hit a caster in that state lands in place of the plain one
HELD_STATE_LABEL = re.compile(r'^State (\d+) - %s$' % BEST_ELEMENT_LABEL)


def _groups_headed(aggregates, head):
    """The groups under this label, a held state's with its unnamed element faces."""
    kept, inside = [], False
    for label, indices in aggregates or []:
        inside = label == head or inside and not label and bool(HELD_STATE_LABEL.match(head))
        if inside:
            kept.append((label, indices))
    return kept


def _draw_is_random(aggregates):
    """True when the game draws the face, not the caster."""
    return any(label in (RANDOM_ELEMENT_LABEL, DRAWN_LABEL)
               for label, _indices in (aggregates or []))


def element_runs(aggregates, effects):
    """Runs of (label, indices) groups, each the element faces of one hit."""
    aggregates = [(label, indices) for label, indices in (aggregates or [])
                  if not all(index < len(effects)
                             and effects[index].element.startswith('buff')
                             for index in indices)]
    if len(aggregates) > 1 and aggregates[0][0] == BEST_ELEMENT_LABEL and STATE_LABEL.match(aggregates[-1][0] or ''):
        # All the rows of the other state land together, in place of the run
        aggregates = aggregates[:-1]
    if len(aggregates) < 2:
        return []
    runs = []
    run = []
    seen = set()
    drawn = False
    for label, indices in aggregates:
        hits = [index for index in indices if index < len(effects)
                and not effects[index].element.startswith('buff')]
        if len(hits) != 1 or len(hits) + sum(
                1 for index in indices if index < len(effects)
                and effects[index].element.startswith('buff')) != len(indices):
            return []
        element = effects[hits[0]].element
        # A placed thing or a draw starts its own hit; a draw's faces may share an element
        if (label in (DRAWN_LABEL, WORST_ELEMENT_LABEL) or PLACED_LABEL.match(label or '')
                or (drawn and label) or (element in seen and not drawn)):
            if len(run) > 1:
                runs.append(run)
            run, seen = [], set()
            drawn = label == DRAWN_LABEL
        seen.add(element)
        run.append((label, list(indices)))
    if len(run) > 1:
        runs.append(run)
    return runs


def drawn_buff_faces(aggregates, effects):
    """{row index: faces} of the buff rows that ride one face of a drawn hit."""
    shares = {}
    for run in element_runs(aggregates, effects):
        if run[0][0] not in (RANDOM_ELEMENT_LABEL, DRAWN_LABEL):
            continue
        for _label, indices in run:
            for index in indices:
                if effects[index].element.startswith('buff'):
                    shares[index] = len(run)
    return shares


def picked_buff_faces(aggregates, effects):
    """[(hit rows, buff rows)] of a best-element hit whose every face brings its own buff, else []."""
    for run in element_runs(aggregates, effects):
        faces = [([index for index in indices if not effects[index].element.startswith('buff')],
                  [index for index in indices if effects[index].element.startswith('buff')])
                 for _label, indices in run]
        if run[0][0] == BEST_ELEMENT_LABEL and all(buffs for _hits, buffs in faces):
            return faces
    return []


def _picked_shares(faces, effects, stats):
    """{row index: faces} of picked_buff_faces: 1 on the face these stats land, 0 on the others; an equal share each without stats."""
    if stats is None:
        return {index: len(faces) for _hits, buffs in faces for index in buffs}
    worth = [sum(_row_worth(effects[index], stats, False, True, 1.0) for index in hits)
             for hits, _buffs in faces]
    landed = worth.index(max(worth)) if worth else None
    return {index: int(place == landed)
            for place, (_hits, buffs) in enumerate(faces) for index in buffs}


def buff_shares(aggregates, effects, stats=None):
    """{row index: faces} the value of each buff row riding one face of a hit is split over."""
    return {**drawn_buff_faces(aggregates, effects),
            **_picked_shares(picked_buff_faces(aggregates, effects), effects, stats)}


def settle_buffs(spells, stats):
    """Gives the buff of each best-element hit to the face these stats land."""
    for castable in spells:
        if getattr(castable, 'picked_faces', None):
            castable.settle_buffs(stats)


def _element_alternatives(aggregates, effects):
    """Groups of a best-element spell, or None for a stacking spell."""
    runs = element_runs(aggregates, effects)
    if not runs:
        return None
    chosen = [run for run in runs if run[0][0] != WORST_ELEMENT_LABEL] or runs
    return _run_that_hurts([[set(indices) for _label, indices in run]
                            for run in chosen], effects)


def worst_element_faces(aggregates, effects):
    """Faces of the hit that lands in the caster's worst element, or None."""
    for run in element_runs(aggregates, effects):
        if run[0][0] == WORST_ELEMENT_LABEL:
            return [set(indices) for _label, indices in run]
    return None


def landed_index(castable, totals):
    """Index of the alternative a cast lands: the best one, the least face of a worst-element hit."""
    width = max(getattr(castable, 'worst_faces', 1) or 1, 1)
    picks = [min(range(start, min(start + width, len(totals))),
                 key=lambda index: totals[index])
             for start in range(0, len(totals), width)]
    return max(picks, key=lambda index: totals[index]) if picks else None


def runs_landing_together(aggregates, effects, late_rows=(), waiting_rows=()):
    """Faces of a cast whose two runs both land, one late and one on the cast, else None."""
    runs = [[set(indices) for _label, indices in run]
            for run in element_runs(aggregates, effects)]
    if len(runs) != 2 or len(runs[0]) != len(runs[1]):
        return None
    late_rows = set(late_rows or ())
    waiting_rows = set(waiting_rows or ())
    for run in runs:
        rows = [index for group in run for index in group]
        if (any(index in waiting_rows for index in rows)
                or not all(not getattr(effects[index], 'heals', False)
                           and (effects[index].min_dam or effects[index].max_dam)
                           for index in rows)):
            return None
    late = [all(index in late_rows for group in run for index in group)
            for run in runs]
    instant = [not any(index in late_rows for group in run for index in group)
               for run in runs]
    if not ((late[0] and instant[1]) or (late[1] and instant[0])):
        return None
    if any(effects[min(first)].element != effects[min(second)].element
           for first, second in zip(*runs)):
        return None
    return [first | second for first, second in zip(*runs)]


def _first_group_that_hurts(aggregates, hits):
    """First aggregate group that hits; a heals-only group is the ally half."""
    def frappe(indices):
        return any(not getattr(effect, 'heals', False)
                   for index, effect in hits
                   if index in indices
                   and (effect.min_dam or effect.max_dam))

    for _label, indices in aggregates:
        groupe = set(indices)
        if frappe(groupe):
            return groupe
    return set(aggregates[0][1])


def scored_group_label(digest, effects, waiting_rows=()):
    """Label of the aggregate group the turn scored, or ''."""
    aggregates = getattr(digest, 'aggregates', None)
    if not aggregates or len(aggregates) < 2:
        return ''
    faces = _element_alternatives(aggregates, effects)
    if faces is not None:
        # The element is the stats' pick; a counter heading the run is the turn's assumption
        for label, indices in aggregates:
            if faces and set(indices) == faces[0] and COUNTER_LABEL.match(label or ''):
                return label
        return ''
    hits = [(index, effect) for index, effect in enumerate(effects)
            if not effect.element.startswith('buff')
            and index not in waiting_rows]
    retenu = _first_group_that_hurts(aggregates, hits)
    for label, indices in aggregates:
        if set(indices) == retenu:
            return label
    return ''


def _landed_faces(digest, effects, waiting_rows=()):
    """The faces of a best-element run, each with the rows landing beside it, else None."""
    faces = _element_alternatives(digest.aggregates, effects)
    if not faces:
        return faces
    beside = set(rows_that_always_land(digest, effects, waiting_rows))
    return [set(face) | beside for face in faces]


def rows_that_always_land(digest, effects, waiting_rows=()):
    """Hitting rows outside every group, when the kept group only heals or is one best-element hit."""
    if not digest.aggregates:
        return []
    attente = set(waiting_rows or ())
    hits = [(index, effect) for index, effect in enumerate(effects)
            if not effect.element.startswith('buff') and index not in attente]
    if _element_alternatives(digest.aggregates, effects) is not None:
        if digest.aggregates[0][0] != BEST_ELEMENT_LABEL:
            return []
        return _hitting_row_indexes_outside_every_group(digest.aggregates, hits)
    retenu = _first_group_that_hurts(digest.aggregates, hits)
    dedans = [effect for index, effect in hits
              if index in retenu and (effect.min_dam or effect.max_dam)]
    if not dedans:
        return []
    if any(not getattr(effect, 'heals', False) for effect in dedans):
        return []
    return _hitting_row_indexes_outside_every_group(digest.aggregates, hits)


def _hitting_row_indexes_outside_every_group(aggregates, hits):
    """Hitting rows no aggregate group covers."""
    couvertes = set()
    for _label, indices in aggregates or []:
        couvertes |= set(indices)
    return [index for index, effect in hits
            if index not in couvertes
            and not getattr(effect, 'heals', False)
            and (effect.min_dam or effect.max_dam)]


class WeaponCastable(object):
    """The equipped weapon, cast like a spell but scored as a weapon."""

    is_spell = False
    random_draw = False
    worst_faces = 1
    at_highest_rank = True
    stacks = 1
    spell_id = None
    taken = None
    reach = None

    def __init__(self, weapon, crit=False):
        self.weapon = weapon
        self.name = weapon.name
        self.cost = weapon.ap
        span = getattr(weapon, 'weapon_range', None)
        if span:
            self.reach = span[-1]
        # Retro weapons have no uses per turn
        self.limit = getattr(weapon, 'uses_per_turn', None)
        element = getattr(weapon, 'element_maged', None) or NEUTRAL

        def swing(rows):
            hits = (rows or {}).get(element) or (rows or {}).get(NEUTRAL) or []
            kept = [hit for hit in hits if hit.min_dam or hit.max_dam]
            return [kept] if kept else []

        self.plain_alternatives = swing(weapon.non_crit_hits)
        self.crit_alternatives = swing(weapon.crit_hits)
        self.alternatives = (self.crit_alternatives if crit
                             else self.plain_alternatives)
        self.hits = self.alternatives[0] if self.alternatives else []
        self.crit_rate = getattr(weapon, 'crit_chance', None) or 0
        self.buffs = []

    def buff_deltas(self, count):
        return {}


# Stat each weapon only buff row raises: Weapon Skill's Power, the Retro masteries, the Touch Weapon Skill
WEAPON_ONLY_BOOSTS = {'pow': 'powweap', 'base': WEAPON_BASE_BOOST, 'perweadam': 'perweadam'}


def boosts_the_weapon(spell, weapon):
    """Whether a weapon mastery raises the worn weapon, a WeaponCastable or None."""
    if weapon is None:
        return False
    wanted = spell.weapon_boost['type']
    return wanted is None or wanted == getattr(weapon.weapon, 'weapon_type', None)


def weapon_boosts(game_version, weapon):
    """The masteries any class casts that raise the worn weapon."""
    return [spell for spell in get_damage_spells_for_version(game_version).get('default', [])
            if getattr(spell, 'weapon_boost', None) and boosts_the_weapon(spell, weapon)]


def without_idle_masteries(buff_state, game_version, weapon):
    """The ticked buffs, less the masteries that do not raise the worn weapon."""
    idle = {spell.name for spell in get_damage_spells_for_version(game_version).get('default', [])
            if getattr(spell, 'weapon_boost', None) and not boosts_the_weapon(spell, weapon)}
    return {name: value for name, value in (buff_state or {}).items() if name not in idle}


def buff_stat_of(effect):
    """The stat a buff row raises, None for the glyph and trap buffs a turn skips."""
    parts = effect.element.split('_')
    stat = parts[1]
    if len(parts) > 2:
        return WEAPON_ONLY_BOOSTS.get(stat) if parts[2] == 'weapon' else None
    return 'pow' if stat == 'depow' else stat


class Castable(object):

    is_spell = True
    # DamageTaken the cast puts on the target, filled in by castable_spells
    taken = None
    worst_faces = 1
    # Longest cast range, filled in by castable_spells
    reach = None
    # Set by castable_spells when the range stat lengthens the cast, with its shortest range
    modifiable_range = False
    min_reach = 0

    def __init__(self, spell, level_index, crit, counter_value=None, group=None):
        self.spell = spell
        self.name = spell.name
        self.spell_id = spell.spell_id
        self.cost = spell.ap_cost(level_index)
        counter = getattr(spell, 'counter', None) or None
        self.counter = counter
        moves = (counter or {}).get('moves') or []
        self.counter_moves = moves[level_index] if level_index < len(moves) and moves[level_index] else None
        digest = spell.get_effects_digest()
        off = frozenset()
        if counter_value is not None:
            off = counter_rows_off(counter, counter_value)
            self.cost += counter_ap(counter, counter_value)
            digest = EffectsDigest(digest.non_crit_dams, digest.crit_dams,
                                   [(label, indices) for label, indices in digest.aggregates or []
                                    if not set(indices) <= off])
        if group is not None:
            digest = EffectsDigest(digest.non_crit_dams, digest.crit_dams,
                                   _groups_headed(digest.aggregates, group))
        rows = digest.crit_dams if crit else digest.non_crit_dams
        self.effects = rows[level_index] if level_index < len(rows) else []
        self.every_buff = [effect for index, effect in enumerate(self.effects)
                           if effect.element.startswith('buff') and index not in off]
        waiting_buffs = getattr(spell, 'waiting_buffs', None) or {}
        self.buffs = [effect for index, effect in enumerate(self.effects)
                      if effect.element.startswith('buff') and index not in waiting_buffs
                      and index not in off]
        if counter_value is not None:
            extra = counter_buffs(counter, counter_value, level_index, crit)
            self.every_buff += extra
            self.buffs += extra
        # A drawn face brings its buff with it: the cast lands one of them
        self.buff_faces = {
            id(self.effects[index]): faces for index, faces
            in buff_shares(digest.aggregates, self.effects).items()}
        self.picked_faces = picked_buff_faces(digest.aggregates, self.effects)

        # Rows waiting on something the cast does not do, like a push (Noa)
        waiting_rows = set(getattr(spell, 'conditional', None) or {})
        unread = waiting_rows | off
        together = []
        widths = []

        def landed(effects, late_rows=(), group=None):
            """The damage a cast can land, one list per alternative."""
            hits = [(index, effect) for index, effect in enumerate(effects)
                    if not effect.element.startswith('buff')
                    and index not in unread]
            # Aggregate groups are alternatives, a cast lands one
            groups = runs_landing_together(digest.aggregates, effects,
                                           late_rows, unread)
            if groups is None:
                groups = _landed_faces(digest, effects, unread)
            else:
                together.append(True)
            if groups and group is not None and not any(face & set(group) for face in groups):
                groups = [set(group)]
            worst = worst_element_faces(digest.aggregates, effects)
            if worst and groups is not None:
                chosen = [set()] if groups == worst else groups
                groups = [face | other for face in chosen for other in worst]
                widths.append(len(worst))
            par_paliers = groups is None and bool(digest.aggregates)
            if groups is None and group is not None:
                groups = [set(group)]
            if groups is None:
                groups = ([_first_group_that_hurts(digest.aggregates, hits)]
                          if digest.aggregates else [None])
            # Missing rows are stored as 0 to 0 and would still get flat damage
            out = []
            for wanted in groups:
                kept = [effect for index, effect in hits
                        if (wanted is None or index in wanted)
                        and (effect.min_dam or effect.max_dam)]
                if par_paliers and kept and all(
                        getattr(effect, 'heals', False) for effect in kept):
                    dehors = rows_that_always_land(digest, effects, unread)
                    if dehors:
                        kept = [effects[index] for index in dehors]
                if kept or widths:
                    out.append(kept)
            return out

        def at_level(rows, critical=False, group=None):
            late = getattr(spell, 'delayed', None) or {}
            if critical and getattr(spell, 'delayed_crit', None) is not None:
                late = spell.delayed_crit
            return landed(rows[level_index] if level_index < len(rows) else [],
                          late, group)

        def waiting_at(rows):
            """The rows the cast leaves for later, with what each waits for."""
            effects = rows[level_index] if level_index < len(rows) else []
            return [(effect, (spell.conditional or {})[index])
                    for index, effect in enumerate(effects)
                    if index in waiting_rows and index not in off
                    and (effect.min_dam or effect.max_dam)]

        def late_at(rows, critical=False):
            """The rows that land, but not now, with when each does."""
            effects = rows[level_index] if level_index < len(rows) else []
            when_by_row = getattr(spell, 'delayed', None) or {}
            if critical:
                own = getattr(spell, 'delayed_crit', None)
                if own is not None:
                    when_by_row = own
            return [(effect, when_by_row[index])
                    for index, effect in enumerate(effects)
                    if index in when_by_row and index not in off
                    and (effect.min_dam or effect.max_dam)]

        def late_by_effect(rows, critical=False):
            return {id(effect): when
                    for effect, when in late_at(rows, critical)}

        self.waiting_plain = waiting_at(digest.non_crit_dams)
        self.waiting_crit = waiting_at(digest.crit_dams)
        self.delayed_plain = late_at(digest.non_crit_dams)
        self.delayed_crit = late_at(digest.crit_dams, critical=True)
        # Late rows by identity: an aggregate spell is scored on one group only
        self.late_by_effect = {}
        self.late_by_effect.update(late_by_effect(digest.non_crit_dams))
        self.late_by_effect.update(late_by_effect(digest.crit_dams,
                                                  critical=True))
        # Filled in by castable_spells
        self.pushes = False
        self.push_cells = 0
        self.push_needs_state = None
        self.push_cells_otherwise = 0
        self.push_target_state = None
        self.push_cells_with = self.push_cells_without = 0
        self.gives_target_states = self.takes_target_states = frozenset()
        self.strips_pushback_resist = 0
        self.plain_alternatives = at_level(digest.non_crit_dams)
        self.crit_alternatives = at_level(digest.crit_dams, critical=True)
        # A hit only a critical cast lands: the plain one is a cast for nothing
        self.lands_on_a_critical_only = bool(self.crit_alternatives
                                             and not self.plain_alternatives)
        if self.lands_on_a_critical_only:
            self.plain_alternatives = [[]]
        self.alternatives = (self.crit_alternatives if crit
                             else self.plain_alternatives)
        self.hits = self.alternatives[0] if self.alternatives else []
        self.stacked = bool(digest.aggregates)
        self.counts_both_runs = bool(together)
        self.recast_needs_prey = bool(getattr(spell, 'recast_needs_prey', False))
        self.worst_faces = widths[0] if widths else 1
        rows = digest.non_crit_dams
        self.scored_group = scored_group_label(
            digest, rows[level_index] if level_index < len(rows) else [],
            unread)
        if getattr(spell, 'stacks_on_recast', False) and digest.aggregates:
            ladder = [(label, indices) for label, indices in digest.aggregates
                      if not set(indices) <= waiting_rows]
            self.stack_labels = [label for label, _indices in ladder]
            self.recasts = [(at_level(digest.non_crit_dams, group=indices),
                             at_level(digest.crit_dams, critical=True, group=indices))
                            for _label, indices in ladder[1:]]
        self.late_once = bool(getattr(spell, 'late_once', False))
        if self.late_once:
            self.recasts = [tuple(
                [[effect for effect in alternative if id(effect) not in self.late_by_effect]
                 for alternative in alternatives]
                for alternatives in (self.plain_alternatives, self.crit_alternatives))]
        casting = spell.casting or {}
        crit_rates = casting.get('crit') or []
        self.crit_rate = (crit_rates[level_index]
                          if level_index < len(crit_rates) else 0)
        self.crit = crit
        self.per_turn, self.per_target = [
            casting.get(key, [None] * (level_index + 1))[level_index]
            for key in ('per_turn', 'per_target')]
        self.cooldown = casting.get('cooldown',
                                    [None] * (level_index + 1))[level_index]
        self.limit = cast_limit(self.per_turn, self.per_target, self.cooldown)
        growths = casting.get('ap_growth') or []
        if level_index < len(growths) and growths[level_index]:
            self.cost_growth = growths[level_index]
            growth_caps = casting.get('ap_growth_cap') or []
            if level_index < len(growth_caps) and growth_caps[level_index]:
                self.cost_growth_cap = growth_caps[level_index]
        gains = casting.get('ap_gain') or []
        if level_index < len(gains) and gains[level_index]:
            stacks = casting.get('ap_gain_stack') or []
            stack = stacks[level_index] if level_index < len(stacks) else 0
            if stack:
                # The gain of a cast past the stack only renews the one standing
                self.ap_steps = tuple((gains[level_index] if held < stack else 0, min(held + 1, stack), False)
                                      for held in range(stack + 1))
            else:
                self.ap_gain = gains[level_index]
        # Filled in by castable_spells from the worn items
        self.modifiers = []
        self.bonus_stats = {}
        self.stacks = spell.stacks or 1
        # Drawn by the game: the turn averages the faces
        self.random_draw = _draw_is_random(digest.aggregates)
        (self.needs_states, self.forbids_states, self.gives_states, self.takes_states,
         self.flips_states) = caster_states_at(spell, level_index)

    def settle_buffs(self, stats):
        self.buff_faces = {**self.buff_faces, **{
            id(self.effects[index]): share for index, share
            in _picked_shares(self.picked_faces, self.effects, stats).items()}}

    def buff_deltas(self, count, in_force=False):
        deltas = {}
        capped = min(count, self.stacks)
        for effect in self.every_buff if in_force else self.buffs:
            stat = buff_stat_of(effect)
            if stat is None:
                continue
            scaled_as = effect.element.split('_')[1]
            value = _buff_share(
                _buff_value(self.spell.buff_scaling, scaled_as, capped, _buff_amount(effect)),
                self.buff_faces.get(id(effect), 1))
            if scaled_as == 'depow':
                value = -value
            if value:
                deltas[stat] = deltas.get(stat, 0) + value
        return deltas


CASTER_STATE_KEYS = ('needs', 'forbids', 'gives', 'takes', 'flips')


def caster_states_at(spell, level_index):
    """(needs, forbids, gives, takes, flips) caster states of one spell level, as frozensets."""
    states = getattr(spell, 'caster_states', None) or {}
    out = []
    for key in CASTER_STATE_KEYS:
        levels = states.get(key) or []
        out.append(frozenset(levels[level_index]) if -len(levels) <= level_index < len(levels)
                   else frozenset())
    return tuple(out)


def states_without_weapon(game_version):
    """The caster states no weapon is swung in."""
    if not game_version or main_game(game_version) != 'touch':
        return frozenset()
    return frozenset(touch_spell_module(game_version).TOUCH_STATES_WITHOUT_WEAPON)


def state_buffs_for_version(game_version):
    """{class: {caster state: {stat: value}}} what a state lends its caster the turn a cast puts it on."""
    if main_game(game_version) != 'touch':
        return {}
    return touch_spell_module(game_version).TOUCH_STATE_BUFFS


def without_rows_of_unknown_states(spell, char_level):
    """The spell without the rows counted in a state whose spell a character of this level does not know yet."""
    assumed = getattr(spell, 'assumed_states', None) or {}
    early = {state for state, held in assumed.items() if char_level < held['from_level']}
    if not early:
        return spell
    cut = {row for state in early for row in assumed[state]['rows']}
    out, effects = copy.copy(spell), copy.copy(spell.effects)
    for rows in ('non_crit_ranges', 'crit_ranges', 'elements', 'crit_elements', 'steals', 'heals'):
        found = getattr(effects, rows)
        if found:
            setattr(effects, rows, [entry for row, entry in enumerate(found) if row not in cut])
    out.effects, out.digest = effects, None
    out.assumed_states = {state: held for state, held in assumed.items() if state not in early}
    return out


def assumed_states_relied_on(castable, last):
    """The assumed states a cast is counted in; a buff on the last cast of the turn relies on none."""
    if not castable.is_spell:
        return []
    elements = castable.spell.effects.elements
    return [relied_on for relied_on in (getattr(castable.spell, 'assumed_states', None) or {}).values()
            if not (last and all(str(elements[row]).startswith('buff_') for row in relied_on['rows']))]


def raised_by_assumed_states(stats, spells, char_level, game_version, reach):
    """The stats with what the spells the casts are counted under lend the caster at this reach, the same stats when they lend nothing; the Touch client adds % melee or % ranged to % spell and % weapon damage."""
    if main_game(game_version) != 'touch':
        return stats
    boosts = touch_spell_module(game_version).TOUCH_ASSUMED_STATE_BOOSTS
    lent = {}
    for spell_id in {relied_on['spell_id'] for castable in spells
                     for relied_on in assumed_states_relied_on(castable, False)} & set(boosts):
        ranks = [index for index, level in enumerate(boosts[spell_id]['levels_req']) if level <= char_level]
        for stat, values in boosts[spell_id]['lends'].items():
            if not ranks or stat in DEALT_AT.values() and DEALT_AT.get(reach) != stat:
                continue
            for raised in ('perspedam', 'perweadam') if stat in DEALT_AT.values() else (stat,):
                lent[raised] = lent.get(raised, 0) + values[ranks[-1]]
    return dict(stats, **{stat: (stats.get(stat) or 0) + value for stat, value in lent.items()}) if lent else stats


def relies_on_assumed_states(spells, order):
    """Whether a cast of the turn is counted under a spell already cast."""
    by_name = {castable.name: castable for castable in spells}
    return any(assumed_states_relied_on(by_name[name], index + 1 == len(order))
               for index, (name, _damage) in enumerate(order))


def state_casts_for_version(game_version):
    """{class: [entry]} the casts that land nothing and put on the caster, or take off it, a state its other spells ask for."""
    if main_game(game_version) == 'dofus2':
        from fashionistapulp.dofus_constants_dofus2 import STATE_CASTS
        return STATE_CASTS
    if main_game(game_version) != 'retro':
        return {}
    return retro_spell_module(game_version).RETRO_STATE_CASTS


def forbidden_states(castable, game_version):
    """The caster states this cast is never made in."""
    return (getattr(castable, 'forbids_states', frozenset()) if castable.is_spell
            else states_without_weapon(game_version))


def counter_holds(gates, value):
    """Whether every (sign, value) gate of a caster counter holds at value."""
    return all({'=': value == wanted, '<': value < wanted, '>': value > wanted}[sign]
               for sign, wanted in gates)


def counter_rows_off(counter, value):
    """Row indexes of the faces whose gate fails at value."""
    return frozenset(index for gates, indexes in (counter or {}).get('faces') or ()
                     if not counter_holds(gates, value) for index in indexes)


def counter_ap(counter, value):
    """AP the counter's value adds to the cost."""
    return sum(step for gates, step in (counter or {}).get('ap') or ()
               if counter_holds(gates, value))


def counter_buffs(counter, value, level_index, crit=False):
    """Buff rows of the faces holding at value that the spell's rows do not carry."""
    out = []
    for gates, element, normal, critical in (counter or {}).get('buffs') or ():
        values = critical if crit and critical else normal
        if counter_holds(gates, value) and level_index < len(values):
            span = Range(str(values[level_index]))
            out.append(DamageDigest(span.min_dam, span.max_dam, element))
    return out


def counter_face(counter, value):
    """What the counter's value changes in a cast: the gates of its faces, buffs and AP holding or not."""
    return tuple(counter_holds(entry[0], value) for key in ('faces', 'buffs', 'ap')
                 for entry in (counter or {}).get(key) or ())


def reads_its_counter(castable):
    counter = getattr(castable, 'counter', None) or {}
    return bool(counter.get('faces') or counter.get('buffs') or counter.get('ap'))


def counter_after(moves, value):
    """The counter once a cast's steps apply, each on the value its gates read."""
    for step, gates in moves or ():
        if counter_holds(gates, value):
            value += step
    return value


def _counter_values(counter):
    """One value of each face the counter's gates tell apart, the start one first."""
    wanted = {counter['start']}
    for key in ('faces', 'buffs', 'ap'):
        for entry in counter.get(key) or ():
            wanted.update(value for _sign, value in entry[0])
    low, high = min(wanted) - 1, max(wanted) + 1
    return [counter['start']] + [value for value in range(low, high + 1) if value != counter['start']]


def recast_alternatives(castable, cast):
    """(plain, critical) alternatives of a cast after `cast` earlier ones of the turn, None when it lands like the first."""
    recasts = getattr(castable, 'recasts', None)
    if not recasts or not cast:
        return None
    return recasts[min(cast, len(recasts)) - 1]


def _late_landed(castable, alternatives, stats, critical, multiplier, target=None):
    """(scored, late) of the alternative a cast lands, the one _damage_of takes; on a target, its values there."""
    late = getattr(castable, 'late_by_effect', None) or {}
    later_stats = without_reach(stats)
    totals = []
    landed = []
    for alternative in alternatives or []:
        total = 0.0
        delayed = 0.0
        on_total = 0.0
        on_delayed = 0.0
        for effect in alternative:
            own = later_stats if id(effect) in late else stats
            value = _row_worth(effect, own, critical, castable.is_spell, multiplier)
            total += value
            if id(effect) in late:
                delayed += value
            if target is not None:
                value = _row_worth(effect, own, critical, castable.is_spell, multiplier,
                                   target)
                on_total += value
                if id(effect) in late:
                    on_delayed += value
        totals.append((total, delayed))
        landed.append((on_total, on_delayed))
    pick = landed_index(castable, [total for total, _late in totals])
    if pick is None or totals[pick][0] <= 0:
        return (0.0, 0.0)
    return landed[pick] if target is not None else totals[pick]


def late_taken_back(castable, cast, stats, multiplier, crit=False, game_version=None,
                    target=None):
    """Late damage of the cast before `cast` that a recast of a growing spell removes, else 0."""
    if (not cast or not getattr(castable, 'recasts', None)
            or getattr(castable, 'late_once', False)
            or not getattr(castable, 'late_by_effect', None)):
        return 0.0
    earlier = recast_alternatives(castable, cast - 1)
    if earlier is None:
        earlier = (getattr(castable, 'plain_alternatives', None) or castable.alternatives,
                   getattr(castable, 'crit_alternatives', None))
    plain, critical = earlier
    if crit:
        return _late_landed(castable, critical if castable.crit else plain,
                            stats, True, multiplier, target)[1]
    odds = (crit_chance(getattr(castable, 'crit_rate', 0), stats, game_version)
            if any(critical or ()) else 0)
    late = _late_landed(castable, plain, stats, False, multiplier, target)[1]
    crit_late = (_late_landed(castable, critical, stats, True, multiplier, target)[1]
                 if odds else 0.0)
    return late * (1 - odds) + crit_late * odds


def cast_label(castable, cast):
    """Label of the Stack group a cast after `cast` earlier ones of the turn lands, else the scored group's."""
    labels = getattr(castable, 'stack_labels', None)
    if labels and getattr(castable, 'recasts', None):
        return labels[min(cast, len(labels) - 1)]
    return getattr(castable, 'scored_group', '')


def cast_cost(castable, cast):
    """AP a cast after `cast` earlier ones of the turn costs."""
    cap = getattr(castable, 'cost_growth_cap', None)
    return castable.cost + getattr(castable, 'cost_growth', 0) * (cast if cap is None else min(cast, cap))


def ap_back(castable):
    """AP a cast gives its caster at once, whatever was cast before it; ap_back_by_cast reads the rest."""
    return getattr(castable, 'ap_gain', 0) or 0


def without_buffs(castable):
    """The cast on a target whose state its buffs do not ask for."""
    kept = copy.copy(castable)
    kept.buffs = []
    kept.every_buff = []
    kept.bare = True
    return kept


def ap_steps_by_cast(spells, order):
    """[(AP given back, whether the cast leaves its counted buffs)] along the order."""
    by_name = {spell.name: spell for spell in spells
               if ap_back(spell) or getattr(spell, 'ap_steps', None)}
    place = 0
    out = []
    for name, _damage in order or []:
        castable = by_name.get(name)
        steps = getattr(castable, 'ap_steps', None)
        if not steps:
            out.append((ap_back(castable), False))
            continue
        gained, place, bare = steps[place]
        out.append((gained, bare))
    return out


def ap_back_by_cast(spells, order):
    """[AP each cast of the order gives its caster at once]."""
    return [gained for gained, _bare in ap_steps_by_cast(spells, order)]


def cast_limit(per_turn, per_target, cooldown):
    """Casts one turn on one target allows, None when nothing caps them."""
    limits = [per_turn, per_target]
    # A spell on a cooldown cannot come back the same turn
    if cooldown:
        limits.append(1)
    limits = [limit for limit in limits if limit]
    return min(limits) if limits else None


def apply_spell_modifiers(castable, modifiers):
    """The castable once its worn items' modifiers apply, changed in place."""
    if not modifiers:
        return castable
    (castable.cost, castable.per_turn, castable.per_target,
     castable.cooldown) = modified_cast(castable.cost, castable.per_turn,
                                        castable.per_target, castable.cooldown,
                                        modifiers)
    castable.limit = cast_limit(castable.per_turn, castable.per_target,
                                castable.cooldown)
    castable.bonus_stats = bonus_stats(modifiers)
    castable.modifiers = list(modifiers)
    amount = base_damage_bonus(modifiers)
    if not amount:
        return castable
    # Rows are shared with the spell tables: raise copies
    copies = {}

    def raised(row):
        if id(row) not in copies:
            copies[id(row)] = raised_row(row, amount)
        return copies[id(row)]

    castable.plain_alternatives = [[raised(row) for row in alternative]
                                   for alternative in castable.plain_alternatives]
    castable.crit_alternatives = [[raised(row) for row in alternative]
                                  for alternative in castable.crit_alternatives]
    castable.alternatives = (castable.crit_alternatives if castable.crit
                             else castable.plain_alternatives)
    castable.hits = castable.alternatives[0] if castable.alternatives else []
    if getattr(castable, 'recasts', None):
        castable.recasts = [tuple([[raised(row) for row in alternative]
                                   for alternative in alternatives]
                                  for alternatives in recast)
                            for recast in castable.recasts]
    for name in ('waiting_plain', 'waiting_crit', 'delayed_plain',
                 'delayed_crit'):
        setattr(castable, name, [(raised(row), when)
                                 for row, when in getattr(castable, name)])
    castable.late_by_effect = {
        id(copies[key]) if key in copies else key: when
        for key, when in castable.late_by_effect.items()}
    return castable


def _add_bonus_stats(stats, castable):
    """Adds the stats a worn item gives this one spell, and the trap bonuses to the hit of a trap."""
    for stat, value in (getattr(castable, 'bonus_stats', None) or {}).items():
        stats[stat] = stats.get(stat, 0) + value
    if getattr(castable, 'lands_from_a_trap', False):
        for stat, bonus in (('pow', 'trapdamper'), ('dam', 'trapdam')):
            stats[stat] = stats.get(stat, 0) + (stats.get(bonus) or 0)
    return stats


def _average(damages):
    total = 0
    for damage in damages:
        if damage.heals:
            continue
        total += (damage.min_dam + damage.max_dam) / 2.0
    return total


def _rolls_of(rows):
    """[(chance, row)] of rows the game draws, each at a base damage it can land."""
    out = []
    for row in rows:
        for base, chance in getattr(row, 'drawn', None) or ():
            out.append((chance, BaseDamage(base, base, row.element, row.steals, row.heals)))
    return out


def row_value(rows, stats, critical, is_spell, multiplier, target=None):
    """Mean damage of the rows; on a target, each hit through its version's record."""
    rolls = _rolls_of(rows)
    if rolls:
        return (sum(chance * row_value([roll], stats, critical, is_spell, multiplier, target)
                    for chance, roll in rolls)
                + row_value([row for row in rows if not getattr(row, 'drawn', None)],
                            stats, critical, is_spell, multiplier, target))
    if target is None:
        return (_average(calculate_damage(rows, stats, critical, is_spell)) * multiplier
                * _reach_factor(stats))
    return row_values(rows, stats, critical, is_spell, multiplier, target)[1]


def _reach_factor(stats):
    """What the % Melee or % Ranged Damage of the turn's reach multiplies a hit by."""
    return max(100 + dealt_at_reach(stats), 0) / 100.0


def _dealt_split(stats, is_spell, multiplier, rules, received=0, weapon_received=0):
    """(stats the rolls read, % factors of stage R, % factors after the last stage, factor on the rolls) of the caster's dealt multipliers under this record; received is the % the target resists at the turn's reach, weapon_received the % it resists on a weapon."""
    dealt = []
    after = []
    bare = stats
    key = 'perspedam' if is_spell else 'perweadam'
    place = rules.dealt_place('spell_or_weapon')
    if place != 'X' and stats.get(key):
        bare = dict(stats)
        bare[key] = 0
        (dealt if place == 'R' else after).append(100 + stats[key])
    reached = dealt_at_reach(stats)
    if reached:
        dealt.append(100 + reached)
    resisted = []
    for percent, place in ((weapon_received, rules.weapon_received()),
                           (received, rules.melee_ranged_received())):
        if percent:
            (dealt if place == 'before_final_damage' else resisted).append(100 - percent)
    place = rules.dealt_place('final_damage')
    if place == 'X':
        return bare, tuple(dealt + resisted), tuple(after), multiplier
    if multiplier == final_multiplier(stats):
        factors = [100 + stats.get('final', 0), 100 - stats.get('negfinal', 0)]
    else:
        factors = [round(multiplier * 100, 9)]
    (dealt if place == 'R' else after).extend(factor for factor in factors if factor != 100)
    return bare, tuple(dealt + resisted), tuple(after), 1.0


def row_values(rows, stats, critical, is_spell, multiplier, target):
    """(raw, on the target) mean damage of the rows from one pass; a share of HP has no raw part here."""
    rolls = _rolls_of(rows)
    if rolls:
        found = [(chance, row_values([roll], stats, critical, is_spell, multiplier, target)) for chance, roll in rolls]
        found.append((1, row_values([row for row in rows if not getattr(row, 'drawn', None)],
                                    stats, critical, is_spell, multiplier, target)))
        return tuple(sum(chance * values[part] for chance, values in found) for part in (0, 1))
    rules = getattr(target, 'rules', None) or load_rules(target.version)
    every_roll = needs_every_roll(rules)
    bare, dealt, after, scale = _dealt_split(stats, is_spell, multiplier, rules,
                                             received_at_reach(stats, target),
                                             0 if is_spell else weapon_resisted(target))
    raw = 0
    total = 0.0
    for row in rows:
        if isinstance(row, HpShare):
            total += expected_hit((row.damage(stats),), target.percent_of(row.element), rules,
                                  target.flat_of(row.element, critical))
            continue
        damages = calculate_damage([row], stats, critical, is_spell)
        if not damages or damages[0].heals:
            continue
        damage = damages[0]
        raw += (damage.min_dam + damage.max_dam) / 2.0
        if bare is not stats:
            damage = calculate_damage([row], bare, critical, is_spell)[0]
        rolls = (damage.min_dam * scale, damage.max_dam * scale)
        if every_roll:
            span = abs(int(row.max_dam) - int(row.min_dam))
            if span:
                rolls = [(damage.min_dam + (damage.max_dam - damage.min_dam) * step / span)
                         * scale for step in range(span + 1)]
        total += expected_hit(rolls, target.percent_of(damage.element), rules,
                              target.flat_of(damage.element, critical), dealt, after)
    return raw * multiplier * _reach_factor(stats), total


def hands_of(alternative):
    """[(chance, the rows that land)]; drawn rows land independently here, which is exact for a reader that counts each element apart."""
    hands = [(1.0, [])]
    for row in alternative:
        lands = sum(chance for _base, chance in getattr(row, 'drawn', None) or ())
        if not lands:
            hands = [(chance, rows + [row]) for chance, rows in hands]
            continue
        hit = copy.copy(row)
        hit.drawn = [(base, chance / lands) for base, chance in row.drawn]
        hands = ([(chance * (1 - lands), rows) for chance, rows in hands]
                 + [(chance * lands, rows + [hit]) for chance, rows in hands])
    return hands


def crit_chance(base_rate, stats, game_version):
    """Odds of a critical, 0 to 1."""
    if not base_rate or base_rate < 0:
        return 0.0
    bonus = stats.get('ch', 0) or 0
    if main_game(game_version) == 'retro':
        return 1.0 / retro_critical_x(base_rate, bonus, stats.get('agi', 0) or 0)
    floor = 0 if main_game(game_version) == 'dofus2' else 1
    return min(100, max(floor, base_rate + bonus)) / 100.0


def retro_critical_x(base_rate, bonus, agility):
    """The X of 1/X the Retro client shows as its current critical chance."""
    x = base_rate - max(0, bonus)
    agility = max(0, agility)
    if agility:
        x = min(x, x * math.e * 1.1 / math.log(agility + 12))
    return math.floor(max(x, 2))


def final_multiplier(stats):
    """Final damage %, applied after calculate_damage."""
    multiplier = (100.0 + stats.get('final', 0)) / 100.0
    negative = stats.get('negfinal', 0)
    if negative:
        multiplier = multiplier * (100.0 - negative) / 100.0
    return multiplier


def buffs_in_force(char_class, char_level, game_version, buff_state,
                   levels=None, stats=None):
    """Stat deltas of the ticked buffs, stored as 'n2' or 'c1' (crit, stacks); stats pick the face of a best-element hit."""
    deltas = {}
    for spell, stacks, crit in _ticked_buffs(char_class, char_level,
                                             game_version, buff_state):
        level_index = _chosen_level(levels, spell, char_level)
        castable = Castable(spell, level_index, crit)
        if stats is not None:
            settle_buffs([castable], stats)
        for stat, delta in castable.buff_deltas(stacks, in_force=True).items():
            deltas[stat] = deltas.get(stat, 0) + delta
    return deltas


# Stats a hit, its odds or its pushback read: an ally buff on any other changes no damage
DAMAGE_READ_STATS = frozenset(
    ('str', 'int', 'cha', 'agi', 'pow', 'powweap', 'dam', 'cridam', 'ch', 'final', 'negfinal',
     'pshdam', 'perspedam', 'perweadam')
    + tuple(element + 'dam' for element in (EARTH, FIRE, WATER, AIR, NEUTRAL)))
BOOST_LIMIT = 9999
# Final damage of -100 or less would zero or flip every hit
BOOST_FLOOR = {'final': -99}
_BOOSTABLE = {}


def boostable_stats(game_version):
    """The stats an ally can raise for this version's turn: the ones its buff spells raise at some rank that the damage calculation reads."""
    memo = (game_version, getattr(settings, 'SITE_VERSIONS', {}).get(game_version, ''))
    found = _BOOSTABLE.get(memo)
    if found is None:
        raised = set()
        for spells in get_damage_spells_for_version(game_version).values():
            for spell in spells:
                if getattr(spell, 'weapon_boost', None):
                    continue
                digest = spell.get_effects_digest()
                for rows in (digest.non_crit_dams, digest.crit_dams):
                    for effects in rows:
                        raised.update(buff_stat_of(effect) for effect in effects
                                      if effect.element.startswith('buff'))
        found = _BOOSTABLE[memo] = tuple(sorted(raised & DAMAGE_READ_STATS))
    return found


def read_boosts(game_version, posted):
    """{stat: whole points} of the posted ally boosts: only stats the version's buffs raise and the damage reads, whole numbers within the bounds, zeros dropped."""
    if not isinstance(posted, dict) or not posted:
        return {}
    allowed = boostable_stats(game_version)
    return {stat: posted[stat] for stat in allowed
            if type(posted.get(stat)) is int and posted[stat]
            and BOOST_FLOOR.get(stat, -BOOST_LIMIT) <= posted[stat] <= BOOST_LIMIT}


def stacks_in_force(char_class, char_level, game_version, buff_state):
    """{spell name: stacks} for the buffs the reader ticked."""
    return {spell.name: stacks
            for spell, stacks, _crit
            in _ticked_buffs(char_class, char_level, game_version, buff_state)}


def _ticked_buffs(char_class, char_level, game_version, buff_state):
    """(spell, stacks, crit) per ticked entry, class or shared bucket."""
    if not buff_state:
        return
    by_class = get_damage_spells_for_version(game_version)
    by_name = {spell.name: spell
               for bucket in (by_class.get('default', []),
                              by_class.get(char_class, []))
               for spell in bucket}
    occupied = set()
    for name, value in buff_state.items():
        spell = by_name.get(name)
        if spell is None or not value:
            continue
        crit = str(value)[0] == 'c'
        try:
            stacks = int(str(value)[1:])
        except ValueError:
            continue
        if not stacks or char_level < spell.level_req[0]:
            continue
        variant = variant_of(game_version, getattr(spell, 'spell_id', None))
        if variant is not None:
            if variant in occupied:
                continue
            occupied.add(variant)
        yield without_rows_of_unknown_states(spell, char_level), stacks, crit


def _chosen_level(levels, spell, char_level):
    """Rank to read a spell at: the picked one, else the highest reachable."""
    highest = _decide_spell_level(spell.level_req, char_level)
    wanted = (levels or {}).get(spell.name)
    try:
        wanted = int(wanted)
    except (TypeError, ValueError):
        return highest
    if 0 <= wanted <= highest:
        return wanted
    return highest


class DamageTaken(object):
    """What one cast multiplies the target's damage taken by, from the generated DAMAGE_TAKEN."""

    def __init__(self, entry, level_index):
        self.percent = entry['percent'][level_index]
        self.critical = (entry.get('percent_critical') or entry['percent'])[level_index]
        self.stacks = entry['stacks'][level_index]
        self.ends_on_hit = bool((entry.get('ends_on_hit')
                                 or [False] * (level_index + 1))[level_index])
        self.text = dict(entry.get('text') or {})

    def cap(self):
        return self.stacks or MAX_CASTS

    def weighted(self, odds):
        """The percent one cast puts, a critical one landing at odds."""
        if not odds or self.critical == self.percent:
            return self.percent
        return (1 - odds) * self.percent + odds * self.critical

    def factor(self, odds):
        """What one cast multiplies by, a critical one landing at odds."""
        return self.weighted(odds) / 100.0


def damage_taken_odds(spell, stats, game_version):
    """Odds the cast putting spell's damage taken is a critical one, from the turn's stats."""
    return crit_chance(getattr(spell, 'crit_rate', 0), _add_bonus_stats(dict(stats), spell),
                       game_version)


_DAMAGE_TAKEN_CACHE = {}


def damage_taken_for_version(game_version):
    """{class: [DAMAGE_TAKEN entry]}; Retro carries none."""
    if main_game(game_version) == 'retro':
        return {}
    if game_version in _DAMAGE_TAKEN_CACHE:
        return _DAMAGE_TAKEN_CACHE[game_version]
    if main_game(game_version) == 'touch':
        DAMAGE_TAKEN = touch_spell_module(game_version).TOUCH_DAMAGE_TAKEN
    elif game_version == 'beta':
        from fashionistapulp.dofus_constants_beta import DAMAGE_TAKEN
    elif main_game(game_version) == 'dofus2':
        from fashionistapulp.dofus_constants_dofus2 import DAMAGE_TAKEN
    else:
        from fashionistapulp.dofus_constants import DAMAGE_TAKEN
    kept = DAMAGE_TAKEN
    if main_game(game_version) == 'dofus2':
        # Like its DAMAGE_SPELLS: only the spells a Dofus 2 player can still cast
        from chardata.spell_reference import get_spell_reference
        reference = get_spell_reference('dofus2') or {}
        kept = {}
        for class_name, entries in DAMAGE_TAKEN.items():
            known = {entry.get('id') for entry in reference.get(class_name) or []}
            kept[class_name] = [entry for entry in entries
                                if not reference.get(class_name)
                                or entry['spell_id'] in known]
    _DAMAGE_TAKEN_CACHE[game_version] = kept
    return kept


def damage_taken_rank(entry, level_req, level_index):
    """The index in entry of the spell's rank level_index, or None."""
    # Touch ranks can share a required level, so a rank is its place in the ladder
    if list(entry['levels']) != list(level_req):
        if level_req[level_index] not in entry['levels']:
            return None
        return entry['levels'].index(level_req[level_index])
    return level_index


def _damage_taken_at(entry, level_req, level_index):
    """DamageTaken of entry at the spell's rank level_index, or None."""
    if entry is None:
        return None
    level_index = damage_taken_rank(entry, level_req, level_index)
    if level_index is None:
        return None
    # A placed thing's row lands with its hit, after the turn's casts if ever
    if (entry.get('placed') or [None] * (level_index + 1))[level_index]:
        return None
    return DamageTaken(entry, level_index) if entry['percent'][level_index] else None


class HpShare(object):
    """A hit of a share of the caster's HP; characteristics, Power and damage never raise it."""

    heals = False
    steals = False

    def __init__(self, element, percent):
        self.element = element
        low, _sep, high = str(percent).partition('-')
        self.min_dam = int(low)
        self.max_dam = int(high or low)

    def damage(self, stats):
        hp = max(stats.get('hp', 0) or 0, 0)
        return (hp * self.min_dam // 100 + hp * self.max_dam // 100) / 2.0


HP_SHARE_ELEMENTS = {'NEUTRAL': NEUTRAL, 'EARTH': EARTH, 'FIRE': FIRE,
                      'WATER': WATER, 'AIR': AIR}

_HP_SHARE_CACHE = {}


def hp_share_hits_for_version(game_version):
    """{class: {spell id: HP_SHARE_HITS entry}}; Retro and Touch carry none."""
    if main_game(game_version) in ('retro', 'touch'):
        return {}
    if game_version not in _HP_SHARE_CACHE:
        if game_version == 'beta':
            from fashionistapulp import dofus_constants_beta as constants
        elif main_game(game_version) == 'dofus2':
            from fashionistapulp import dofus_constants_dofus2 as constants
        else:
            from fashionistapulp import dofus_constants as constants
        _HP_SHARE_CACHE[game_version] = {
            class_name: {entry['spell_id']: entry for entry in entries}
            for class_name, entries in getattr(constants, 'HP_SHARE_HITS', {}).items()}
    return _HP_SHARE_CACHE[game_version]


def lands_at_full_hp(row):
    """Whether the row's gate on the caster's life holds at the start of the turn."""
    gate = row.get('gate')
    return not gate or gate[0] == 'caster_at_least'


def counted_at_full_hp(row):
    """A hit the turn counts: a share of the caster's own HP, at full HP."""
    return row.get('of') == 'caster_hp' and lands_at_full_hp(row)


def _hp_share_rows(rows, level_index):
    out = []
    for row in rows or ():
        percents = row.get('percent') or []
        if level_index >= len(percents) or not counted_at_full_hp(row):
            continue
        hit = HpShare(HP_SHARE_ELEMENTS[row['element']], percents[level_index])
        if hit.min_dam or hit.max_dam:
            out.append(hit)
    return out


def _with_rows(alternatives, rows):
    if not rows:
        return alternatives
    if not alternatives:
        return [list(rows)]
    return [list(alternative) + list(rows) for alternative in alternatives]


def add_hp_share_hits(castable, entry, level_index):
    """The castable with the shares of HP the turn counts added to each alternative."""
    castable.hp_share = entry
    castable.hp_share_level = level_index
    if not entry:
        return castable
    castable.plain_alternatives = _with_rows(
        castable.plain_alternatives, _hp_share_rows(entry.get('normal'), level_index))
    castable.crit_alternatives = _with_rows(
        castable.crit_alternatives, _hp_share_rows(entry.get('critical'), level_index))
    castable.alternatives = (castable.crit_alternatives if castable.crit
                             else castable.plain_alternatives)
    castable.hits = castable.alternatives[0] if castable.alternatives else []
    if getattr(castable, 'recasts', None):
        castable.recasts = [
            (_with_rows(plain, _hp_share_rows(entry.get('normal'), level_index)),
             _with_rows(critical, _hp_share_rows(entry.get('critical'), level_index)))
            for plain, critical in castable.recasts]
    return castable


def _hp_share_damage(rows, stats, critical, target=None):
    if target is not None:
        return row_value([row for row in rows if isinstance(row, HpShare)], stats, critical,
                         True, 1.0, target)
    return sum(row.damage(stats) for row in rows if isinstance(row, HpShare))


def _row_worth(effect, stats, critical, is_spell, multiplier, target=None):
    if isinstance(effect, HpShare):
        return effect.damage(stats) if target is None else _hp_share_damage(
            [effect], stats, critical, target)
    return row_value([copy.copy(effect)], stats, critical, is_spell, multiplier, target)


_COUNTER_MOVES_CACHE = {}


def counter_moves_for_version(game_version):
    """{class: [COUNTER_MOVES entry]}: spells outside DAMAGE_SPELLS whose cast steps a caster counter."""
    if main_game(game_version) in ('retro', 'touch'):
        return {}
    if game_version not in _COUNTER_MOVES_CACHE:
        if game_version == 'beta':
            from fashionistapulp import dofus_constants_beta as constants
        elif main_game(game_version) == 'dofus2':
            from fashionistapulp import dofus_constants_dofus2 as constants
        else:
            from fashionistapulp import dofus_constants as constants
        _COUNTER_MOVES_CACHE[game_version] = getattr(constants, 'COUNTER_MOVES', {})
    return _COUNTER_MOVES_CACHE[game_version]


# The class gauge in a turn's states: life left, Rage, or Pandawa 0 sober, 1 drunk, 2 sober after
GAUGE = 'gauge'
FULL_LIFE = 100
# Life left of a caster in the last Suffering level, which starts at 0
LAST_LIFE = 5


def caster_gauge(game_version, char_class):
    """The CASTER_GAUGES entry of a class whose hits read its own life, Rage or drunkenness, else None."""
    if game_version == 'beta':
        from fashionistapulp import dofus_constants_beta as constants
    elif game_version == 'dofus3':
        from fashionistapulp import dofus_constants as constants
    else:
        return None
    return constants.CASTER_GAUGES.get(char_class)


def turn_tables(game_version, char_class):
    """(REMOVAL_MARKS, CARD_HANDS, ELEMENTAL_STATES) entries of a class, each None without one."""
    if game_version == 'beta':
        from fashionistapulp import dofus_constants_beta as constants
    elif game_version == 'dofus3':
        from fashionistapulp import dofus_constants as constants
    else:
        return None, None, None
    return tuple(table.get(char_class) for table in (
        constants.REMOVAL_MARKS, constants.CARD_HANDS, constants.ELEMENTAL_STATES))


def starting_values(game_version, char_class):
    """The values a turn can be asked to start from, the default one first: % of life left, every other Suffering level at its lowest, or Rage, the beast form last, or Sober then Drunk."""
    gauge = caster_gauge(game_version, char_class)
    if gauge is None:
        return []
    if gauge['reads'] == 'life':
        return [least or LAST_LIFE for least, _final in gauge['final'][::2]]
    if gauge['reads'] == 'drink':
        return [0, 1]
    return list(range(len(gauge['states'])))


def gauge_final(gauge, value):
    """% final damage at this value of the gauge."""
    return next(final for least, final in gauge['final'] if value >= least)


def gauge_lift(gauge, stats, value, final=None):
    """{stat: change} of a caster at this value, at this % final damage when given."""
    lift = {'final': gauge_final(gauge, value) if final is None else final}
    if gauge['reads'] == 'life':
        lift['hp'] = -(stats.get('hp', 0) or 0) * (FULL_LIFE - value) / FULL_LIFE
    return lift


def gauge_after(castable, value):
    """The gauge once the cast is made."""
    steps = getattr(castable, 'gauge_steps', None)
    if steps:
        return steps[value]
    kept = getattr(castable, 'gauge_keeps', None)
    return value if kept is None else round(value * kept / 100.0, 6)


def gauge_of(spells):
    return next((spell.gauge for spell in spells if getattr(spell, 'gauge', None)), None)


def gauge_bars(castable, gauge):
    """The gauge values this cast is never made at."""
    return (getattr(castable, 'gauge_bars', ()) if getattr(castable, 'is_spell', True)
            else gauge['weapon_bars'])


def gauge_by_cast(spells, order):
    """[the gauge at each cast of the order] and at its end, None for a class without one."""
    gauge = gauge_of(spells)
    if gauge is None:
        return None
    by_name = {spell.name: spell for spell in spells}
    values = [gauge['start']]
    for name, _damage in order or []:
        values.append(gauge_after(by_name.get(name), values[-1]))
    return values


def add_gauge(buffed, stats, spells, values, place):
    if values is not None:
        for stat, value in gauge_lift(gauge_of(spells), stats, values[place]).items():
            buffed[stat] = buffed.get(stat, 0) + value
    return buffed


def _listed_casts(table, known):
    """The spells outside the damage tables whose cast moves the gauge, or removes what a mark waits for."""
    return [Spell(entry['name'], entry['levels'],
                  Effects([[str(value) for value in entry['perspedam']]], None, ['buff_perspedam'])
                  if 'perspedam' in entry else Effects([], None, []),
                  casting=entry['casting'], spell_id=entry['spell_id'],
                  caster_states=entry.get('caster_states'))
            for entry in table['casts'] if entry['spell_id'] not in known]


def _read_gauge(castable, table, shared, level_index, view_of):
    """Hangs on a castable what its cast does to the gauge, and its face at each value that has one."""
    castable.gauge = shared
    spell_id = castable.spell_id
    if table['reads'] == 'life':
        lost = (table['loses'].get(spell_id) or {}) and table['loses'][spell_id][level_index]
        if lost:
            castable.gauge_keeps = 100 - lost
        return
    top = len(table['states']) - 1
    grade = spell_id in table['moves'] and table['moves'][spell_id][level_index]
    if grade:
        castable.gauge_steps = table['steps'][grade]
        if set(castable.gauge_steps) == {top}:
            # The beast form is what this buff stands for: the gauge gives it
            for name in ('buffs', 'every_buff'):
                setattr(castable, name, [effect for effect in getattr(castable, name)
                                         if effect.element != 'buff_final'])
    castable.gauge_bars = (table['bars'].get(spell_id) or {}) and table['bars'][spell_id][level_index]
    if spell_id in table['ranges']:
        castable.gauge_range = (top, table['ranges'][spell_id])
    labels = [label for label, _indices in castable.spell.get_effects_digest().aggregates or []]
    faces = [(label, [(part.startswith('!'), int(part.strip('!')))
                      for part in label[len('State '):].split(',')])
             for label in labels if STATE_LABEL.match(label)]
    if faces:
        castable.gauge_views = {}
        for value, states in enumerate(table['states']):
            label = next((label for label, gates in faces
                          if all((state in states) != without for without, state in gates)), None)
            if label is not None and label != labels[0]:
                castable.gauge_views[value] = view_of(label)


def _ap_by_gauge(castables, table, start, level_index_of):
    """Gives the casts moving the gauge their AP as ap_steps, the place of the starting value first."""
    values = sorted(range(len(table['states'])), key=lambda value: value != start)
    for castable in castables:
        moved = getattr(castable, 'gauge_steps', None)
        if moved is None:
            continue
        given = table['gives_ap'].get(castable.spell_id)
        castable.ap_steps = tuple(
            (given[level_index_of[castable.spell_id]][value] if given else 0, values.index(moved[value]), False)
            for value in values)


def _push_by_drink(castable, states):
    """Gives each face of a push asking for a caster state its cells: none at the values without that state."""
    views = dict(getattr(castable, 'gauge_views', None) or {})
    wanted, castable.push_needs_state = castable.push_needs_state, None
    for value, held in enumerate(states):
        if value not in views:
            views[value] = copy.copy(castable)
        views[value].push_needs_state = None
        views[value].push_cells = castable.push_cells if wanted in held else castable.push_cells_otherwise
    for view in views.values():
        view.gauge_views = None
    castable.gauge_views = views


def _push_by_caster_state(castables):
    """Counts the push a cast makes for certain without the caster state its reference names, and the longer one in it where a cast of the class moves that state."""
    moved = frozenset().union(*(castable.gives_states | castable.takes_states | castable.needs_states
                                for castable in castables))
    for castable in castables:
        state = castable.push_needs_state
        if state is None or not castable.push_cells_otherwise:
            continue
        held_views = getattr(castable, 'held_views', None) or {}
        inside = copy.copy(held_views.get(state) or castable)
        inside.push_needs_state, inside.held_views = None, None
        others = [getattr(castable, 'state_view', None), *held_views.values()]
        for name in ('counter_views', 'gauge_views'):
            others += (getattr(castable, name, None) or {}).values()
        for face in filter(None, (castable, *others)):
            face.push_needs_state = None
            face.push_cells = castable.push_cells_otherwise
        if state in moved and inside.push_cells != castable.push_cells:
            castable.held_views = {**held_views, state: inside}
    return castables


_AP_BACK_CACHE = {}


def ap_back_for_version(game_version):
    """{class: AP_BACK entry} with its steps as (AP, place after, bare) tuples, {} where the rows were never read."""
    if main_game(game_version) == 'retro':
        return {}
    if game_version not in _AP_BACK_CACHE:
        if main_game(game_version) == 'touch':
            tables = touch_spell_module(game_version).TOUCH_AP_BACK
        elif game_version == 'beta':
            from fashionistapulp.dofus_constants_beta import AP_BACK as tables
        elif main_game(game_version) == 'dofus2':
            from fashionistapulp.dofus_constants_dofus2 import AP_BACK as tables
        else:
            from fashionistapulp.dofus_constants import AP_BACK as tables
        _AP_BACK_CACHE[game_version] = {
            char_class: {'spells': entry['spells'],
                         'steps': [tuple((step[0], step[1], len(step) > 2) for step in steps)
                                   for steps in entry['steps']]}
            for char_class, entry in tables.items()}
    return _AP_BACK_CACHE[game_version]


def lands_nothing(castable, bare=False):
    """Whether the turn reads nothing but the AP of a cast."""
    return not (castable.alternatives or castable.delayed_plain or castable.waiting_plain
                or (castable.buffs and not bare and castable.buff_deltas(castable.limit or MAX_CASTS))
                or getattr(castable, 'taken', None) or getattr(castable, 'counter_moves', None)
                or getattr(castable, 'push_cells', 0) or getattr(castable, 'push_cells_with', 0)
                or changes_element(castable))


def _pays_in_ap_alone(castable):
    return lands_nothing(castable) and not _moves_a_state_that_matters(castable)


def _moves_a_state_that_matters(castable):
    return bool(getattr(castable, 'state_buffs', None) or getattr(castable, 'opens_casts', False)
                or getattr(castable, 'gauge_steps', None))


def mark_state_swaps(castables, standing):
    """The castables a standing boost's state lets be cast; a cast swapping one state for another opens_casts when it lets one of them be cast."""
    held = {castable: castable.gives_states for castable in castables
            if castable.takes_states and castable.every_buff and (standing or {}).get(castable.name)}
    if len(set(held.values())) == 1:
        kept = next(iter(held.values())) & frozenset().union(*(castable.takes_states for castable in castables))
        castables = [castable for castable in castables if castable in held
                     or not (castable.forbids_states | castable.takes_states) & kept]
    for castable in castables:
        takes, gives = castable.takes_states, castable.gives_states
        castable.opens_casts = bool(takes and gives) and any(
            (gives & other.needs_states or takes & other.forbids_states or gives & held_states_read((other,)))
            and not gives & other.forbids_states for other in castables)
    return castables


def held_states_read(castables):
    """The caster states a cast lands another hit in."""
    return frozenset().union(*(getattr(castable, 'held_views', None) or () for castable in castables))


@lru_cache(maxsize=None)
def has_held_state_hits(game_version, char_class):
    return any(HELD_STATE_LABEL.match(label or '')
               for spell in get_damage_spells_for_version(game_version).get(char_class) or ()
               for label, _indices in spell.get_effects_digest().aggregates or ())


def lays_traps(game_version, char_class):
    marks = turn_tables(game_version, char_class)[0] or {}
    return any(mark.get('placed') for mark in marks.get('marks', {}).values())


def gives_ap_once(game_version, char_class):
    return any((spell.casting or {}).get('ap_gain_stack')
               for spell in get_damage_spells_for_version(game_version).get(char_class) or ())


def held_states_by_cast(spells, order):
    """The states held_states_read names the caster holds at each cast: the last cast moving one tells it, the turn beginning in one a cast of these needs."""
    by_name = {spell.name: spell for spell in spells}
    casts = [by_name.get(name) for name, _damage in order]
    out = [set() for _cast in casts]
    for state in held_states_read(spells):
        first = next((place for place, cast in enumerate(casts)
                      if state in getattr(cast, 'gives_states', ()) or state in getattr(cast, 'takes_states', ())),
                     len(casts))
        held = (any(state in getattr(spell, 'needs_states', ()) for spell in spells)
                and not any(state in getattr(cast, 'forbids_states', ()) for cast in casts[:first + 1]))
        for place, cast in enumerate(casts):
            if held:
                out[place].add(state)
            held = (held and state not in getattr(cast, 'takes_states', ())
                    or state in getattr(cast, 'gives_states', ()))
    return out


def as_held(castable, states):
    """The cast as it lands with its caster in these states."""
    views = getattr(castable, 'held_views', None) or {}
    return next((view for state, view in views.items() if state in states), castable)


def states_apart(needs, forbids):
    """The pairs of states no turn needs at once: a cast in each is barred by the other."""
    found = {frozenset((mine, other)) for needed, barred in zip(needs, forbids)
             for mine in needed for other in barred
             if any(other in others and mine in against for others, against in zip(needs, forbids))}
    return [pair for pair in found if not any(pair <= needed for needed in needs)]


def boosts_ended(spells):
    """{index: indices of the casts whose boost it ends}: it takes off the state they put on in place of its own."""
    ended = {}
    for index, spell in enumerate(spells):
        others = frozenset(
            other for other, found in enumerate(spells)
            if found.buffs and getattr(found, 'takes_states', None)
            and getattr(spell, 'takes_states', frozenset()) & found.gives_states)
        if others:
            ended[index] = others
    return ended


def _reached_places(castables):
    """The places the casts can lead to from the start of the turn."""
    reached = {0}
    ahead = [0]
    while ahead:
        place = ahead.pop()
        for castable in castables:
            after = castable.ap_steps[place][1]
            if after not in reached:
                reached.add(after)
                ahead.append(after)
    return reached


def _merged_places(castables):
    """Gives the places no run of these casts tells apart one number, the start one 0."""
    reached = sorted(_reached_places(castables))
    tables = list(dict.fromkeys(castable.ap_steps for castable in castables))
    groups = dict.fromkeys(reached, 0)
    while True:
        seen = {}
        found = {place: seen.setdefault(
            (groups[place],) + tuple((steps[place][0], steps[place][2], groups[steps[place][1]])
                                     for steps in tables),
            len(seen)) for place in reached}
        settled = len(seen) == len(set(groups.values()))
        groups = found
        if settled:
            break
    first = {}
    for place in reached:
        first.setdefault(groups[place], place)
    merged = {steps: tuple((steps[first[group]][0], groups[steps[first[group]][1]],
                            steps[first[group]][2]) for group in sorted(first)) for steps in tables}
    for castable in castables:
        castable.ap_steps = merged[castable.ap_steps]


@lru_cache(maxsize=256)
def _places_no_better(tables):
    """{place: the places from which no run of these casts gives more AP or lands more buffs than from it}."""
    count = len(tables[0])
    under = {place: {other for other in range(count)
                     if all(steps[other][0] <= steps[place][0] and steps[other][2] >= steps[place][2]
                            for steps in tables)} for place in range(count)}
    while True:
        kept = {place: {other for other in others
                        if all(steps[other][1] in under[steps[place][1]] for steps in tables)}
                for place, others in under.items()}
        if kept == under:
            return kept
        under = kept


def _leads_nowhere(castables):
    """Marks on each cast of AP alone the places it gives no more than its cost in and leaves no better; the castables with one worth making."""
    tables = tuple(sorted({castable.ap_steps for castable in castables
                           if getattr(castable, 'ap_steps', None)}))
    under = _places_no_better(tables)
    out = []
    for castable in castables:
        steps = getattr(castable, 'ap_steps', None)
        if steps and lands_nothing(castable, True) and not _moves_a_state_that_matters(castable):
            castable.idle_places = frozenset(
                place for place, (gained, after, bare) in enumerate(steps)
                if gained <= castable.cost and after in under[place]
                and (bare or not castable.buffs))
            if len(castable.idle_places) == len(steps):
                continue
        out.append(castable)
    return out


def settle_ap_back(castables):
    """The castables less the casts of AP alone that can never pay, each AP gain no cast before it changes as its ap_gain; all of them while a buff hangs on the states they move."""
    while True:
        stepping = [castable for castable in castables if getattr(castable, 'ap_steps', None)]
        if not stepping:
            return castables
        before = {}
        for castable in stepping:
            others = ([other for other in stepping if other is not castable]
                      if castable.limit == 1 else stepping)
            before[id(castable)] = [castable.ap_steps[place] for place in _reached_places(others)]
        hanging = any(bare and castable.buffs for castable in stepping
                      for _gained, _after, bare in before[id(castable)])
        paid = float('inf') if hanging else 0
        for castable in stepping:
            gains = [gained for gained, _after, _bare in before[id(castable)]]
            if any(gained > 0 and (gained > castable.cost or not lands_nothing(castable, bare)
                                   or _moves_a_state_that_matters(castable))
                   for gained, _after, bare in before[id(castable)]):
                paid += (max(gains) - min(gains)) * (castable.limit or MAX_CASTS)
        idle = {id(castable) for castable in stepping if _pays_in_ap_alone(castable)
                and castable.cost - max(gained for gained, _after, _bare in before[id(castable)])
                >= paid}
        if not idle:
            break
        castables = [castable for castable in castables if id(castable) not in idle]
    if paid:
        for castable in stepping:
            castable.ap_at_stake = paid
        _merged_places(stepping)
        return _leads_nowhere(castables)
    for castable in stepping:
        gained = min(gained for gained, _after, _bare in before[id(castable)])
        del castable.ap_steps
        if gained > 0:
            castable.ap_gain = gained
    return castables


def under_their_own_names(given, spells):
    """The given Spells, one that bears the name of a spell of the class told apart by its id: a turn knows its casts by name."""
    taken = {spell.name for spell in spells}
    out = []
    for spell in given:
        if spell.name in taken:
            spell = copy.copy(spell)
            spell.name = '%s (%d)' % (spell.name, spell.spell_id)
        taken.add(spell.name)
        out.append(spell)
    return out


def castable_spells(char_class, char_level, game_version, crit=False,
                    levels=None, modifiers=None, start=None, standing=None, weapon=None, given=()):
    """The castables of class spells, the worn weapon's masteries and the Spells given by worn pieces."""
    from chardata.spell_reference import (_rank_of, push_info, pushing_spell_ids,
                                          reference_by_spell_id, strips_pushback_resist,
                                          target_state_face, target_state_moves,
                                          target_state_push)
    by_class = get_damage_spells_for_version(game_version)
    pushing = pushing_spell_ids(game_version)
    spells = by_class.get(char_class, []) + weapon_boosts(game_version, weapon)
    summon_only = summon_only_spells(game_version)
    taken_by_id = {entry['spell_id']: entry for entry in
                   damage_taken_for_version(game_version).get(char_class, [])}
    hp_share_by_id = hp_share_hits_for_version(game_version).get(char_class, {})
    reference = reference_by_spell_id(game_version, char_class)
    known = {spell.spell_id for spell in spells}
    # A debuff that hits nothing is not in DAMAGE_SPELLS: cast it from its own entry
    spells = list(spells) + [
        Spell(entry['name'], entry['levels'], Effects([], None, []),
              casting=entry['casting'], spell_id=entry['spell_id'],
              caster_states=entry.get('caster_states'))
        for entry in taken_by_id.values() if entry['spell_id'] not in known]
    known |= set(taken_by_id)
    # So is a spell whose only effect the turn reads is a step of a caster counter
    spells += [Spell(entry['name'], entry['levels'], Effects([], None, []),
                     casting=entry['casting'], spell_id=entry['spell_id'], counter=entry['counter'])
               for entry in counter_moves_for_version(game_version).get(char_class, [])
               if entry['spell_id'] not in known]
    known |= {spell.spell_id for spell in spells}
    # So is a spell that only gives its caster AP, or moves a state another one gives AP on
    giving = ap_back_for_version(game_version).get(char_class) or {'spells': [], 'steps': []}
    giving_by_id = {entry['spell_id']: entry for entry in giving['spells']}
    lent = state_buffs_for_version(game_version).get(char_class) or {}
    spells += [Spell(entry['name'], entry['levels'], Effects([], None, []),
                     casting=entry['casting'], spell_id=entry['spell_id'],
                     caster_states=entry.get('caster_states'))
               for entry in giving['spells'] if entry['spell_id'] not in known]
    state_casts = state_casts_for_version(game_version).get(char_class, [])
    spells += [Spell(entry['name'], entry['levels'], Effects([], None, []),
                     casting=entry['casting'], spell_id=entry['spell_id'],
                     caster_states=entry['caster_states']) for entry in state_casts]
    gauge = caster_gauge(game_version, char_class)
    if gauge:
        known |= {spell.spell_id for spell in spells}
        spells += _listed_casts(gauge, known)
        values = starting_values(game_version, char_class)
        shared = {'class': char_class, 'reads': gauge['reads'], 'start': start if start in values else values[0],
                  'final': gauge['final'], 'weapon_bars': gauge.get('weapon_bars') or [],
                  'values': len(gauge['states']) if 'states' in gauge else FULL_LIFE + 1}
    marks, hands, elements = turn_tables(game_version, char_class)
    if marks:
        known |= {spell.spell_id for spell in spells}
        spells += _listed_casts(marks, known)
    moving = {entry['spell_id'] for table in (gauge, marks) if table for entry in table['casts']}
    moving |= set((marks or {}).get('marks') or ())
    moving |= {entry['spell_id'] for entry in state_casts}

    def processed(spell, level_index, counter_value=None, group=None):
        castable = Castable(spell, level_index, crit, counter_value, group)
        castable.at_highest_rank = (
            level_index == _decide_spell_level(spell.level_req, char_level))
        apply_spell_modifiers(castable, (modifiers or {}).get(spell.spell_id))
        add_hp_share_hits(castable, hp_share_by_id.get(spell.spell_id), level_index)
        castable.taken = _damage_taken_at(taken_by_id.get(spell.spell_id),
                                          spell.level_req, level_index)
        return castable

    spells += under_their_own_names(given, spells)
    out = []
    ranks = {}
    for spell in _armed_spells(spells, standing, game_version):
        if not spell.casting or char_level < spell.level_req[0]:
            continue
        if spell.spell_id in summon_only or getattr(spell, 'held_hand', False):
            continue
        read_on = ((marks or {}).get('counters') or {}).get(spell.spell_id)
        if read_on:
            if getattr(spell, 'counter', None):
                raise ValueError('spell %s reads two counters' % spell.spell_id)
            spell = copy.copy(spell)
            spell.counter = read_on
        spell = without_rows_of_unknown_states(spell, char_level)
        level_index = ranks[spell.spell_id] = _chosen_level(levels, spell, char_level)
        castable = processed(spell, level_index)
        lands = bool(castable.hits or castable.lands_on_a_critical_only or castable.buffs
                     or castable.taken or castable.counter_moves)
        if (not castable.cost or not lands and spell.spell_id not in giving_by_id
                and spell.spell_id not in moving):
            continue
        castable.pushes = lands and spell.spell_id in pushing
        info = lands and push_info(game_version, spell.spell_id, level_index) or {}
        castable.push_cells = info.get('cells') or 0 if info.get('damaging') else 0
        castable.push_needs_state = (info.get('needs') or {}).get('state')
        castable.push_cells_otherwise = info.get('otherwise') or 0
        gate = lands and target_state_push(game_version, spell.spell_id, level_index)
        if gate:
            castable.push_target_state = gate['state']
            castable.push_cells_with = gate['with']
            castable.push_cells_without = gate['without']
        castable.gives_target_states, castable.takes_target_states = target_state_moves(
            game_version, spell.spell_id, level_index)
        castable.strips_pushback_resist = strips_pushback_resist(
            game_version, spell.spell_id, level_index)
        entry = reference.get(spell.spell_id) or {}
        span = _rank_of(entry, 'range', level_index) or getattr(spell, 'cast_range', None)
        if span:
            low, castable.reach = modified_range(span, castable.modifiers)
            if (_rank_of(entry, 'modifiable_range', level_index) or getattr(spell, 'range_can_be_boosted', False)
                    or any(modifier.kind == 'modifiable_range'
                           for modifier in castable.modifiers or ())):
                castable.modifiable_range = True
                castable.min_reach = low
        waits = _rank_of(entry, 'initial_cooldown', level_index)
        if waits:
            castable.first_turn = waits + 1
        if reads_its_counter(castable):
            castable.counter_views = {}
            for value in _counter_values(castable.counter):
                face = counter_face(castable.counter, value)
                if face not in castable.counter_views:
                    view = processed(spell, level_index, value)
                    for name in _PLACED_BY_THE_REFERENCE:
                        setattr(view, name, getattr(castable, name))
                    castable.counter_views[face] = view
        state = target_state_face(game_version, spell.spell_id, level_index)
        if (state is not None and castable.push_target_state is None
                and not reads_its_counter(castable)
                and any(label == ON_A_STATE_GROUP
                        for label, _indices in spell.get_effects_digest().aggregates or [])):
            view = processed(spell, level_index, group=ON_A_STATE_GROUP)
            for name in _PLACED_BY_THE_REFERENCE:
                setattr(view, name, getattr(castable, name))
            view.scored_group = '%s - State %d' % (ON_A_STATE_GROUP, state)
            castable.face_target_state = state
            castable.state_view = view
        headed = next(filter(None, (HELD_STATE_LABEL.match(label or '')
                                    for label, _indices in spell.get_effects_digest().aggregates or [])), None)
        if headed and not reads_its_counter(castable):
            view = processed(spell, level_index, group=headed.group())
            for name in _PLACED_BY_THE_REFERENCE:
                setattr(view, name, getattr(castable, name))
            view.scored_group = 'State %s' % headed.group(1)
            castable.held_views = {int(headed.group(1)): view}
        if gauge:
            def face(label):
                view = processed(spell, level_index, group=label)
                for name in _PLACED_BY_THE_REFERENCE:
                    setattr(view, name, getattr(castable, name))
                return view
            _read_gauge(castable, gauge, shared, level_index, face)
            if gauge['reads'] == 'drink' and castable.push_needs_state:
                _push_by_drink(castable, gauge['states'])
            if (standing or {}).get(spell.name) and set(getattr(castable, 'gauge_steps', ())) == {values[-1]}:
                shared.update(start=values[-1], final=[(0, 0)])
        if marks:
            read_marks(castable, marks, level_index)
        if hands:
            read_hand(castable, hands)
        if elements:
            read_elements(castable, elements, level_index)
        if spell.spell_id in giving_by_id:
            entry = giving_by_id[spell.spell_id]
            castable.ap_steps = giving['steps'][entry['steps'][level_index]]
            if entry.get('lost_next_turn'):
                castable.ap_lost_next_turn = entry['lost_next_turn'][level_index]
        put = {state: buffs for state, buffs in lent.items()
               if state in castable.gives_states | castable.flips_states}
        if put:
            castable.state_buffs = put
        out.append(castable)
    if gauge and gauge.get('gives_ap'):
        _ap_by_gauge(out, gauge, shared['start'], ranks)
    return settle_ap_back(without_idle_removals(mark_state_swaps(_push_by_caster_state(out), standing)))


# The face a spell growing per enemy in a target state lands on the turn's one target in it
ON_A_STATE_GROUP = 'Stack 1'


# What castable_spells sets after the rows, the same on every face of a counter
_PLACED_BY_THE_REFERENCE = (
    'pushes', 'push_cells', 'push_needs_state', 'push_target_state', 'push_cells_with',
    'push_cells_without', 'gives_target_states', 'takes_target_states',
    'strips_pushback_resist', 'reach', 'modifiable_range', 'min_reach')


def _armed_spells(spells, standing, game_version):
    if not standing:
        return spells
    blocked = set()
    for index, partners in _variant_partners(spells, game_version).items():
        if standing.get(spells[index].name):
            blocked.update(partners)
    return [spell for index, spell in enumerate(spells) if index not in blocked] if blocked else spells


def _variant_partners(spells, game_version):
    """index -> indices of its variant pair; only one of a pair is armed."""
    if not game_version:
        return {}
    by_variant = {}
    for index, spell in enumerate(spells):
        variant = variant_of(game_version, getattr(spell, 'spell_id', None))
        if variant is not None:
            by_variant.setdefault(variant, []).append(index)
    partners = {}
    for indices in by_variant.values():
        if len(indices) < 2:
            continue
        for index in indices:
            partners[index] = frozenset(other for other in indices
                                        if other != index)
    return partners


# Must match CAST_TWO_TURNS_LATER and CAST_TURNS_LATER in itemscraper/generate_damage_spells.py
# and NEXT_TURNS_COPIES in itemscraper/get_spells_touch.py
ARMED_BY_ITS_OWN_CAST = frozenset(('cast_two_turns_later', 'later_cast_1_turn',
                                   'later_cast_2_turns', 'later_cast_3_turns',
                                   'later_cast_4_turns', 'later_cast_6_turns',
                                   'cast_after_two_casts', 'later_cast_within_3_turns'))
# Must match ON_A_TELEFRAG_TARGET in itemscraper/generate_damage_spells.py
# and TARGET_STATE_COPY and CASTER_STATE_COPY in itemscraper/get_spells_touch.py
BOOSTED_COPIES = ARMED_BY_ITS_OWN_CAST | frozenset(
    ('on_a_telefrag_target', 'target_in_a_state', 'caster_in_a_state'))


def push_cells_by_cast(spells, order, target_states=None):
    """Cells each cast of the order pushes, with the target states standing before it."""
    by_name = {spell.name: spell for spell in spells}
    watched = frozenset(getattr(spell, 'push_target_state', None) for spell in spells) - {None}
    marked = frozenset(target_states or ()) & watched
    values = gauge_by_cast(spells, order)
    in_states = held_states_by_cast(spells, order)
    out = []
    for name, _damage in order:
        spell = by_name.get(name)
        if getattr(spell, 'gauge_views', None):
            spell = spell.gauge_views.get(values[len(out)], spell)
        spell = as_held(spell, in_states[len(out)])
        state = getattr(spell, 'push_target_state', None)
        if state is None:
            out.append(getattr(spell, 'push_cells', 0))
        else:
            out.append(spell.push_cells_with if state in marked else spell.push_cells_without)
        takes = getattr(spell, 'takes_target_states', frozenset()) & watched
        gives = getattr(spell, 'gives_target_states', frozenset()) & watched
        marked = (marked - takes) | gives
    return out


def _add_cast_buffs(buffed, casts, by_name, standing):
    """Adds the buffs the casts [(name, castable as cast)] leave standing to buffed."""
    casts = [(name, cast) for name, cast in casts if not getattr(cast, 'bare', False)]
    counts = {}
    for name, _cast in casts:
        counts[name] = counts.get(name, 0) + 1
    for name, times in counts.items():
        other = by_name.get(name)
        if other is None:
            continue
        already = min(standing.get(name, 0), other.stacks)
        if getattr(other, 'counter_views', None):
            # Each cast adds its stack at the face the counter gave it
            faced = [cast for cast_name, cast in casts if cast_name == name]
            for position, cast in enumerate(faced[:max(other.stacks - already, 0)]):
                stack = already + position + 1
                now, was = cast.buff_deltas(stack), cast.buff_deltas(stack - 1)
                for stat in set(now) | set(was):
                    buffed[stat] = buffed.get(stat, 0) + now.get(stat, 0) - was.get(stat, 0)
            continue
        if not other.buffs:
            continue
        reached = min(already + times, other.stacks)
        if reached <= already:
            continue
        was = other.buff_deltas(already) if already else {}
        for stat, value in other.buff_deltas(reached).items():
            buffed[stat] = buffed.get(stat, 0) + value - was.get(stat, 0)
    return buffed


def conditional_extras(stats, spells, order, crit=False, standing=None,
                       game_version=None, caster_level=0, pushback=False, target=None,
                       target_states=None):
    """[(spell name, trigger, damage)] a push or a later cast of the spell could add, outside the total."""
    if not order:
        return []
    by_name = {spell.name: spell for spell in spells}
    cast_names = [name for name, _damage in order]
    triggers = set()
    if any(getattr(by_name.get(name), 'pushes', False) for name in cast_names):
        triggers.add('pushback')
    triggers |= {trigger for name in cast_names
                 for _effect, trigger in getattr(by_name.get(name), 'waiting_plain', None) or ()
                 if trigger in ARMED_BY_ITS_OWN_CAST}
    if not triggers:
        return []

    counts = {}
    for name in cast_names:
        counts[name] = counts.get(name, 0) + 1
    standing = standing or {}
    stats = without_reach(stats)
    as_cast = [(name, cast) for name, (cast, _seen) in zip(cast_names,
                                                          counter_views_by_cast(spells, order))]
    buffed = add_gauge(_add_cast_buffs(dict(stats), as_cast, by_name, standing), stats, spells,
                        gauge_by_cast(spells, order), -1)
    add_elements(buffed, spells, elements_by_cast(spells, order), -1)
    multiplier = final_multiplier(buffed)

    # Stripped pushback resistance adds to every push of the turn
    stripped = max([getattr(by_name.get(name), 'strips_pushback_resist', 0) or 0
                    for name in cast_names] or [0])

    cells_by_cast = push_cells_by_cast(spells, order, target_states)
    out = []
    for name in sorted(set(cast_names)):
        castable = by_name.get(name)
        cells = (getattr(castable, 'push_cells', 0)
                 or getattr(castable, 'push_cells_with', 0))
        gated = getattr(castable, 'push_needs_state', None)
        # Skip pushes the turn counted; a state-gated push is never counted
        if cells and caster_level and (not pushback or gated):
            times_at = {}
            for cast_name, cast_cells in zip(cast_names, cells_by_cast):
                if cast_name == name and cast_cells:
                    times_at[cast_cells] = times_at.get(cast_cells, 0) + 1
            dealt = sum(pushback_damage(caster_level,
                                        buffed.get('pshdam', 0) or 0,
                                        cast_cells, target_resistance=-stripped,
                                        game_version=game_version) * times
                        for cast_cells, times in sorted(times_at.items()))
            if dealt:
                trigger = ('pushback into an obstacle at a state'
                           if getattr(castable, 'push_needs_state', None)
                           else 'pushback into an obstacle')
                out.append((name, trigger, dealt))
        rows = getattr(castable, 'waiting_crit' if crit else 'waiting_plain',
                       None) or []
        own = _add_bonus_stats(dict(buffed), castable)

        def worth(effect):
            return row_value([copy.copy(effect)], own, crit, castable.is_spell, multiplier,
                             target)

        ended = 0.0
        if getattr(castable, 'spell_id', None) in PUSH_ENDS_THE_LATE_ROWS.get(
                game_version, {}):
            ended = sum(worth(effect) for effect, _when in getattr(
                castable, 'delayed_crit' if crit else 'delayed_plain',
                None) or [])
        for effect, trigger in rows:
            if trigger not in triggers:
                continue
            gained = worth(effect)
            if trigger == 'pushback':
                gained, ended = gained - ended, 0.0
            if gained:
                out.append((name, trigger, gained * counts[name]))
    return out


def delayed_damage(stats, spells, order, crit=False, standing=None,
                   game_version=None, target=None):
    """{spell name: damage} dealt at the start or end of a turn (poisons)."""
    out = {}
    for (name, _damage), gained in zip(order or [], delayed_by_cast(
            stats, spells, order, crit=crit, standing=standing,
            game_version=game_version, target=target)):
        if gained:
            out[name] = out.get(name, 0.0) + gained
    return out


def delayed_by_cast(stats, spells, order, crit=False, standing=None,
                    game_version=None, target=None):
    """[damage] each cast of the order leaves for later, less what it removes of an earlier cast's."""
    if not order:
        return []
    by_name = {spell.name: spell for spell in spells}
    standing = standing or {}

    # In cast order, with the buffs standing at each cast, like the search
    out = []
    seen = {}
    as_cast = []
    values = gauge_by_cast(spells, order)
    elements = elements_by_cast(spells, order)
    for (name, _damage), (castable, _at) in zip(order, counter_views_by_cast(spells, order)):
        gained = 0.0
        rows = getattr(castable, 'delayed_crit' if crit else 'delayed_plain',
                       None) or []
        if rows:
            buffed = add_gauge(_add_cast_buffs(dict(stats), as_cast, by_name, standing), stats,
                                spells, values, len(as_cast))
            add_elements(buffed, spells, elements, len(as_cast))
            _add_bonus_stats(buffed, castable)
            multiplier = final_multiplier(buffed)

            def worth(alternatives, critical):
                return _late_landed(castable, alternatives, buffed, critical, multiplier,
                                    target)

            alternatives = castable.alternatives
            plain_alternatives = (getattr(castable, 'plain_alternatives', None)
                                  or castable.alternatives)
            crit_alternatives = getattr(castable, 'crit_alternatives', None)
            grown = recast_alternatives(castable, seen.get(name, 0))
            if grown is not None:
                plain_alternatives, crit_alternatives = grown
                alternatives = crit_alternatives if castable.crit else plain_alternatives
            if crit:
                gained = worth(alternatives, True)[1]
            else:
                odds = (crit_chance(getattr(castable, 'crit_rate', 0), buffed,
                                    game_version) if any(crit_alternatives or ()) else 0)
                plain = worth(plain_alternatives, False)[1]
                critical = (worth(crit_alternatives, True)[1] if odds else 0.0)
                gained = plain * (1 - odds) + critical * odds
            gained -= late_taken_back(castable, seen.get(name, 0), buffed, multiplier,
                                      crit, game_version, target)
        out.append(gained)
        seen[name] = seen.get(name, 0) + 1
        as_cast.append((name, castable))
    return out


def delayed_moments(spells, order, crit=False):
    """{spell name: [when, ...]} for the rows a cast leaves for later."""
    by_name = {spell.name: spell for spell in spells}
    out = {}
    for name, _damage in order or []:
        castable = by_name.get(name)
        rows = getattr(castable, 'delayed_crit' if crit else 'delayed_plain',
                       None) or []
        moments = []
        for _effect, when in rows:
            if when not in moments:
                moments.append(when)
        if moments:
            out[name] = moments
    return out


# No map: on average an obstacle stops half the push
PUSH_STOPPED_ON_AVERAGE = 0.5


def push_value(castable, stats, game_version, caster_level, on_target_state=False):
    """What one cast's push is worth on average, 0 when it cannot be told; a push gated on a target state reads its cells with or without it."""
    cells = getattr(castable, 'push_cells', 0)
    if getattr(castable, 'push_target_state', None) is not None:
        cells = castable.push_cells_with if on_target_state else castable.push_cells_without
    if not cells or not caster_level:
        return 0.0
    # State-gated push (Torrent pushes at High Tide, pulls at Low Tide)
    if getattr(castable, 'push_needs_state', None):
        return 0.0
    dealt = pushback_damage(caster_level, stats.get('pshdam', 0) or 0, cells,
                            game_version=game_version)
    return (dealt or 0.0) * PUSH_STOPPED_ON_AVERAGE


def _strikes_now(spell):
    """Whether a cast lands a direct hit at once, the hit a damage taken debuff waits for."""
    late = getattr(spell, 'late_by_effect', None) or {}
    alternatives = ((getattr(spell, 'plain_alternatives', None) or [])
                    + (getattr(spell, 'crit_alternatives', None) or []))
    return any(id(effect) not in late and not getattr(effect, 'heals', False)
               and effect.element not in NON_ELEMENTAL_HIT_TYPES
               and (effect.min_dam or effect.max_dam)
               for alternative in alternatives for effect in alternative)


def _ends_on_hit(spell):
    taken = getattr(spell, 'taken', None)
    return taken is not None and taken.ends_on_hit


def damage_taken_by_cast(spells, order):
    """[[(debuff castable, stacks), ...] per cast of order], the debuffs its hits land under."""
    by_name = {spell.name: spell for spell in spells}
    counts = {}
    pending = {}
    out = []
    for name, _damage in order or []:
        castable = by_name.get(name)
        under = []
        if castable is not None and _strikes_now(castable):
            under = [(by_name[other], min(times, by_name[other].taken.cap()))
                     for other, times in counts.items()
                     if getattr(by_name[other], 'taken', None)
                     and not _ends_on_hit(by_name[other])]
            under += [(by_name[other], stacks) for other, stacks in pending.items()]
            pending = {}
        if _ends_on_hit(castable):
            pending[name] = min(pending.get(name, 0) + 1, castable.taken.cap())
        counts[name] = counts.get(name, 0) + 1
        out.append(under)
    return out


class _Unbounded(Exception):
    pass


def _whole(value):
    try:
        return value == int(value)
    except (TypeError, ValueError, OverflowError):
        return False


def _most_casts(costs, limits, ap):
    if (not _whole(ap) or not all(_whole(cost) and cost > 0 for cost in costs)
            or not all(limit is None or _whole(limit) for limit in limits)):
        return None
    left = int(ap)
    casts = 0
    for cost, limit in sorted(zip(costs, limits), key=itemgetter(0)):
        cost = int(cost)
        cast = left // cost
        if limit:
            cast = max(0, min(cast, int(limit)))
        casts += cast
        left -= cast * cost
    return casts


def least_cost(castable):
    """The fewest AP a cast can cost, over the faces of the counter it reads."""
    views = getattr(castable, 'counter_views', None)
    return min(view.cost for view in views.values()) if views else castable.cost


def first_cost(castable):
    """The AP the first cast of this spell costs, its counter where the turn starts it."""
    start = turn_counters([castable])
    if not start:
        return castable.cost
    return castable.counter_views[counter_face(castable.counter, start[castable.counter['id']])].cost


def turn_counters(spells):
    """{counter id: start} of the caster counters one castable steps and another reads; one fed by the hit of a mark, when such a hit can land."""
    read = {spell.counter['id']: spell.counter for spell in spells
            if getattr(spell, 'counter_views', None)}
    fed = fed_counters(spells) if any(counter.get('fed') for counter in read.values()) else ()
    return {counter: entry['start'] for counter, entry in read.items()
            if (counter in fed if entry.get('fed') else
                any(getattr(spell, 'counter_moves', None) and spell.counter['id'] == counter
                    for spell in spells))}


def without_unfed_counters(spells):
    """The castables, those reading a counter only a mark's hit feeds cast as they stand when no such hit can land."""
    carried = turn_counters(spells)
    out = []
    for spell in spells:
        counter = getattr(spell, 'counter', None) or {}
        if counter.get('fed') and counter['id'] not in carried:
            spell = copy.copy(spell)
            spell.counter = spell.counter_views = spell.counter_moves = None
        out.append(spell)
    return out


def idle_counter_step(castable, counters):
    """Whether the cast only steps a counter the turn does not carry."""
    return bool(getattr(castable, 'counter_moves', None)
                and castable.counter['id'] not in counters
                and not castable.alternatives and not castable.buffs
                and not getattr(castable, 'taken', None)
                and not getattr(castable, 'push_cells', 0)
                and not getattr(castable, 'push_cells_with', 0))


def _only_gives_ap(castable):
    return bool(ap_back(castable) or getattr(castable, 'ap_steps', None)) and lands_nothing(castable)


def ap_within_reach(spells, ap):
    """The turn's AP with all its casts may give beyond their cost."""
    for spell in spells:
        gained = max([ap_back(spell)] + [step[0] for step in getattr(spell, 'ap_steps', None) or ()])
        if spell.cost and gained > least_cost(spell):
            ap += (gained - least_cost(spell)) * (spell.limit or MAX_CASTS)
    return ap


def _within_ap(spells, ap):
    """The casts the turn's AP can pay, with what the others give beyond their cost."""
    ap = ap_within_reach(spells, ap)
    return [spell for spell in spells if spell.cost and least_cost(spell) <= ap]


def ap_primer(spells, ap, game_version):
    """(the cast of AP alone giving more than it costs, the casts left beside it, their AP once it is cast), None when there is none."""
    gates = frozenset(target_state_gate(spell) for spell in spells) - {None}
    for spell in spells:
        if (spell.limit and spell.cost <= ap and ap_back(spell) > spell.cost
                and _only_gives_ap(spell) and _pays_in_ap_alone(spell)
                and not getattr(spell, 'cost_growth', 0)
                and not getattr(spell, 'ap_steps', None)
                and not any(spell.gives_states & forbidden_states(other, game_version)
                            for other in spells)
                and not (spell.gives_target_states | spell.takes_target_states) & gates):
            variant = variant_of(game_version, spell.spell_id) if game_version else None
            beside = [other for other in spells if other is not spell and (
                variant is None
                or variant_of(game_version, getattr(other, 'spell_id', None)) != variant)]
            return spell, beside, ap + spell.limit * (ap_back(spell) - spell.cost)
    return None


def _primed_turn(stats, spells, ap, crit, standing, game_version, pushback, caster_level,
                 target, target_states, again=None):
    """The turn when a cast of AP alone gives more than it costs, None when none does: cast first, it only widens what follows."""
    found = ap_primer(spells, ap, game_version)
    if found is None:
        return None
    spell, beside, widened = found

    without, behind = [], []

    def search(castables, left, kept):
        return _search_best_turn(stats, castables, left, crit, standing, game_version, pushback,
                                 caster_level, target, target_states, again=kept)

    def best_of(plain, after):
        cut = isinstance(plain[1], UnfinishedTurn) or isinstance(after[1], UnfinishedTurn)
        total, order = plain
        if after[0] > total * CEILING_MARGIN:
            total, order = after[0], [(spell.name, 0.0)] * spell.limit + after[1]
        return total, UnfinishedTurn(order) if cut else order

    def search_again(wanted, left):
        plain = without[0](wanted, left)
        if spell.name not in wanted or spell.cost > left:
            return plain
        return best_of(plain, behind[0](wanted, left + widened - ap))

    turn = best_of(search([other for other in spells if other is not spell], ap, without),
                   search(beside, widened, behind))
    if again is not None and without and behind:
        again.append(search_again)
    return turn


def target_state_gate(castable):
    """The target state a cast's push or damage face hangs on, else None."""
    state = getattr(castable, 'push_target_state', None)
    return getattr(castable, 'face_target_state', None) if state is None else state


def least_scale(castable, stats):
    """The least the caster's stats multiply one base damage of the cast by."""
    return min((100 + max(stats.get(DAMAGE_TYPE_TO_MAIN_STAT.get(row.element), 0) or 0, 0)
                + max(stats.get('pow', 0) or 0, 0)) / 100.0
               for row in itertools.chain.from_iterable(castable.alternatives))


def reads_its_hand(castable):
    return bool((getattr(castable, 'hand', None) or {}).get('raises'))


def counter_views_by_cast(spells, order, target_states=None):
    by_name = {spell.name: spell for spell in spells}
    counters = turn_counters(spells)
    values = dict(counters)
    watched = frozenset(getattr(spell, 'face_target_state', None) for spell in spells) - {None}
    marked = frozenset(target_states or ()) & watched
    values_of_gauge = gauge_by_cast(spells, order)
    hands = hand_by_cast(spells, order)
    elements = elements_by_cast(spells, order)
    in_states = held_states_by_cast(spells, order or [])
    fed = set_off_by_cast(spells, order) if set(counters) & fed_counters(spells) else None
    out = []
    for (name, _damage), (_gained, bare) in zip(order or [], ap_steps_by_cast(spells, order)):
        for counter, steps in counters_fed_by(spells, fed[len(out) - 1]) if fed and out else ():
            if counter in values:
                values[counter] = counter_after(steps, values[counter])
        castable = by_name.get(name)
        if getattr(castable, 'gauge_views', None):
            castable = castable.gauge_views.get(values_of_gauge[len(out)], castable)
        castable = as_held(castable, in_states[len(out)])
        if watched:
            on = getattr(castable, 'face_target_state', None) in marked
            marked = ((marked - (getattr(castable, 'takes_target_states', frozenset()) & watched))
                      | (getattr(castable, 'gives_target_states', frozenset()) & watched))
            if on:
                castable = castable.state_view
        if bare:
            castable = without_buffs(castable)
        if hands and reads_its_hand(castable):
            castable = with_hand_raise(castable, hand_raise(castable, hands[len(out)]))
        if elements and reads_element(castable):
            castable = as_face(castable, face_at(castable, elements[len(out)]))
        counter = (getattr(castable, 'counter', None) or {}).get('id')
        if counter not in counters:
            out.append((castable, {}))
            continue
        seen = {counter: values[counter]}
        if getattr(castable, 'counter_views', None):
            castable = castable.counter_views[counter_face(castable.counter, values[counter])]
        values[counter] = counter_after(getattr(castable, 'counter_moves', None), values[counter])
        out.append((castable, seen))
    return out


def _search_best_turn(stats, spells, ap, crit=False, standing=None, game_version=None,
                      pushback=False, caster_level=0, target=None, target_states=None, casts=None, struck=None,
                      again=None):
    """best_turn without its cache; again, a list, receives a search(names, ap) of the same turn with those spells alone and at most its AP."""
    stats = dict(stats)
    # Ticked buffs are already in stats: a recast adds only the difference
    standing = standing or {}
    spells = without_unfed_counters(_within_ap(without_unfed_counters(spells), ap))
    counters = turn_counters(spells)
    spells = without_idle_removals([spell for spell in spells if not idle_counter_step(spell, counters)])
    if not spells:
        return 0.0, []
    primed = None if casts is not None else _primed_turn(
        stats, spells, ap, crit, standing, game_version, pushback, caster_level, target, target_states,
        again)
    if primed is not None:
        return primed
    # The casts of AP alone last: an equal turn without them comes first
    spells = ([spell for spell in spells if not _only_gives_ap(spell)]
              + [spell for spell in spells if _only_gives_ap(spell)])
    stepping = any(getattr(spell, 'ap_steps', None) for spell in spells)
    twins = {}
    if stepping:
        for index, spell in enumerate(tuple(spells)):
            if spell.buffs and any(bare for _gained, _after, bare in getattr(spell, 'ap_steps', ())):
                twins[index] = len(spells)
                twins[len(spells)] = index
                spells.append(without_buffs(spell))
    dealing = any(getattr(spell, 'hand', None) for spell in spells)
    by_hand = tuple(reads_its_hand(spell) for spell in spells)
    if dealing:
        spells = [with_hand_raise(spell, 0) if reads else spell for spell, reads in zip(spells, by_hand)]
    combinations = combinations_of(spells)
    by_element = tuple(reads_element(spell) for spell in spells)
    viewed = tuple(map(any, zip(by_hand, by_element)))
    most_raising = max((spell.elements['raises']['most'] for spell, reads in zip(spells, by_element)
                        if reads and spell.elements['raises']), default=0)
    marking = {spell.name: spell for spell in spells if getattr(spell, 'mark', None)}
    removing = tuple(bool(marking and getattr(spell, 'removes', None)) for spell in spells)
    partners = _variant_partners(spells, game_version)
    for index, twin in twins.items():
        if index in partners:
            partners[index] = partners[index] - {twin}
    for index, others in boosts_ended(spells).items():
        partners[index] = partners.get(index, frozenset()) | others
    gauge = gauge_of(spells)
    counting = bool(counters)
    counter_ids = tuple(sorted(counters))
    reads = tuple(counter_ids.index(spell.counter['id'])
                  if getattr(spell, 'counter_views', None) and spell.counter['id'] in counters
                  else None for spell in spells)
    steps = tuple((counter_ids.index(spell.counter['id']), spell.counter_moves)
                  if getattr(spell, 'counter_moves', None) and spell.counter['id'] in counters
                  else None for spell in spells)
    level_at_start = tuple(counters[counter] for counter in counter_ids)
    # Buffs read on the counter: the face of each cast is kept, None standing for the best of them
    faced_slots = {index: slot for slot, index in enumerate(
        index for index in range(len(spells)) if reads[index] is not None
        and any(view.buffs for view in spells[index].counter_views.values()))}
    faced_at_start = ((),) * len(faced_slots)
    views_at = {}

    def view_of(index, level):
        position = reads[index]
        if position is None:
            return spells[index], None
        found = views_at.get((index, level[position]))
        if found is None:
            face = counter_face(spells[index].counter, level[position])
            found = views_at[(index, level[position])] = (spells[index].counter_views[face], face)
        return found

    def faces_of(index):
        if reads[index] is None:
            return [(spells[index], None)]
        return [(view, face) for face, view in spells[index].counter_views.items()]

    # {mark: [(counter position, the steps one of its hits makes)]}
    feeds = {name: [(counter_ids.index(counter), moves) for counter, moves in sorted(spell.mark['steps'].items())
                    if counter in counter_ids]
             for name, spell in marking.items() if counting and spell.mark.get('steps')}
    feeding = tuple(bool(feeds) and removing[index] for index in range(len(spells)))
    fed_at = {}

    def level_after(index, level, held, counts):
        """The counters once the cast's own steps apply, then those of the hits it sets off."""
        step = steps[index]
        if step is not None:
            position, moves = step
            level = level[:position] + (counter_after(moves, level[position]),) + level[position + 1:]
        if not feeding[index]:
            return level
        key = (index, level, told_by(held, MARK), counts[index] > 0)
        found = fed_at.get(key)
        if found is None:
            found = level
            for name, times in set_off_by(index, held, counts):
                for position, moves in feeds.get(name, ()) * times:
                    found = found[:position] + (counter_after(moves, found[position]),) + found[position + 1:]
            fed_at[key] = found
        return found

    def faced_after(index, faced, face):
        slot = faced_slots.get(index)
        if slot is None or len(faced[slot]) >= spells[index].stacks:
            return faced
        return faced[:slot] + (faced[slot] + (face,),) + faced[slot + 1:]

    def faced_at_best(counts):
        return tuple((None,) * min(counts[index], spells[index].stacks) for index in faced_slots)

    increments = {}

    def face_increment(index, face, stack):
        """What one more stack of a buff read on the counter adds, at its face or the best one."""
        key = (index, face, stack)
        found = increments.get(key)
        if found is None:
            views = ([view for view, _face in faces_of(index)] if face is None
                     else [spells[index].counter_views[face]])
            gains = []
            for view in views:
                now, was = view.buff_deltas(stack), view.buff_deltas(stack - 1)
                gains.append({stat: now.get(stat, 0) - was.get(stat, 0) for stat in set(now) | set(was)})
            found = increments[key] = {stat: max(gain.get(stat, 0) for gain in gains)
                                       for stat in set().union(*gains)}
        return found
    # A cast's damage only depends on the buff stacks standing, cache on those
    buff_indexes = tuple(index for index, spell in enumerate(spells)
                         if any(view.buffs for view, _face in faces_of(index)))
    # Damage taken debuffs: casts so far stack the lasting ones, the next hit ends the others
    lasting = tuple(index for index, spell in enumerate(spells)
                    if getattr(spell, 'taken', None) and not _ends_on_hit(spell))
    ending = tuple(index for index, spell in enumerate(spells)
                   if _ends_on_hit(spell))
    strikes = tuple(_strikes_now(spell) for spell in spells) if ending else ()
    factors = {index: (spells[index].taken.critical / 100.0 if crit
                       else spells[index].taken.factor(damage_taken_odds(
                           spells[index], stats, game_version)))
               for index in lasting + ending}
    scores = {}

    def taken_factors(counts, pending):
        """(factor on every hit now, factor on the first one) of the debuffs standing."""
        every = 1.0
        for index in lasting:
            if counts[index]:
                every *= factors[index] ** min(counts[index], spells[index].taken.cap())
        first = 1.0
        for index, stacks in zip(ending, pending):
            if stacks:
                first *= factors[index] ** stacks
        return every, first

    def pending_after(index, pending):
        if not ending:
            return pending
        if strikes[index]:
            pending = (0,) * len(ending)
        if index in ending:
            position = ending.index(index)
            stacks = min(pending[position] + 1, spells[index].taken.cap())
            pending = pending[:position] + (stacks,) + pending[position + 1:]
        return pending

    def _damage_of(spell, counts, pending, cast=0, on=None, faced=(), lift=(), struck=None, parts=None,
                   aim=target):
        checkpoint()
        if on and getattr(spell, 'state_view', None) is not None:
            spell = spell.state_view
        if getattr(spell, 'gauge_views', None):
            spell = spell.gauge_views.get(lift[-1][1], spell)
        spell = as_held(spell, lift)
        buffed = dict(without_reach(stats) if getattr(spell, 'lands_from_a_mark', False) else stats)
        for index, other in enumerate(spells):
            if not counts[index]:
                continue
            slot = faced_slots.get(index)
            if slot is not None:
                already = min(standing.get(other.name, 0), other.stacks)
                for position, face in enumerate(faced[slot]):
                    if already + position + 1 > other.stacks:
                        break
                    for stat, gained in face_increment(index, face, already + position + 1).items():
                        buffed[stat] = buffed.get(stat, 0) + gained
                continue
            already = min(standing.get(other.name, 0), other.stacks)
            reached = min(already + counts[index], other.stacks)
            if reached <= already:
                continue
            was = other.buff_deltas(already) if already else {}
            for stat, value in other.buff_deltas(reached).items():
                gained = value - was.get(stat, 0)
                buffed[stat] = buffed.get(stat, 0) + gained
        for state in lift:
            for stat, value in (lent[state] if state in lent else lift_stats(state[1]) if combinations
                                else gauge_lift(gauge, stats, *state[1:])).items():
                buffed[stat] = buffed.get(stat, 0) + value
        _add_bonus_stats(buffed, spell)
        # Weapon Skill only lifts the weapon's Power
        if not spell.is_spell and buffed.get('powweap'):
            buffed['pow'] = buffed.get('pow', 0) + buffed['powweap']
        multiplier = final_multiplier(buffed)
        every, first = taken_factors(counts, pending)
        if combinations:
            every *= lift[-1][1][1]
        late = getattr(spell, 'late_by_effect', None) or {}
        later_stats = without_reach(buffed)

        def rows_by_stats(alternative):
            """[(rows, the stats they read)]: apart when some land after the cast of a turn at one reach."""
            rows = [effect for effect in alternative if not isinstance(effect, HpShare)]
            if HIT_REACH not in buffed or not late:
                return [(rows, buffed)]
            return [([effect for effect in rows if (id(effect) in late) == later], own)
                    for later, own in ((False, buffed), (True, later_stats))]

        def raised(alternative, critical, on=None):
            """(scaled, shares of HP) of the alternative's rows, the hits now under the debuffs."""
            total = 0.0
            fixed = 0.0
            ending_factor = first
            for effect in alternative:
                share = isinstance(effect, HpShare)
                own = later_stats if id(effect) in late else buffed
                if share:
                    value = effect.damage(buffed)
                else:
                    value = row_value([effect], own, critical, spell.is_spell, 1.0)
                scale = 1.0
                if value > 0 and id(effect) not in late:
                    scale = every * ending_factor
                    value *= scale
                    ending_factor = 1.0
                if on is not None:
                    fixed += _row_worth(effect, own, critical, spell.is_spell, multiplier,
                                        on) * scale
                elif share:
                    fixed += value
                else:
                    total += value
            return total, fixed

        def faces(alternatives, critical, on=None, raw=None):
            gains = []
            for alternative in alternatives:
                if every != 1.0 or first != 1.0:
                    scaled, fixed = raised(alternative, critical, on)
                    gains.append(scaled * multiplier + fixed)
                    if raw is not None:
                        scaled, fixed = raised(alternative, critical)
                        raw.append(scaled * multiplier + fixed)
                    continue
                if raw is None:
                    gains.append(sum(row_value(rows, own, critical, spell.is_spell, multiplier, on)
                                     for rows, own in rows_by_stats(alternative))
                                 + _hp_share_damage(alternative, buffed, critical, on))
                    continue
                plain, landed = map(sum, zip(*(
                    row_values(rows, own, critical, spell.is_spell, multiplier, on)
                    for rows, own in rows_by_stats(alternative))))
                gains.append(landed + _hp_share_damage(alternative, buffed, critical, on))
                raw.append(plain + _hp_share_damage(alternative, buffed, critical))
            return gains

        def scored(alternatives, critical):
            # Caster picks the best element; a game draw averages the faces
            picked = [] if aim is not None else None
            gains = faces(alternatives, critical, aim, picked)
            if not gains:
                return 0.0
            if getattr(spell, 'random_draw', False):
                return max(0.0, sum(gains) / len(gains))
            return max(0.0, gains[landed_index(spell, gains if picked is None else picked)])

        def outcomes(alternatives, critical, odds):
            """[(odds, [(element, damage on a target)])] of what the alternatives land at once, as wearing.let_through reads it."""
            raw = []
            if not faces(alternatives, critical, target, raw):
                return [(odds, [])]
            landed = (alternatives if getattr(spell, 'random_draw', False)
                      else [alternatives[landed_index(spell, raw)]])
            return [(odds * chance / len(landed), list(hits_of(rows, critical)))
                    for alternative in landed for chance, rows in hands_of(alternative)]

        def hits_of(alternative, critical):
            scale = every * first
            for effect in alternative:
                if id(effect) in late or _row_worth(effect, buffed, critical, spell.is_spell, 1.0) <= 0:
                    continue
                element = (effect.element if isinstance(effect, HpShare) else
                           calculate_damage([copy.copy(effect)], buffed, critical, spell.is_spell)[0].element)
                yield element, lambda on, effect=effect, scale=scale: scale * _row_worth(
                    effect, buffed, critical, spell.is_spell, multiplier, on)
                scale = every

        pushed = (push_value(spell, buffed, game_version, caster_level, bool(on))
                  if pushback else 0.0)
        if parts is not None:
            parts.extend((pushed, multiplier, multiplier / (100.0 + buffed.get('final', 0) or 1),
                          100 + (buffed.get('perspedam', 0) or 0)))
        alternatives = spell.alternatives
        plain_alternatives = getattr(spell, 'plain_alternatives', spell.alternatives)
        crit_alternatives = getattr(spell, 'crit_alternatives', None) or []
        grown = recast_alternatives(spell, cast)
        if grown is not None:
            plain_alternatives, crit_alternatives = grown
            alternatives = crit_alternatives if spell.crit else plain_alternatives
        # A recast removes the delayed hit the cast before left
        added = pushed - late_taken_back(spell, cast, buffed, multiplier, crit, game_version,
                                         target)
        if crit:
            return scored(alternatives, True) + added
        odds = (crit_chance(getattr(spell, 'crit_rate', 0), buffed, game_version)
                if any(crit_alternatives) else 0)
        plain = scored(plain_alternatives, False)
        critical = scored(crit_alternatives, True) if odds else 0.0
        if struck is not None:
            struck.append(outcomes(plain_alternatives, False, 1 - odds)
                          + (outcomes(crit_alternatives, True, odds) if odds else []))
        return plain * (1 - odds) + critical * odds + added

    # A buff ticked below zero takes that many more casts to reach its cap, and a turn has MAX_CASTS at most
    def short_of(spell):
        try:
            return min(max(math.ceil(-standing.get(spell.name, 0)), 0), MAX_CASTS)
        except (TypeError, ValueError, OverflowError):
            return 0

    # Counts past a spell's stack cap and cast limit change nothing: fold them
    caps = tuple(max((spell.stacks or 1) + short_of(spell), spell.limit or 0, 1,
                     spell.taken.cap() if index in lasting else 0,
                     len(getattr(spell, 'recasts', None) or ()),
                     MAX_CASTS if getattr(spell, 'cost_growth', 0) else 0)
                 for index, spell in enumerate(spells))
    names = tuple((spell.name, 'bare') if getattr(spell, 'bare', False) else spell.name
                  for spell in spells)
    costs = tuple(least_cost(spell) for spell in spells)
    gains = tuple(ap_back(spell) for spell in spells)
    ap_steps = ()
    if stepping:
        places = max(len(getattr(spell, 'ap_steps', None) or ()) for spell in spells)
        ap_steps = tuple(
            getattr(spell, 'ap_steps', None) or tuple((gain, place, False) for place in range(places))
            for spell, gain in zip(spells, gains))
        # None where a cast with two faces shows the other one
        ap_steps = tuple(
            tuple(step if step[2] == getattr(spells[index], 'bare', False) else None for step in steps)
            if index in twins else steps for index, steps in enumerate(ap_steps))
        gains = tuple(max((step[0] for step in steps if step), default=0) for steps in ap_steps)
        readers = frozenset(
            index for index, steps in enumerate(ap_steps)
            if (not _only_gives_ap(spells[index]) or gains[index] > costs[index]
                or _moves_a_state_that_matters(spells[index]))
            and (index in twins or len({step[0] for step in steps if step}) > 1))
        # Past the last cast whose AP reads the place, every place is one
        ap_steps = tuple(
            tuple(None if step is None or helps and (
                      spells[index].cost - step[0] >= getattr(spells[index], 'ap_at_stake', float('inf'))
                      or place in getattr(spells[index], 'idle_places', ())) else step
                  for place, step in enumerate(steps))
            + (None if index in readers or helps and gains[index] <= costs[index]
               else (gains[index], places, False),)
            for index, (steps, helps) in enumerate(zip(ap_steps, (
                _only_gives_ap(spell) and _pays_in_ap_alone(spell) for spell in spells))))
    net_costs = tuple(cost - gain for cost, gain in zip(costs, gains))
    growths = tuple(getattr(spell, 'cost_growth', 0) for spell in spells)
    growth_caps = tuple(getattr(spell, 'cost_growth_cap', None) or MAX_CASTS for spell in spells)
    limits = tuple(spell.limit for spell in spells)
    blockers = tuple(partners.get(index, ()) for index in range(len(spells)))
    # An AP cast lands nothing: it is no part of the casts a turn is held to
    uncounted = tuple(_only_gives_ap(spell) or changes_element(spell) for spell in spells)
    scoreless = tuple(not any(view.alternatives for view, _face in faces_of(index))
                      and not (pushback and (getattr(spell, 'push_cells', 0)
                                             or getattr(spell, 'push_cells_with', 0)))
                      for index, spell in enumerate(spells))
    stacked = tuple((index, spells[index].stacks + short_of(spells[index])) for index in buff_indexes)
    capped = tuple((index, spells[index].taken.cap()) for index in lasting)
    growing = tuple((index, len(spell.recasts)) for index, spell in enumerate(spells)
                    if getattr(spell, 'recasts', None))
    needs = tuple(getattr(spell, 'needs_states', frozenset()) for spell in spells)
    forbids = tuple(forbidden_states(spell, game_version) for spell in spells)
    moves = tuple((getattr(spell, 'takes_states', frozenset()),
                   getattr(spell, 'gives_states', frozenset()),
                   getattr(spell, 'flips_states', frozenset())) for spell in spells)
    # {state: {stat: value}}: a state lends from the cast that puts it on to the one that takes it off
    lent = {state: buffs for spell in spells
            for state, buffs in (getattr(spell, 'state_buffs', None) or {}).items()}
    read_held = held_states_read(spells)
    lent.update((state, {}) for state in sorted(read_held) if state not in lent)
    # A turn may begin in any state a cast needs: the turn before left it there
    wanted = sorted(frozenset().union(*needs))
    apart = states_apart(needs, forbids)
    starts = [frozenset(chosen) for size in range(len(wanted) + 1)
              for chosen in itertools.combinations(wanted, size)
              if not any(pair <= set(chosen) for pair in apart)]
    if gauge is not None:
        starts = [held | {(GAUGE, gauge['start'])} for held in starts]
        forbids = tuple(barred | {(GAUGE, value) for value in gauge_bars(spell, gauge)}
                        for barred, spell in zip(forbids, spells))
    if dealing:
        starts = [held | {(HAND, EMPTY)} for held in starts]
        needs = tuple(wanted | {(HAND, EMPTY)} if asks_an_empty_hand(spell) else wanted
                      for wanted, spell in zip(needs, spells))
        reading_cost = min((cost for cost, spell, reads in zip(costs, spells, by_hand)
                            if reads or asks_an_empty_hand(spell)), default=ap + 1)
    if marking:
        starts = [held | {(MARK, ())} for held in starts]
    if combinations:
        starts = [held | {(ELEMENTS, START)} for held in starts]
    changing = tuple(changes_element(spell) for spell in spells)
    moving = tuple(getattr(spell, 'gauge_steps', None) is not None
                   or getattr(spell, 'gauge_keeps', None) is not None for spell in spells)
    read_at = {}

    def allowed(index, held):
        return (needs[index] <= held and not forbids[index] & held
                and (not changing[index] or can_be_made(spells[index], told_by(held, ELEMENTS))))

    gates = tuple(target_state_gate(spell) for spell in spells)
    watched = frozenset(state for state in gates if state is not None)
    marks = tuple((getattr(spell, 'takes_target_states', frozenset()) & watched,
                   getattr(spell, 'gives_target_states', frozenset()) & watched)
                  for spell in spells)
    marked_at_start = frozenset(target_states or ()) & watched

    def marked_after(index, marked):
        takes, gives = marks[index]
        return (marked - takes) | gives if takes or gives else marked

    def on_of(index, marked):
        state = gates[index]
        return None if state is None else state in marked

    def gauge_in(held):
        found = read_at.get(held)
        if found is None:
            found = read_at[held] = next(state for state in held
                                         if type(state) is tuple and state[0] == GAUGE)
        return found

    def told_by(held, kind):
        """What the states say of the hand, of the marks on the target or of its elements."""
        found = read_at.get((kind, held))
        if found is None:
            found = read_at[(kind, held)] = next(state for state in held
                                                 if type(state) is tuple and state[0] == kind)
        return found[1]

    def set_off_by(index, held, counts):
        return set_off(spells[index], told_by(held, MARK), marking, counts[index] > 0) if removing[index] else []

    def set_off_gain(index, held, counts, pending, faced=(), struck=None, on=None):
        """What the hits of the marks this cast sets off land; a move ending on a trap pushes into no obstacle."""
        total = 0.0
        found = set_off_by(index, held, counts)
        for name, times in found:
            total += times * mark_gain(name, counts, pending_after(index, pending), faced, lift_of(held), struck, times)
        if pushback and any(marking[name].mark['placed'] for name, _times in found):
            total -= pushed_by(index, counts, pending, faced, lift_of(held), on)
        return total

    pushed_at = {}

    def pushed_by(index, counts, pending, faced, lift, on):
        """What the cast's push adds to its damage."""
        key = (index, signature_of(counts, pending, faced), on, lift)
        found = pushed_at.get(key)
        if found is None:
            parts = []
            _damage_of(spells[index], counts, pending, counts[index], on, faced, lift, parts=parts)
            found = pushed_at[key] = parts[0]
        return found

    def mark_gain(name, counts, pending, faced, lift, struck=None, times=1):
        key = ((MARK, name), None, signature_of(counts, pending, faced), None, lift)
        gained = scores.get(key)
        if gained is None:
            gained = scores[key] = _damage_of(marking[name].mark_hit, counts, pending, faced=faced, lift=lift)
        if struck is not None:
            for _hit in range(times):
                _damage_of(marking[name].mark_hit, counts, pending, faced=faced, lift=lift, struck=struck)
        return gained

    dealt_at = {}

    def dealt(index, held):
        """(the cast raised by the cards it is made with, its raise), or as it lands on the elements of the target."""
        found = dealt_at.get((index, held))
        if found is None and by_element[index]:
            face = face_at(spells[index], told_by(held, ELEMENTS))
            found = dealt_at.get((index, face))
            if found is None:
                found = dealt_at[(index, face)] = (as_face(spells[index], face), face)
            dealt_at[(index, held)] = found
        elif found is None:
            amount = hand_raise(spells[index], told_by(held, HAND))
            found = dealt_at.get((index, amount))
            if found is None:
                found = dealt_at[(index, amount)] = (
                    with_hand_raise(spells[index], amount) if amount else spells[index], amount)
            dealt_at[(index, held)] = found
        return found

    led_to = {}

    def held_after(index, held, counts):
        if not (dealing or marking or combinations):
            return stood_after(index, held)
        key = (index, held, counts[index] > 0)
        after = led_to.get(key)
        if after is None:
            after = stood_after(index, held)
            if dealing:
                hand = told_by(held, HAND)
                after = (after - {(HAND, hand)}) | {(HAND, hand_after(spells[index], hand))}
            if marking:
                marked = told_by(held, MARK)
                after = (after - {(MARK, marked)}) | {
                    (MARK, marked_next(spells[index], marked, set_off_by(index, held, counts)))}
            if combinations:
                now = told_by(held, ELEMENTS)
                place, made, raising, stolen = after_cast(spells[index], now)
                after = (after - {(ELEMENTS, now)}) | {
                    (ELEMENTS, (place, made, min(raising, most_raising), stolen))}
            led_to[key] = after
        return after

    def stood_after(index, held):
        if moving[index]:
            now = gauge_in(held)
            held = (held - {now}) | {(GAUGE, gauge_after(spells[index], now[1]))}
        takes, gives, flips = moves[index]
        if not (takes or gives or flips):
            return held
        after = ((held - takes) | gives) ^ flips
        for state in lent if len(lent) > len(read_held) else ():
            if state not in after:
                after -= {('lends', state)}
            elif state not in held:
                after |= {('lends', state)}
        return after

    def lift_of(held):
        lifts = tuple(state for state in lent
                      if (state in held if state in read_held else ('lends', state) in held))
        if combinations:
            return lifts + ((ELEMENTS, lift_at(combinations, told_by(held, ELEMENTS))),)
        return lifts if gauge is None else lifts + (gauge_in(held),)

    def from_the_best_start(walk, *args):
        found = None
        for held in starts:
            turn = walk(*(args + (held,)))
            if found is None or turn[0] > found[0]:
                found = turn
        return found

    affordable = {}
    held_back = set()
    best = {}
    try:
        folding = all(0 <= standing.get(spell.name, 0) for spell in spells)
    except TypeError:
        folding = False

    def candidates_at(ap_left):
        found = affordable.get(ap_left)
        if found is None:
            found = affordable[ap_left] = tuple(
                index for index, cost in enumerate(costs) if cost <= ap_left and index not in held_back)
        return found

    grown = frozenset(index for index, _cap in growing)

    def row_signature_of(counts, pending):
        return (tuple(min(counts[other], cap) for other, cap in stacked),
                tuple(min(counts[other], cap) for other, cap in capped),
                pending)

    def signature_of(counts, pending, faced=()):
        found = row_signature_of(counts, pending) + (
            tuple(min(counts[other], cap) for other, cap in growing),)
        return found + (faced,) if faced else found

    def gain_of(index, counts, pending, signature, on=None, view=None, face=None, faced=(), lift=()):
        cut = landing_cut[index]
        if (cut is not None and type(face) is tuple and len(face) == cut[1]
                and all(type(at) is bool for at in face)):
            face = face[:cut[0]]
        key = (names[index], face, signature, on, lift)
        gained = scores.get(key)
        if gained is None:
            if of_hp_alone[index]:
                key = key[:2] + (((),) + signature[1:],) + key[3:]
                gained = scores.get(key)
                if gained is None:
                    gained = scores[key] = _damage_of(spells[index], counts, pending, counts[index], on,
                                                      faced, lift)
            elif scales[index]:
                gained = scores[key] = scaled_gain(index, counts, pending, signature, on, faced, lift)
            else:
                gained = scores[key] = _damage_of(view or spells[index], counts, pending,
                                                  counts[index], on, faced, lift)
        return gained

    # A counter's AP gates change the cost alone: faces alike in their rows and buffs land alike
    landing_cut = tuple((len(spell.counter.get('faces') or ()) + len(spell.counter.get('buffs') or ()),
                         len(counter_face(spell.counter, spell.counter['start'])))
                        if reads[index] is not None and spell.counter.get('ap') else None
                        for index, spell in enumerate(spells))

    # A change of % final or % spell damage alone scales a hit: one score gives the others, but for a target's rounding
    scales = tuple(gauge is not None and not lent and not counting
                   and not getattr(spell, 'gauge_views', None) and not getattr(spell, 'hp_share', None)
                   for spell in spells)
    # Shares of HP alone: no buff of the turn moves them
    of_hp_alone = tuple(
        gauge is not None and not counting
        and not (pushback and (getattr(spell, 'push_cells', 0) or getattr(spell, 'push_cells_with', 0)))
        and all(isinstance(effect, HpShare) for alternative in spell.alternatives for effect in alternative)
        and bool(spell.alternatives) and not spell.crit_rate for spell in spells)
    scored_once = {}
    percents = {}
    for index in buff_indexes if any(scales) else ():
        spell = spells[index]
        if all(effect.element in ('buff_final', 'buff_perspedam') for effect in spell.buffs):
            already = min(standing.get(spell.name, 0), spell.stacks)
            was = spell.buff_deltas(already) if already else {}
            percents[index] = [tuple(now.get(stat, 0) - was.get(stat, 0) for stat in ('final', 'perspedam'))
                               for now in (spell.buff_deltas(max(min(already + times, spell.stacks), 1))
                                           if already + times else {} for times in range(caps[index] + 1))]

    raised_by = {}

    def percents_of(signature, counts, lift):
        """(the signature less the casts that only raise a percentage, % final and % spell damage they and the gauge add)."""
        found = raised_by.get((signature, lift))
        if found is None:
            final = gauge_final(gauge, lift[-1][1]) if len(lift[-1]) < 3 else lift[-1][2]
            raised = 0
            for other, added in percents.items():
                more = added[min(counts[other], len(added) - 1)]
                final += more[0]
                raised += more[1]
            kept = (tuple(0 if other in percents else count for (other, _cap), count
                          in zip(stacked, signature[0])),) + signature[1:]
            found = raised_by[(signature, lift)] = (kept, final, raised)
        return found

    unrounded = target.unrounded() if any(scales) and target is not None else None

    def scaled_gain(index, counts, pending, signature, on, faced, lift, at_most=False):
        """The gain of this cast; at_most allows a little more on a target, whose roundings are then left out."""
        kept, final, raised = percents_of(signature, counts, lift)
        if target is not None and not (at_most and unrounded and not getattr(spells[index], 'recasts', None)):
            key = (names[index], kept, on, final, raised if spells[index].is_spell else 0)
            found = scored_once.get(key)
            if found is None:
                found = scored_once[key] = _damage_of(spells[index], counts, pending, counts[index], on, faced, lift)
            return found
        key = (names[index], kept, on)
        found = scored_once.get(key)
        if found is None:
            parts = []
            alone = tuple(0 if other in percents else count for other, count in enumerate(counts))
            base = _damage_of(spells[index], alone, pending, counts[index], on, faced,
                              ((GAUGE, gauge['start'], 0),), parts=parts, aim=unrounded)
            pushed, multiplier, step, percent = parts
            found = scored_once[key] = (base, pushed, (base - pushed) / (multiplier * percent or 1),
                                        multiplier, step, percent)
        base, pushed, unit, multiplier, step, percent = found
        if (final or raised) and multiplier and percent:
            base = pushed + unit * (multiplier + final * step) * (
                percent + raised if spells[index].is_spell else percent)
        return base if target is None else base * SINGLE_PRECISION_MARGIN

    if stepping:
        reader_cost = min((costs[index] for index in readers), default=0)
        closing = readers.union(*(blockers[index] for index in readers))
        widening = any(cost < 0 for cost in net_costs)

    def place_after(index, counts, left, place):
        """The place, the last one when no cast left to make reads it."""
        if place == places or not readers or left < reader_cost and not widening:
            return places
        if index not in closing:
            return place
        for reader in readers:
            limit = limits[reader]
            if limit and counts[reader] + counts[twins.get(reader, reader)] * (reader in twins) >= limit:
                continue
            if not any(counts[other] for other in blockers[reader]):
                return place
        return places

    def gains_of(order, held, struck=None):
        """[damage] of these casts in this order from these states, None when one is not there to cast; struck receives the outcomes of each."""
        found = []
        left, counts, pending = ap, (0,) * len(spells), (0,) * len(ending)
        marked, level, faced, place = marked_at_start, level_at_start, faced_at_start, 0
        for name in order:
            index = next((index for index, spell in enumerate(spells) if spell.name == name
                          and not (stepping and ap_steps[index][place] is None)), None)
            if index is None or (lent or gauge or dealing or combinations) and not allowed(index, held):
                return None
            spell, face = (view_of(index, level) if counting
                           else dealt(index, held) if viewed[index] else (None, None))
            back, after_place = ap_steps[index][place][:2] if stepping else (gains[index], place)
            found.append(0.0 if scoreless[index] else gain_of(
                index, counts, pending, signature_of(counts, pending, faced), on_of(index, marked),
                spell, face, faced, lift_of(held)))
            if struck is not None and not scoreless[index]:
                _damage_of(spell or spells[index], counts, pending, counts[index], on_of(index, marked),
                           faced, lift_of(held), struck)
            if removing[index]:
                found[-1] += set_off_gain(index, held, counts, pending, faced, struck, on_of(index, marked))
            made = counts
            spent = ((spell.cost if counting else costs[index])
                     + growths[index] * min(counts[index], growth_caps[index]))
            if not folding or counts[index] < caps[index]:
                counts = counts[:index] + (counts[index] + 1,) + counts[index + 1:]
            left = max(left - spent + back, 0)
            place = place_after(index, counts, left, after_place) if stepping else place
            pending, marked = pending_after(index, pending), marked_after(index, marked)
            if counting:
                faced, level = faced_after(index, faced, face), level_after(index, level, held, made)
            held = held_after(index, held, made)
        return found

    if casts is not None:
        begun = starts if lent or gauge or dealing or combinations else starts[:1]
        gained = max(filter(None, (gains_of(casts, held) for held in begun)), key=sum, default=None)
        if gained and struck is not None:
            gains_of(casts, next(held for held in begun if gains_of(casts, held) == gained), struck)
        return None if gained is None else (sum(gained), list(zip(casts, gained)))

    def search(ap_left, counts, depth, pending, marked, level, faced, place, held):
        key = (ap_left, counts, pending, marked, level, faced, place, held)
        found = best.get(key)
        if found is not None:
            return found
        diving = checkpoint()
        dive = None
        outcome = (0.0, ())
        if depth < MAX_CASTS:
            signature = None
            for index in candidates_at(ap_left):
                limit = limits[index]
                if limit and counts[index] >= limit:
                    continue
                back, after_place = gains[index], place
                if stepping:
                    step = ap_steps[index][place]
                    if step is None or (index in twins and limit
                                        and counts[index] + counts[twins[index]] >= limit):
                        continue
                    back, after_place, _bare = step
                if not allowed(index, held):
                    continue
                blocked = blockers[index]
                if blocked and any(counts[other] for other in blocked):
                    continue
                if counting:
                    spell, face = view_of(index, level)
                    spent = spell.cost
                else:
                    spell, face = dealt(index, held) if viewed[index] else (None, None)
                    spent = costs[index]
                spent += growths[index] * min(counts[index], growth_caps[index])
                if spent > ap_left:
                    continue
                if scoreless[index]:
                    gained = 0.0
                else:
                    if signature is None:
                        signature = signature_of(counts, pending, faced)
                    gained = gain_of(index, counts, pending, signature, on_of(index, marked),
                                     spell, face, faced, lift_of(held))
                if removing[index]:
                    gained += set_off_gain(index, held, counts, pending, faced, on=on_of(index, marked))
                count = counts[index]
                if folding and count >= caps[index]:
                    after = counts
                else:
                    after = counts[:index] + (count + 1,) + counts[index + 1:]
                left = max(ap_left - spent + back, 0)
                if stepping:
                    after_place = place_after(index, after, left, after_place)
                following = (left, after, depth + (not uncounted[index]),
                             pending_after(index, pending), marked_after(index, marked),
                             level_after(index, level, held, counts) if counting else level,
                             faced_after(index, faced, face) if counting else faced,
                             after_place, held_after(index, held, counts))
                if diving:
                    if gained > 0 and (dive is None or gained > dive[0]):
                        dive = gained, index, following
                    continue
                total, order = search(*following)
                total += gained
                # Between equal turns the one of fewer casts: a cast that changes nothing stays out
                if total > outcome[0] or (total == outcome[0] and len(order) + 1 < len(outcome[1])):
                    outcome = (total, ((index, gained),) + order)
                if checkpoint():
                    break
        if dive is not None:
            gained, index, following = dive
            total, order = search(*following)
            outcome = (total + gained, ((index, gained),) + order)
        best[key] = outcome
        return outcome

    free = frozenset(index for index, cost in enumerate(net_costs) if not cost)

    def ceilings():
        if (not _whole(ap) or any(cost < 0 for cost in net_costs)
                or any(not limits[index] or not _whole(limits[index]) for index in free)):
            return None
        room = int(ap)
        counted_once = [index for index in range(len(spells))
                        if not uncounted[index] and not getattr(spells[index], 'bare', False)]
        bought = [index for index in counted_once if not free.intersection((index, twins.get(index)))]
        most_casts = _most_casts([min(net_costs[index], net_costs[twins.get(index, index)])
                                  for index in bought], [limits[index] for index in bought], room)
        if (most_casts is None
                or most_casts + sum(int(limits[index]) for index in counted_once
                                    if index not in bought) > MAX_CASTS
                or len(set(names)) < len(names)):
            return None
        try:
            if (any(type(spell) not in (Castable, WeaponCastable) or not 1 <= spell.stacks
                    or not 0 <= standing.get(spell.name, 0) for spell in spells)
                    or any(not 1 <= spells[index].taken.cap() for index in lasting)):
                return None
        except TypeError:
            return None

        def casts_of(index):
            if index in free:
                return int(limits[index])
            most = room // int(net_costs[index])
            if limits[index]:
                most = min(most, int(limits[index]))
            return max(0, most)

        tracked = sorted(set(buff_indexes) | set(lasting))
        marks_left_by = {index: len(spells) + place for place, name in enumerate(marking)
                         for index, spell in enumerate(spells) if spell.name == name}
        if marking and (gauge is not None or any(removing[index] or index in marks_left_by for index in tracked)):
            return None
        try:
            tracked_ranges = [range(min(casts_of(index), caps[index]) + 1)
                              for index in tracked]
            own_ranges = {index: range(min(max(casts_of(index) - 1, 0), cap) + 1)
                          for index, cap in growing if index not in tracked}
            pending_ranges = [range(min(spells[index].taken.cap(), casts_of(index)) + 1)
                              for index in ending]
        except TypeError:
            return None
        scoring = [index for index in range(len(spells)) if not scoreless[index] or index in marks_left_by]
        drawers = {}
        for index, spell in enumerate(spells) if dealing else ():
            card = (getattr(spell, 'hand', None) or {}).get('draws')
            if card is not None:
                drawers[card] = min(drawers.get(card, room), int(net_costs[index]))
        dealt_at_best = {}
        for index in range(len(spells)):
            if by_hand[index]:
                amount = best_raise(spells[index], drawers, room - int(net_costs[index]))
                if amount:
                    dealt_at_best[index] = [(spells[index], 0), (with_hand_raise(spells[index], amount), amount)]
        # Where worth keeps what one base damage of the cards held is worth to each cast reading them
        point_of = {index: len(spells) + len(marking) + place for place, index in enumerate(dealt_at_best)}
        straight_of = {index: spells[index].hand['straight'] if can_hold_straight(
            spells[index], drawers, room - int(net_costs[index])) else 0 for index in dealt_at_best}
        if dealing and (marking or not point_of.keys().isdisjoint(tracked)):
            return None

        drawn_by = {index: spell.hand['draws'] for index, spell in enumerate(spells)
                    if point_of and (getattr(spell, 'hand', None) or {}).get('draws') is not None}
        # {cast reading the cards: the most raise the other casts this AP buys draw for it}
        raise_within = {}
        for reader in point_of:
            drawn = raise_within[reader] = [0] * (room + 1)
            for index, card in drawn_by.items():
                worth_of, cost = spells[reader].hand['raises'].get(card, 0), int(net_costs[index])
                if worth_of and index != reader:
                    for _cast in range(casts_of(index)):
                        drawn[cost:] = [max(drawn[left], drawn[left - cost] + worth_of)
                                        for left in range(cost, room + 1)]
        in_order = sorted((index for index in range(len(spells)) if not scoreless[index] or index in marks_left_by),
                          key=lambda index: (index in marks_left_by, index in point_of, index not in drawn_by))
        # {mark: the most of its hits the removals this AP buys set off, a mark riding a trap's by the moves}
        set_off_within = {}
        laid = {mark.mark['trigger'] for mark in marking.values() if mark.mark['placed']}
        for place, mark in enumerate(marking.values()):
            hits = [0] * (room + 1)
            rides = mark.mark.get('rides')
            trigger = (rides if rides in laid else None) if rides else mark.mark['trigger']
            for index, spell in enumerate(spells):
                times = removing[index] and trigger and spell.removes.get(trigger, 0)
                for _cast in range(0 if not times else 1 if mark.mark['once'] else casts_of(index)):
                    for left in range(room, int(net_costs[index]) - 1, -1):
                        hits[left] = max(hits[left], hits[left - int(net_costs[index])] + times)
            set_off_within[len(spells) + place] = hits
        if fed_faces:
            triggers = {spell.mark['trigger'] for spell in feeders.values()}
            removals, lays = [0] * (room + 1), [0] * (room + 1)
            for index, spell in enumerate(spells):
                times = sum(spell.removes.get(trigger, 0) for trigger in triggers) if removing[index] else 0
                laid_here = spell.mark['hits'] if spell.name in feeders else 0
                for hits, value, cost in ((removals, times, int(net_costs[index])),
                                          (lays, laid_here, 0 if times else int(net_costs[index]))):
                    for _cast in range(casts_of(index) if value else 0):
                        for left in range(room, cost - 1, -1):
                            hits[left] = max(hits[left], hits[left - cost] + value)
            fed_room.update(removals=removals, lays=lays)

        def gauge_at_best(index, counts, left):
            """The highest lift the gauge can give this cast, its other casts of counts made and left AP at most spent on more."""
            made = tuple((other, counts[other]) for other in tracked if moving[other] and counts[other])
            found = furthest.get(made)
            if found is None:
                value = gauge['start']
                for other, times in made:
                    for _cast in range(times):
                        value = further(value, gauge_after(spells[other], value))
                found = [value] * (room + 1)
                for other in range(len(spells)):
                    if not moving[other] or other in tracked:
                        continue
                    for _cast in range(casts_of(other)):
                        for spent in range(room, int(net_costs[other]) - 1, -1):
                            found[spent] = further(found[spent], gauge_after(
                                spells[other], found[spent - int(net_costs[other])]))
                furthest[made] = found
            value = found[max(left, 0)]
            if gauge['reads'] == 'life':
                at = lifts_of_life.get(value)
                if at is None:
                    at = lifts_of_life[value] = [((GAUGE, gauge['start'], gauge_final(gauge, value)),)]
                return at
            values = [at for at in range(value, -1, -1) if at not in gauge_bars(spells[index], gauge)]
            return [((GAUGE, at),) for at in (values if getattr(spells[index], 'gauge_views', None)
                                           else values[:1])]

        further = min if gauge and gauge['reads'] == 'life' else max
        furthest, lifts_of_life = {}, {}
        counted = sorted(set(tracked) | set(ending))
        seeds = []
        worth = {}
        calls = 0
        for combo in itertools.product(*tracked_ranges):
            counts = [0] * len(spells)
            for index, count in zip(tracked, combo):
                counts[index] = count
            counts = tuple(counts)
            for pending in itertools.product(*pending_ranges):
                cast = list(counts)
                for index, stacks in zip(ending, pending):
                    cast[index] = max(cast[index], stacks)
                if any(cast[index] and any(cast[other] for other in blockers[index])
                       for index in counted):
                    continue
                spent = sum(cast[index] * int(net_costs[index]) for index in counted)
                fitting = [index for index in scoring if spent + int(net_costs[index]) <= room]
                if spent <= room:
                    worth.setdefault(combo, [0.0] * (len(spells) + len(marking) + len(point_of)))
                if not fitting:
                    continue
                seeds.append((counts, pending, fitting, combo, spent))
                calls += len(fitting)
                if calls > CEILING_SCORES:
                    return None
        if combinations:
            return element_ceilings(seeds, worth, tracked, own_ranges, casts_of, room)
        rows = {}
        try:
            for counts, pending, fitting, combo, spent in seeds:
                landed = worth[combo]
                signature = signature_of(counts, pending, faced_at_best(counts) if counting else ())
                row = (rows.setdefault(row_signature_of(counts, pending), [None] * len(spells))
                       if gauge is None else {})
                for index in fitting:
                    gains = []
                    lifted = ([()] if gauge is None else
                              gauge_at_best(index, counts, room - spent - int(net_costs[index])))
                    for own in own_ranges.get(index, (counts[index],)):
                        cast = (counts if own == counts[index]
                                else counts[:index] + (own,) + counts[index + 1:])
                        best_faced = faced_at_best(cast) if counting else ()
                        at_cast = signature if cast is counts else signature_of(cast, pending, best_faced)
                        if scales[index]:
                            on = True if gates[index] is not None else None
                            gains += [scaled_gain(index, cast, pending, at_cast, on, best_faced, at, True)
                                      for at in lifted]
                            continue
                        for (view, face), at in itertools.product(dealt_at_best.get(index) or faces_of(index),
                                                                  lifted):
                            gains.append(gain_of(index, cast, pending, at_cast,
                                                 True if gates[index] is not None else None,
                                                 view, face, best_faced,
                                                 tuple(state for state in lent if state not in forbids[index])
                                                 + at))
                            if index in fed_faces:
                                by_face = faced_worth.setdefault(combo, {}).setdefault(index, {})
                                by_face[face] = max(by_face.get(face, 0.0), gains[-1])
                    if index in point_of:
                        half = len(gains) // 2
                        bare, dearest = max(gains[:half]), max(gains[half:])
                        row[index] = bare
                        # A chord bounds every raise under it, but for the few units rounding can add
                        point = max(dearest - min(gains[:half]), 0.0) / dealt_at_best[index][1][1]
                        landed[point_of[index]] = max(landed[point_of[index]], point)
                        gains = [bare + point * (straight_of[index] + ROUNDINGS / least_scale(spells[index], stats))]
                    gained = max(gains, default=0.0)
                    if index not in point_of:
                        row[index] = gained
                    if not 0.0 <= gained < float('inf'):
                        raise ValueError(gained)
                    landed[index] = max(landed[index], gained)
                for index, place in marks_left_by.items():
                    left = room - spent - int(net_costs[index])
                    if left >= 0 and set_off_within[place][left]:
                        landed[place] = max(landed[place], mark_gain(
                            names[index], counts, pending, faced_at_best(counts) if counting else (), tuple(lent)))
        except Exception:
            scores.clear()
            return None
        # What the other casts land once these stand, whenever each was cast on the way there
        for combo, landed in worth.items():
            for place, count in enumerate(combo):
                before = worth.get(combo[:place] + (count - 1,) + combo[place + 1:]) if count else None
                if before is not None:
                    landed[:] = map(max, landed, before)
                    for index, by_face in faced_worth.get(combo[:place] + (count - 1,) + combo[place + 1:],
                                                          {}).items():
                        mine = faced_worth.setdefault(combo, {}).setdefault(index, {})
                        for face, value in by_face.items():
                            mine[face] = max(mine.get(face, 0.0), value)

        def within(combo, landed, reach):
            """landed and the AP of each cast reading a fed counter, held to the faces its reach allows."""
            if reach is None:
                return landed, {}
            most = dict(zip(fed_places, reach))
            landed, costs_at = list(landed), {}
            for index, by_most in fed_faces.items():
                faces, costs_at[index] = by_most[most[reads[index]]]
                by_face = faced_worth.get(combo, {}).get(index, {})
                landed[index] = max((by_face.get(face, 0.0) for face in faces), default=0.0)
            return landed, costs_at

        unfed = [index for index in in_order if index not in fed_faces]
        fed = [index for index in in_order if index in fed_faces]

        def fill(reach=None, prefixes=None):
            """{combo: its bounds}; with a reach, the casts reading a fed counter come last, on the bound of the others."""
            if reach is not None:
                found = {}
                for combo, landed in worth.items():
                    if not any(count and index in held_back for index, count in zip(tracked, combo)):
                        others = prefixes.get(combo)
                        if others is None:
                            others = prefixes[combo] = bound_of(combo, landed, among=unfed)
                        found[combo] = (bound_of(combo, *within(combo, landed, reach), among=fed, start=others),
                                        None, None)
                return found
            return {combo: (bound_of(combo, landed, dealt_at_will=True), bound_of(combo, landed),
                            cards_at_most(landed))
                    if point_of else (bound_of(combo, landed), None, None)
                    for combo, landed in worth.items()
                    if not any(count and index in held_back for index, count in zip(tracked, combo))}

        def cards_at_most(landed):
            """[{card: the most it can add to a cast this AP buys}] for each AP."""
            most, at = {}, [None] * (room + 1)
            readers = sorted(point_of, key=lambda index: net_costs[index])
            for left in range(room + 1):
                while readers and net_costs[readers[0]] <= left:
                    index = readers.pop(0)
                    most = dict(most)
                    for card, worth_of in spells[index].hand['raises'].items():
                        most[card] = max(most.get(card, 0.0), worth_of * landed[point_of[index]])
                at[left] = most
            return at

        def bound_of(combo, landed, costs_at=None, dealt_at_will=False, among=None, start=None):
            standing_now = {index for index, count in zip(tracked, combo) if count}
            bound = [0.0] * (room + 1) if start is None else list(start)
            # The casts leaving a mark last: what they leave is worth the removals the AP of the others buys
            # and those reading the cards too: the AP of the others bought what they read
            for index in in_order if among is None else among:
                if (index in held_back or index in tracked and limits[index]
                        or standing_now.intersection(blockers[index])):
                    continue
                cost = int(costs_at[index]) if costs_at and index in costs_at else int(net_costs[index])
                if index in point_of:
                    point, most = landed[point_of[index]], dealt_at_best[index][1][1]
                    queen = spells[index].hand['raises'].get(drawn_by.get(index), 0)
                    others = bound
                    bound = list(others)
                    for copies in range(1, casts_of(index) + 1):
                        for left in range(copies * cost, room + 1):
                            apart = left - copies * cost
                            total = others[apart] + copies * landed[index] + point * (
                                copies * most if dealt_at_will
                                else min(copies * most, raise_within[index][apart] + (copies - 1) * queen))
                            if total > bound[left]:
                                bound[left] = total
                    continue
                if not cost:
                    bound = [left + casts_of(index) * landed[index] for left in bound]
                    continue
                for _copy in range(casts_of(index)):
                    for left in range(room, cost - 1, -1):
                        total = bound[left - cost] + landed[index]
                        if index in marks_left_by:
                            total += (min(set_off_within[marks_left_by[index]][left - cost], spells[index].mark['hits'])
                                      * landed[marks_left_by[index]])
                        if total > bound[left]:
                            bound[left] = total
            return bound
        return (rows, worth, fill, tracked, {spells[index].name: (place, set_off_within[place])
                                             for index, place in marks_left_by.items()},
                drawn_by)

    def element_ceilings(seeds, worth, tracked, own_ranges, casts_of, room):
        """The ElementCeilings of these casts standing, None when one cannot be told."""
        def at(points):
            return ((ELEMENTS, (points, 1.0, NO_STEAL)),)

        most_points = most_lift(combinations, spells)
        nothing = [(0.0, 0.0, 0.0)] * len(spells)
        landed_by = {combo: list(nothing) for combo in worth}
        try:
            for counts, pending, fitting, combo, _spent in seeds:
                for index in fitting:
                    on = True if gates[index] is not None else None
                    found = landed_by[combo][index]
                    for own in own_ranges.get(index, (counts[index],)):
                        cast = counts if own == counts[index] else counts[:index] + (own,) + counts[index + 1:]
                        signature = signature_of(cast, pending)
                        for view, face in views_by_element(index):
                            low, high = (gain_of(index, cast, pending, signature, on, view, face, lift=at(points))
                                         for points in (0, most_points))
                            raised = 0.0
                            if face and face[0] == 'raise':
                                face = ('raise', raise_at(spells[index], most_raising))
                                raised = gain_of(index, cast, pending, signature, on, as_face(spells[index], face),
                                                 face, lift=at(most_points)) - high
                            found = tuple(map(max, found, (low, high, raised)))
                    if not all(0.0 <= value < float('inf') for value in found):
                        return None
                    landed_by[combo][index] = found
        except Exception:
            scores.clear()
            return None
        for combo, landed in landed_by.items():
            for place, count in enumerate(combo):
                before = landed_by.get(combo[:place] + (count - 1,) + combo[place + 1:]) if count else None
                if before is not None:
                    landed[:] = [tuple(map(max, *both)) for both in zip(landed, before)]
        # A chord bounds every lift under the most, but for the few units rounding can add
        slack = [ROUNDINGS * max((len(alternative) for alternative in spell.alternatives), default=0)
                 for spell in spells]
        waits = frozenset(index for index in twins if ap_steps[index][0] is None)
        found = ElementCeilings(spells, [int(cost) for cost in net_costs], limits, caps,
                                list(map(casts_of, range(len(spells)))), tracked, blockers, waits, held_back, {
            combo: [(low and low + more, (high - low) / most_points, raised)
                    for (low, high, raised), more in zip(landed, slack)] for combo, landed in landed_by.items()}, room)
        return found if found.fits() else None

    def views_by_element(index):
        return ([(as_face(spells[index], face), face) for face in faces_to_land(spells[index])]
                if by_element[index] else [(None, None)])

    # {cast reading a counter only trap hits feed: [(faces, AP it costs at most) of each value the counter can hold]}
    feeders = {name: spell for name, spell in marking.items() if spell.mark.get('steps')} if counting else {}

    def fed_reach():
        """The counters only trap hits feed, with what their casts read at each most: empty when unbounded."""
        fed_places, fed_tops, fed_rises, fed_faces, fed_costs = (), (), (), {}, ()
        if feeders and all(spell.mark['placed'] and not spell.mark.get('rides') for spell in feeders.values()):
            fed_faces = {index: None for index in range(len(spells)) if reads[index] is not None
                         and spells[index].counter.get('fed') and index not in twins and index not in faced_slots
                         and not by_hand[index] and not scales[index] and not removing[index]
                         and spells[index].name not in marking}
            fed_places = tuple(sorted({reads[index] for index in fed_faces}))
        tops, rises, costs_by_value = [], [], []
        for position in fed_places:
            fed_by = [spell.mark['steps'].get(counter_ids[position]) or () for spell in feeders.values()]
            own = [moves for step in steps if step is not None and step[0] == position for moves in (step[1],)]
            values, grown = {level_at_start[position]}, True
            while grown and len(values) <= MAX_CASTS:
                grown = False
                for value in sorted(values):
                    for moves in fed_by + own:
                        after = counter_after(moves, value)
                        if after not in values:
                            values.add(after)
                            grown = True
            rise = max(max((max(step, 0) for step, _gates in moves), default=0) for moves in fed_by)
            if (grown or any(counter_after(moves, value) > value for moves in own for value in values)
                    or any(counter_after(moves, value) > value + rise for moves in fed_by for value in values)):
                fed_faces = {}
                break
            tops.append(max(values))
            rises.append(rise)
            costs_by_value.append({})
            for index in fed_faces:
                if reads[index] == position:
                    views = spells[index].counter_views
                    fed_faces[index] = {}
                    for most in range(min(values), max(values) + 1):
                        faces = frozenset(counter_face(spells[index].counter, value)
                                          for value in values if value <= most)
                        fed_faces[index][most] = ((faces, min(views[face].cost for face in faces) - gains[index])
                                                  if faces <= views.keys() else None)
                    for value in values:
                        face = counter_face(spells[index].counter, value)
                        if face in views:
                            cost = int(views[face].cost - gains[index])
                            costs_by_value[-1][value] = min(costs_by_value[-1].get(value, cost), cost)
        if not fed_faces or any(None in by_most.values() for by_most in fed_faces.values()):
            fed_faces, fed_places = {}, ()
        else:
            fed_tops, fed_rises, fed_costs = tuple(tops), tuple(rises), tuple(costs_by_value)
        return fed_places, fed_tops, fed_rises, fed_faces, fed_costs

    fed_places, fed_tops, fed_rises, fed_faces, fed_costs = fed_reach()
    # {combo: {cast reading a fed counter: {face: what it lands at most}}}
    faced_worth = {}
    # The most trap hits the AP buys: removals that set them off, and casts laying them
    fed_room = {}
    settable = {}
    reaches = {}
    ceilings_and_rows = ceilings()
    if ceilings_and_rows is None or combinations or dealing or not fed_room or any(
            index in ceilings_and_rows[3] for index in fed_faces):
        fed_places = ()

    def hits_within(left, waited):
        """The most trap hits waiting or laid that the removals this AP buys set off."""
        key = (left, waited)
        hits = settable.get(key)
        if hits is None:
            removals, lays = fed_room['removals'], fed_room['lays']
            hits = settable[key] = max(min(removals[spent], waited + lays[left - spent])
                                       for spent in range(left + 1))
        return hits

    def reach_of(ap_left, level, waiting):
        """The most each fed counter can hold when a cast to come reads it: its value and a step for each trap hit set off with the AP that cast leaves."""
        waited = sum(hits for name, hits in waiting if name in feeders)
        left = min(int(ap_left), len(fed_room['removals']) - 1)
        now = tuple(level[position] for position in fed_places)
        key = (left, waited, now)
        found = reaches.get(key)
        if found is None:
            found = []
            for value, top, rise, cost_of in zip(now, fed_tops, fed_rises, fed_costs):
                most = value
                for wanted in range(top, value, -1):
                    cost = cost_of.get(wanted)
                    if (cost is not None and cost <= left
                            and wanted <= value + rise * hits_within(left - cost, waited)):
                        most = wanted
                        break
                found.append(most)
            found = reaches[key] = tuple(found)
        return found

    filled_at = {}

    def filled_for(reach):
        found = filled_at.get(reach)
        if found is None:
            found = filled_at[reach] = fill(reach, filled_at.setdefault('prefixes', {}))
        return found

    too_low = {}
    reachable = {}
    grown_sets = {}

    def ceiling(ap_left, combo, waiting=(), reach=None):
        """No turn lands more with this AP once the casts of combo stand and these marks wait: the best of the sets they can grow into, a fed counter held to its reach."""
        found = reachable.get((ap_left, combo, waiting, reach))
        if found is None:
            sets = grown_sets.get((combo, reach))
            if sets is None:
                sets = grown_sets[(combo, reach)] = []
                for grown_to, bound in filled_for(reach).items():
                    spent = 0
                    total = drawn = 0.0
                    for index, count, now in zip(tracked, grown_to, combo):
                        if count != now:
                            if count < now:
                                break
                            spent += (count - now) * net_costs[index]
                            total += (count - now) * worth[grown_to][index]
                            if index in drawn_by:
                                drawn += (count - now) * bound[2][-1].get(drawn_by[index], 0.0)
                    else:
                        sets.append((spent, total, drawn) + bound + (worth[grown_to],))
            standing_marks = [marks_at_most[name] + (hits,) for name, hits in waiting]
            found = max((total + bound[int(ap_left - spent)]
                         + sum(min(hits, most[int(ap_left - spent)]) * landed[place]
                               for place, most, hits in standing_marks)
                         for spent, total, _drawn, bound, _by_cards, _cards, landed in sets if spent <= ap_left),
                        default=0.0)
            reachable[(ap_left, combo, waiting, reach)] = found
        return found

    def ceiling_with(hand, ap_left, combo):
        """The ceiling when the casts to come read these cards and those they draw, each card once."""
        key = (ap_left, combo, hand)
        found = reachable.get(key)
        if found is None:
            found = 0.0
            for spent, total, drawn, _bound, by_cards, cards, _landed in grown_sets[(combo, None)]:
                if spent <= ap_left:
                    left = int(ap_left - spent)
                    total += drawn + by_cards[left]
                    for card in hand or ():
                        total += cards[left].get(card, 0.0)
                    found = max(found, total)
            reachable[key] = found
        return found

    def bounded(ap_left, counts, pending, marked, level, faced, place, held, needed=0.0):
        """The best turn from here, None when it stays under needed."""
        key = (ap_left, counts, pending, marked, level, faced, place, held)
        found = best.get(key)
        if found is not None:
            return found
        if needed > 0.0 and key in too_low and too_low[key] <= needed:
            return None
        checkpoint()
        combo = tuple(counts[index] for index in tracked)
        row = None
        signature = None
        options = []
        for index in candidates_at(ap_left):
            limit = limits[index]
            if limit and counts[index] >= limit:
                continue
            back, after_place = gains[index], place
            if stepping:
                step = ap_steps[index][place]
                if step is None or (index in twins and limit
                                    and counts[index] + counts[twins[index]] >= limit):
                    continue
                back, after_place, _bare = step
            if (needs[index] or forbids[index] or changing[index]) and not allowed(index, held):
                continue
            blocked = blockers[index]
            if blocked and any(counts[other] for other in blocked):
                continue
            if counting:
                spell, face = view_of(index, level)
                spent = spell.cost
            else:
                spell = face = None
                if viewed[index]:
                    spell, face = dealt(index, held)
                spent = costs[index]
            spent += growths[index] * min(counts[index], growth_caps[index])
            if spent > ap_left:
                continue
            if scoreless[index]:
                gained = 0.0
            elif counting:
                gained = gain_of(index, counts, pending, signature_of(counts, pending, faced),
                                 on_of(index, marked), spell, face, faced, lift_of(held))
            elif gauge is not None:
                if signature is None:
                    signature, lift = signature_of(counts, pending), lift_of(held)
                gained = gain_of(index, counts, pending, signature, on_of(index, marked), lift=lift)
            elif combinations:
                if signature is None:
                    signature, lift = signature_of(counts, pending), lift_of(held)
                gained = gain_of(index, counts, pending, signature, on_of(index, marked), spell, face, lift=lift)
            else:
                if row is None:
                    row = rows.get(row_signature_of(counts, pending))
                    if row is None:
                        raise _Unbounded()
                gained = row[index]
                if gained is None:
                    raise _Unbounded()
                if index in grown or gates[index] is not None or lent or face:
                    if signature is None:
                        signature = signature_of(counts, pending)
                    gained = gain_of(index, counts, pending, signature, on_of(index, marked), spell, face,
                                     lift=lift_of(held))
            if removing[index]:
                gained += set_off_gain(index, held, counts, pending, faced, on=on_of(index, marked))
            left = max(ap_left - spent + back, 0)
            stood = combo
            if index in tracked and counts[index] < caps[index]:
                stood = tuple(count + (other == index) for other, count in zip(tracked, combo))
            waiting = (told_by(held_after(index, held, counts), MARK)
                       if marking and (index in leaving or told_by(held, MARK)) else ())
            most = (element_ceiling(int(left), stood, told_by(held_after(index, held, counts), ELEMENTS))
                    if combinations else ceiling(left, stood, waiting, reach_of(
                        left, level_after(index, level, held, counts), waiting) if fed_places else None))
            options.append(((gained + most) * CEILING_MARGIN, index, gained, left,
                            face, after_place, stood))
        options.sort(key=itemgetter(0), reverse=True)
        top = 0.0
        chosen = None
        for hope, index, gained, left, face, after_place, stood in options:
            floor = max(top, needed)
            if hope < floor:
                break
            next_held = held_after(index, held, counts)
            if dealing:
                hand = told_by(next_held, HAND)
                # No cast this AP buys reads the cards any more: hands that differ by them alone are one
                if left < reading_cost:
                    next_held = (next_held - {(HAND, hand)}) | {(HAND, EMPTY)}
                elif drawn_by and (gained + ceiling_with(hand, left, stood)) * CEILING_MARGIN < floor:
                    continue
            count = counts[index]
            after = (counts[:index] + ((count + 1) if count < caps[index] else count,)
                     + counts[index + 1:])
            if stepping:
                after_place = place_after(index, after, left, after_place)
            turn = bounded(left, after, pending_after(index, pending),
                           marked_after(index, marked),
                           level_after(index, level, held, counts) if counting else level,
                           faced_after(index, faced, face) if counting else faced,
                           after_place, next_held,
                           floor / CEILING_MARGIN - gained)
            if turn is not None:
                total, order = turn
                total += gained
                if total > top or (total == top and chosen is not None
                                   and (len(order), index) < (len(chosen[2]), chosen[0])):
                    top = total
                    chosen = (index, gained, order)
            if checkpoint():
                break
        if top < needed:
            too_low[key] = min(needed, too_low.get(key, needed))
            return None
        outcome = ((top, ((chosen[0], chosen[1]),) + chosen[2]) if chosen is not None
                   else (0.0, ()))
        best[key] = outcome
        return outcome

    drawn_by = {}
    leaving = frozenset(index for index, spell in enumerate(spells) if spell.name in marking)
    if combinations and ceilings_and_rows is not None:
        tracked, element_ceiling = ceilings_and_rows.tracked, ceilings_and_rows.ceiling
    elif ceilings_and_rows is not None:
        rows, worth, fill, tracked, marks_at_most, drawn_by = ceilings_and_rows

    def turn_with(ap_left):
        total = None
        if ceilings_and_rows is not None:
            if combinations:
                ceilings_and_rows.kept.clear()
            else:
                filled_at.clear()
            try:
                total, order = from_the_best_start(bounded, ap_left, (0,) * len(spells),
                                                   (0,) * len(ending), marked_at_start,
                                                   level_at_start, faced_at_start, 0)
            except _Unbounded:
                best.clear()
                total = None
        if total is None:
            total, order = from_the_best_start(search, ap_left, (0,) * len(spells), 0,
                                               (0,) * len(ending), marked_at_start,
                                               level_at_start, faced_at_start, 0)
        if not checkpoint():
            return total, [(spells[index].name, gained) for index, gained in order]
        best.clear()
        dived = from_the_best_start(search, ap_left, (0,) * len(spells), 0, (0,) * len(ending),
                                    marked_at_start, level_at_start, faced_at_start, 0)
        total, order = max((total, order), dived, key=itemgetter(0))
        return total, UnfinishedTurn((spells[index].name, gained) for index, gained in order)

    def search_again(wanted, ap_left):
        held_back.clear()
        held_back.update(index for index, spell in enumerate(spells) if spell.name not in wanted)
        for kept in (affordable, best, too_low, reachable, grown_sets):
            kept.clear()
        return turn_with(min(ap_left, ap))

    if again is not None:
        again.append(search_again)
    return turn_with(ap)


def same_turn(stats, spells, ap, order, standing=None, game_version=None, pushback=False,
              caster_level=0, target=None, target_states=None, struck=None):
    """The casts of an order best_turn found, [(spell name, damage)] as it counts them on this target, None when it cannot replay them; struck, a list, receives the outcomes of each."""
    if not order:
        return []
    settle_buffs(spells, stats)
    turn = _search_best_turn(stats, spells, ap, standing=standing, game_version=game_version,
                             pushback=pushback, caster_level=caster_level, target=target,
                             target_states=target_states, casts=[name for name, _damage in order], struck=struck)
    return turn and turn[1]


def one_cast_damage(stats, castable, standing=None, game_version=None, pushback=False,
                    caster_level=0, target=None, target_states=None, reach=MIXED,
                    distance=MIN_DISTANCE):
    """(burst, delayed) mean damage of the first cast of this spell alone, crit odds weighted."""
    spells = without_unfed_counters(within_reach([castable], reach, distance, range_of(stats)))
    if not spells:
        return 0.0, 0.0
    settle_buffs(spells, stats)
    if reads_element(spells[0]):
        # Priced on the state it lands most on, with no combination made
        spells = [copy.copy(spells[0])]
        del spells[0].elements
    gauge = gauge_of(spells)
    if gauge is not None and gauge['start'] in gauge_bars(spells[0], gauge):
        spells = [copy.copy(spells[0])]
        # Priced at the nearest value it can be cast at
        spells[0].gauge = dict(gauge, start=min(
            (value for value in range(gauge['values'])
             if value not in gauge_bars(spells[0], gauge)), default=gauge['start'],
            key=lambda value: abs(value - gauge['start'])))
    _total, order = _search_best_turn(dict(stats), spells, max(first_cost(spells[0]), 1),
                                      standing=standing, game_version=game_version,
                                      pushback=pushback, caster_level=caster_level,
                                      target=target, target_states=target_states)
    if not order:
        return 0.0, 0.0
    first = order[:1]
    delayed = delayed_by_cast(stats, spells, first, standing=standing,
                              game_version=game_version, target=target)[0]
    return first[0][1] - delayed, delayed


BEST_TURN_CACHE_SECONDS = 6 * 60 * 60
BEST_TURN_REVISION = 8
_PLAIN_TYPES = (type(None), bool, int, float, str)
_DAMAGE_ROW_MODULES = ('dofus_constants', 'dofus_constants_beta', 'dofus_constants_dofus2')


class _Unkeyed(Exception):
    pass


def _keyed_class(kind):
    if kind in (DamageTaken, HpShare, SpellModifier):
        return True
    return (kind.__qualname__ in ('BaseDamage', 'DamageDigest')
            and kind.__module__.rsplit('.', 1)[-1] in _DAMAGE_ROW_MODULES)


class _TurnKey(object):

    def __init__(self):
        self.parts = []
        self.places = {}
        self.kept = []

    def _place(self, value):
        place = self.places.get(id(value))
        if place is not None:
            self.parts.append(('place', place))
            return False
        self.places[id(value)] = len(self.kept)
        self.kept.append(value)
        return True

    def add(self, value):
        kind = type(value)
        if kind in _PLAIN_TYPES:
            self.parts.append((kind.__name__, value))
        elif not self._place(value):
            return
        elif kind is list or kind is tuple:
            self.parts.append((kind.__name__, len(value)))
            for item in value:
                self.add(item)
        elif kind is dict:
            self.parts.append(('dict', len(value)))
            for name, item in value.items():
                self.add(name)
                self.add(item)
        elif kind is set or kind is frozenset:
            if any(type(item) not in _PLAIN_TYPES for item in value):
                raise _Unkeyed(kind)
            self.parts.append((kind.__name__, sorted(repr((type(item).__name__, item))
                                                     for item in value)))
        elif _keyed_class(kind):
            self._fields(value, vars(value))
        else:
            raise _Unkeyed(kind)

    def _fields(self, value, fields):
        self.parts.append(('object', type(value).__module__, type(value).__qualname__,
                           len(fields)))
        for name, item in fields.items():
            self.add(name)
            self.add(item)

    def add_castable(self, castable):
        kind = type(castable)
        if kind is not Castable and kind is not WeaponCastable:
            raise _Unkeyed(kind)
        if not self._place(castable):
            return
        fields = dict(vars(castable))
        fields.pop('late_by_effect', None)
        faces = fields.pop('buff_faces', None)
        if faces:
            fields['buff_shares'] = [faces.get(id(effect)) for effect in castable.every_buff]
        views = fields.pop('counter_views', None)
        gauge_views = fields.pop('gauge_views', None)
        state_view = fields.pop('state_view', None)
        held_views = fields.pop('held_views', None)
        mark_hit = fields.pop('mark_hit', None)
        if kind is Castable:
            fields['spell'] = castable.spell.buff_scaling
        else:
            fields.pop('weapon', None)
        self._fields(castable, fields)
        for face, view in sorted((views or {}).items()):
            self.add(face)
            self.add_castable(view)
            self.add_late(view)
        for value, view in sorted((gauge_views or {}).items()):
            self.add(('gauge', value))
            self.add_castable(view)
            self.add_late(view)
        if state_view is not None:
            self.add('state_view')
            self.add_castable(state_view)
            self.add_late(state_view)
        for state, view in sorted((held_views or {}).items()):
            self.add(('held', state))
            self.add_castable(view)
            self.add_late(view)
        if mark_hit is not None:
            self.add('mark_hit')
            self.add_castable(mark_hit)
            self.add_late(mark_hit)

    def add_late(self, castable):
        late = vars(castable).get('late_by_effect')
        if late is None:
            self.parts.append(('late', None))
            return
        if type(late) is not dict:
            raise _Unkeyed(type(late))
        self.parts.append(('late', len(late)))
        for found, when in late.items():
            self.parts.append(('at', self.places.get(found, -1)))
            self.add(when)


def _turn_key(stats, spells, ap, crit, standing, game_version, pushback, caster_level,
              target=None, target_states=None, reach=MIXED):
    kept = _within_ap(spells, ap)
    key = _TurnKey()
    key.parts.append(('best_turn', BEST_TURN_REVISION))
    for value in (game_version, get_current_game_version(),
                  getattr(settings, 'SITE_VERSIONS', {}).get(game_version, ''),
                  ap, crit, pushback, caster_level, standing, dict(stats)):
        key.add(value)
    key.add(sorted((index, sorted(others))
                   for index, others in _variant_partners(kept, game_version).items()))
    key.add(len(kept))
    for castable in kept:
        key.add_castable(castable)
    for castable in kept:
        key.add_late(castable)
    if target is not None:
        key.add(('target', target.key_parts(), load_rules(target.version).key()))
    if target_states:
        key.add(('target_states', sorted(target_states)))
    key.add(('reach', reach))
    return 'best_turn:' + hashlib.sha256(repr(key.parts).encode('utf-8')).hexdigest()


def best_turn(stats, spells, ap, crit=False, standing=None, game_version=None,
              pushback=False, caster_level=0, target=None, target_states=None, reach=MIXED,
              distance=MIN_DISTANCE, again=None):
    """(total, [(spell name, damage), ...]) for the best single turn fitting the AP."""
    spells = _armed_spells(spells, standing, game_version)
    spells = within_reach(spells, reach, distance, range_of(stats))
    settle_buffs(spells, stats)
    key = None
    if type(spells) in (list, tuple) and type(stats) is dict:
        try:
            key = _turn_key(stats, spells, ap, crit, standing, game_version, pushback,
                            caster_level, target, target_states, reach)
        except Exception:
            key = None

    def search():
        return _search_best_turn(stats, spells, ap, crit, standing, game_version, pushback,
                                 caster_level, target, target_states, again=again)

    return search() if key is None else kept_answer(key, search, BEST_TURN_CACHE_SECONDS)
