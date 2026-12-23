#!/usr/bin/env python3
"""Extract Dofus Retro damage spells per class from the spell lang files.

    python get_spells_retro.py [--raw-dir retro_raw] [--module-out PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Retro effect id -> element. 96-100 damage, 91-95 steals
DAMAGE_EFFECTS = {96: 'water', 97: 'earth', 98: 'air', 99: 'fire', 100: 'neutral',
                  91: 'water', 92: 'earth', 93: 'air', 94: 'fire', 95: 'neutral'}

STEAL_EFFECTS = frozenset((91, 92, 93, 94, 95))

# "PDV rendus", raised by Intelligence
HEAL_EFFECT = 108
HEAL_TOKEN = 'heal_fire'

# Not read: 88, 89 and 672 hit for a share of the caster's HP


# Retro numbers its effects its own way: 138 is % damage there, our Power
CHARACTERISTIC_EFFECTS = {118: 'buff_str', 119: 'buff_agi', 123: 'buff_cha',
                          126: 'buff_int', 125: 'buff_vit', 138: 'buff_pow',
                          # A steal raises its caster by what it takes
                          271: 'buff_str', 268: 'buff_agi', 266: 'buff_cha', 269: 'buff_int'}
# Dommages and % critical hits, read when the game does not draw them
FLAT_BUFF_EFFECTS = {112: 'buff_dam', 115: 'buff_ch'}
# "dommages physiques"; the client's help page 33 counts Earth and Neutral as physical
PHYSICAL_DAMAGE_EFFECT = 142
PHYSICAL_DAMAGE_BUFFS = ('buff_neutdam', 'buff_earthdam')
WEAPON_MASTERY_EFFECT = 165
# On an item, in hexadecimal: teaches the spell of the spell level its third number names
TEACHES_A_SPELL_EFFECT = '25c'
# An item only one class uses asks for it so
CLASS_CRITERION = 'PG='
WEAPON_MASTERY_CATEGORY = 4
WEAPON_MASTERY_BUFF = 'buff_base_weapon'
# A row without a die starts one slot earlier: turns, percent, item type of the weapon
MASTERY_TURNS_SLOT, MASTERY_PERCENT_SLOT, MASTERY_WEAPON_SLOT = 3, 5, 6
WEAPON_OF_ITEM_TYPE = {2: 'Bow', 3: 'Wand', 4: 'Staff', 5: 'Dagger', 6: 'Sword', 7: 'Hammer', 8: 'Shovel', 19: 'Axe'}
ROW_EFFECTS = {effect: (token,) for effect, token in
               {**DAMAGE_EFFECTS, **CHARACTERISTIC_EFFECTS, **FLAT_BUFF_EFFECTS}.items()}
ROW_EFFECTS[PHYSICAL_DAMAGE_EFFECT] = PHYSICAL_DAMAGE_BUFFS

# spells_view translates this label
RANDOM_ELEMENT_LABEL = 'Hit in one random element'

# Elemental rows that are one random roll; 1.29 says so only in the text
ONE_ELEMENT_AT_RANDOM = {
    109: "ou d'eau",                       # Ecaflip, Bluff
    364: 'dans un élément de façon aléatoire',   # Boomerang perfide
}


# Slot 3 of an effect row is its chance in percent; one draw sums to 100
CHANCE_SLOT = 3
# Slot 4 is how many turns the row lasts
DURATION_SLOT = 4
# One two-letter zone per row
ZONES_SLOT = 5

# What a damage row that lasts turns waits for; the site reads this
OVER_TURNS = 'later_turn'
# The same, on a hit a trap waits with
TRAP_THEN_OVER_TURNS = 'trap_then_later_turn'


# 400 places a trap, 401 a start-of-turn glyph, 402 an end-of-turn glyph
PLACED_BY_EFFECT = {
    400: ('trap', 'trap'),
    401: ('glyph', 'turn_begin'),
    402: ('glyph', 'turn_end'),
}

# A placing row has no dice string; from its end: effect id, placed spell, rank
PLACED_SPELL_SLOT = -2
PLACED_RANK_SLOT = -3

# Damage that waits for someone to set the thing off; the rest is only late
PLACED_WAITS = frozenset(('trap',))

# spells_view translates these heads
PLACED_LABELS = {'trap': 'Trap damage', 'glyph': 'Glyph damage'}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _placed_child(effect):
    """(effect id, placed spell id, rank) of a placing row, else None."""
    if (not isinstance(effect, list) or len(effect) < 3
            or effect[-1] not in PLACED_BY_EFFECT):
        return None
    child, rank = effect[PLACED_SPELL_SLOT], effect[PLACED_RANK_SLOT]
    if not _is_int(child) or not _is_int(rank) or rank < 1:
        return None
    return effect[-1], child, rank


def _screen_placed_rows(child, child_id, ranks):
    """Stop if a placed thing's damage row is drawn at a chance."""
    for rank in sorted({rank for rank in ranks if rank}):
        level = child.get('l%d' % rank)
        if not isinstance(level, list) or len(level) < 2:
            continue
        for effects in (level[-2], level[-1]):
            for effect in (effects or []):
                if (isinstance(effect, list) and len(effect) > CHANCE_SLOT
                        and effect[-1] in DAMAGE_EFFECTS
                        and effect[CHANCE_SLOT]):
                    raise SystemExit(
                        'retro spell %s rank %s draws its damage rows at a '
                        'chance; this reader settles such rows per spell in '
                        'ONE_ELEMENT_AT_RANDOM, so read it before '
                        'regenerating' % (child_id, rank))


def decode_placed(spell, spells_root):
    """One block per placed thing: the child's rows at the rank each level places."""
    if not spells_root:
        return []
    levels = [lv for lv in LEVELS if lv in spell]
    placements = {}
    for index, lv in enumerate(levels):
        arr = spell[lv]
        if not isinstance(arr, list) or len(arr) < 2:
            continue
        for effect in (arr[-1] or []):
            found = _placed_child(effect)
            if found is None:
                continue
            effect_id, child_id, rank = found
            ranks = placements.setdefault((effect_id, child_id),
                                          [None] * len(levels))
            if ranks[index] is None:
                ranks[index] = rank
    blocks = []
    for (effect_id, child_id), ranks in placements.items():
        child = spells_root.get(str(child_id))
        if not isinstance(child, dict):
            continue
        per_level = []
        over_turns = _over_turns([child['l%d' % rank] for rank in ranks if rank], child_id)
        for rank in ranks:
            decoded = decode_level(child.get('l%d' % rank)) if rank else {}
            per_level.append({token: value for token, value in decoded.items()
                              if not str(token).startswith('buff_')})
        elements = []
        for decoded in per_level:
            for elem in decoded:
                if elem not in elements:
                    elements.append(elem)
        if not elements:
            continue
        _screen_placed_rows(child, child_id, ranks)
        kind, when = PLACED_BY_EFFECT[effect_id]
        block = {'kind': kind, 'effect_id': effect_id, 'spell_id': child_id,
                 'ranks': ranks, 'elements': elements, 'per_level': per_level,
                 'over_turns': over_turns}
        block['waits' if when in PLACED_WAITS else 'lands'] = when
        blocks.append(block)
    return blocks


def _own_groups(elements):
    """The spell's own rows as one group, buff rows one each."""
    hits = [index for index, token in enumerate(elements)
            if not str(token).startswith('buff_')]
    groups = [('', hits)] if hits else []
    groups.extend(('', [index]) for index, token in enumerate(elements)
                  if str(token).startswith('buff_'))
    return groups


def _screen_random_element(spell, spell_id):
    """Stop if the text or the draw no longer says one random element."""
    quote = ONE_ELEMENT_AT_RANDOM.get(spell_id)
    if quote is None:
        return
    text = (spell.get('d') or '').lower()
    if quote not in text:
        raise SystemExit(
            'retro spell %s no longer says %r, so nothing says its elemental '
            'rows are one roll rather than several hits. Re-read Ankama '
            'before regenerating. It now says: %r'
            % (spell_id, quote, (spell.get('d') or '')[:160]))
    for rank in ('l1', 'l2', 'l3', 'l4', 'l5', 'l6'):
        level = spell.get(rank)
        if not isinstance(level, list) or len(level) < 2:
            continue
        for effects in (level[-2], level[-1]):
            chances = [effect[CHANCE_SLOT] for effect in (effects or [])
                       if isinstance(effect, list)
                       and len(effect) > CHANCE_SLOT and effect[CHANCE_SLOT]]
            if not chances:
                continue
            if sum(chances) != 100 or len(set(chances)) != 1:
                raise SystemExit(
                    'retro spell %s rank %s is no longer drawn evenly: its '
                    'rows carry %s. The turn averages its faces, so re-read '
                    'Ankama before regenerating.'
                    % (spell_id, rank, chances))


def emit_aggregates(spell_id, elements):
    """One group per row when the rows are one roll, else None."""
    if spell_id not in ONE_ELEMENT_AT_RANDOM:
        return None
    if len(elements) < 2 or any(str(t).startswith('buff_') for t in elements):
        return None
    return [(RANDOM_ELEMENT_LABEL if index == 0 else '', [index])
            for index in range(len(elements))]


# Buffs that are not the caster's; the target codes in slot 5 can't tell
NOT_A_SELF_BUFF = {
    # Ecaflip, Roulette: one random effect, on random targets
    101: 'sur vos adversaires',
    # Osamodas, Resistance Naturelle: summons and allies only
    32: 'des invocations',
    # Osamodas, Crocs du Mulou
    29: 'des invocations',
    # Osamodas, Cri de l'Ours
    23: 'des invocations',
}

# Words in a buff description that name someone other than the caster
SOMEBODY_ELSE = ('invocation', 'alli', 'adversaire', 'ennemi',
                 'autres personnages')

BUFFS_THE_CASTER_TOO = {
    # Enutrof, Cupidite: every player, the caster included
    52: 'tous les joueurs',
    # Iop, Puissance
    153: 'le lanceur ou un alli',
    # Iop, Guide de Bravoure
    147: 'du lanceur et de ses alli',
    # Iop, Amplification
    148: 'son lanceur d\'augmenter',
    # Iop, Compulsion: cast from range 0, the caster's own cell
    144: 'd\'un alli',
    # Ecaflip, Perception
    113: 'au lanceur et',
}


def _not_a_self_buff(spell, spell_id):
    """True when this spell's buff rows are not the caster's."""
    quote = NOT_A_SELF_BUFF.get(spell_id)
    if quote is None:
        return False
    text = str(spell.get('d') or '')
    if quote.lower() not in text.lower():
        raise SystemExit(
            'retro spell %s no longer says %r; re-read its description before '
            'trusting this exclusion' % (spell_id, quote))
    return True


def _screen_kept_buff(spell, spell_id):
    """Stop if a kept buff's description names someone else."""
    text = str(spell.get('d') or '')
    lowered = text.lower()
    named = [word for word in SOMEBODY_ELSE if word in lowered]
    if not named:
        return
    quote = BUFFS_THE_CASTER_TOO.get(spell_id)
    if quote is None:
        raise SystemExit(
            'retro spell %s (%s) keeps a characteristic buff and its own '
            'description names %s. Settle it in NOT_A_SELF_BUFF or in '
            'BUFFS_THE_CASTER_TOO before regenerating. Ankama wrote: %r'
            % (spell_id, spell.get('n'), '/'.join(named), text[:160]))
    if quote.lower() not in lowered:
        raise SystemExit(
            'retro spell %s no longer says %r; re-read it before trusting that '
            'the caster is among those it buffs' % (spell_id, quote))

# Standard Dofus class id -> Fashionista class name (Retro = the original 12).
CLASS_ID_TO_NAME = {
    1: 'Feca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xelor', 6: 'Ecaflip',
    7: 'Eniripsa', 8: 'Iop', 9: 'Cra', 10: 'Sadida', 11: 'Sacrier', 12: 'Pandawa',
}

LEVELS = ('l1', 'l2', 'l3', 'l4', 'l5', 'l6')


def dice_range(d):
    """'1d5+1' -> (2, 6); '0d0+8' -> (8, 8); None for unparseable."""
    m = re.match(r'(\d+)d(\d+)([+-]\d+)?', d or '')
    if not m:
        return None
    x, y, z = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if y == 0:
        return (z, z)
    return (x + z, x * y + z)


def _collect(effect_list):
    """One effect list -> {row token: (min, max)}, strongest line per token."""
    out = {}
    for e in (effect_list or []):
        if isinstance(e, list) and len(e) >= 2 and e[-1] in ROW_EFFECTS:
            rng = dice_range(e[0])
            if rng:
                for elem in ROW_EFFECTS[e[-1]]:
                    prev = out.get(elem)
                    if prev is None or rng[0] + rng[1] > prev[0] + prev[1]:
                        out[elem] = rng
    return out


def decode_level(level_arr):
    """Spell level array -> {element: (normal_range, crit_range)}."""
    if not isinstance(level_arr, list) or len(level_arr) < 2:
        return {}
    critical, normal = _collect(level_arr[-2]), _collect(level_arr[-1])
    result = {}
    tokens = list(('water', 'earth', 'air', 'fire', 'neutral'))
    tokens += sorted((set(critical) | set(normal)) - set(tokens))
    for elem in tokens:
        hit, crit = normal.get(elem), critical.get(elem)
        if not hit and not crit:
            continue
        # No crit row when the spell cannot crit; a normal list without the row does not land it
        result[elem] = (hit or (None if level_arr[-1] else crit), crit or hit)
    return result


def _rows(level_arr, effects):
    """Every effect row of a level, normal and critical, of these effect ids."""
    if not isinstance(level_arr, list) or len(level_arr) < 2:
        return []
    return [e for effect_list in level_arr[-2:] for e in effect_list or []
            if isinstance(e, list) and len(e) > DURATION_SLOT and e[-1] in effects]


def _drawn_buffs(levels):
    """The FLAT_BUFF_EFFECTS tokens some rank or hit draws at a chance."""
    return {FLAT_BUFF_EFFECTS[e[-1]] for level in levels
            for e in _rows(level, FLAT_BUFF_EFFECTS) if e[CHANCE_SLOT] or not dice_range(e[0])}


def _over_turns(levels, spell_id):
    """The elements whose damage rows last turns, so never land with the cast."""
    lasting, at_once = set(), set()
    for level in levels:
        for e in _rows(level, DAMAGE_EFFECTS):
            (lasting if e[DURATION_SLOT] else at_once).add(DAMAGE_EFFECTS[e[-1]])
    if lasting & at_once:
        raise SystemExit('retro spell %s has a damage row that lasts turns on some ranks or hits '
                         'only; that shape has no rule yet' % spell_id)
    return lasting


# Level array slots; 15 is the crit rate as X of 1/X, 0 if it cannot crit
CASTING_SLOTS = {'cooldown': 6, 'per_target': 7, 'per_turn': 8, 'ap': 18,
                 'crit': 15}

# Slot 2 is the character level the rank asks for
LEVEL_REQ_SLOT = 2

# The states a rank is cast in only, and those it is never cast in
NEEDED_STATES_SLOT, FORBIDDEN_STATES_SLOT = 4, 3
MAX_RANGE_SLOT = 16
# A state row has no dice string; from its end: effect id, two empty slots, state, turns, chance
STATE_SLOT, STATE_CHANCE_SLOT = -4, -6
GIVES_STATE, TAKES_STATE = 950, 951


def _cast_on_the_caster_alone(level_arr):
    return level_arr[MAX_RANGE_SLOT] == 0 and set(re.findall('..', level_arr[ZONES_SLOT])) == {'Pa'}


def _moved_states(level_arr, effect_id):
    """The states every hit of a rank cast on the caster alone puts on it, or takes off it."""
    if not _cast_on_the_caster_alone(level_arr):
        return set()
    hits = [{e[STATE_SLOT] for e in effects if e[-1] == effect_id and not e[STATE_CHANCE_SLOT]}
            for effects in level_arr[-2:] if effects]
    return set.intersection(*hits) if hits else set()


def add_caster_states(entries, spells):
    """Give each entry, per rank, the caster states it needs, forbids, gives and takes among those its class puts on."""
    ranks_of = _ranks_of(spells)
    tracked = _tracked_states(ranks_of)
    for entry in entries:
        needs = {state for rank in ranks_of[entry['id']] for state in rank[NEEDED_STATES_SLOT] or []}
        if needs - tracked:
            raise SystemExit('retro spell %s needs state %s, which no spell of its class puts on its caster'
                             % (entry['id'], sorted(needs - tracked)))
        states = _caster_states(ranks_of[entry['id']], tracked)
        if states:
            entry['caster_states'] = states


def state_casts(entries, spells):
    """The spells outside entries that only put a tracked state on their caster, or take it off."""
    ranks_of = _ranks_of(spells)
    tracked = _tracked_states(ranks_of)
    known = {entry['id'] for entry in entries}
    out = []
    for spell_id, ranks in ranks_of.items():
        states = _caster_states(ranks, tracked)
        if spell_id in known or not {'gives', 'takes'} & set(states):
            continue
        name = spells[spell_id].get('n') or ''
        out.append({'spell_id': spell_id, 'name': name,
                    'levels': _level_req([rank[LEVEL_REQ_SLOT] for rank in ranks], name),
                    'casting': _casting_of([decode_casting(rank) for rank in ranks]),
                    'caster_states': states})
    return out


def _ranks_of(spells):
    return {spell_id: [spell[lv] for lv in LEVELS if lv in spell] for spell_id, spell in spells.items()}


def _tracked_states(ranks_of):
    """The states a spell of these puts on its caster and another needs."""
    given = {state for ranks in ranks_of.values() for rank in ranks for state in _moved_states(rank, GIVES_STATE)}
    asked = {state for ranks in ranks_of.values() for rank in ranks
             for state in rank[NEEDED_STATES_SLOT] or []}
    return given & asked


def _caster_states(ranks, tracked):
    per = {'needs': [rank[NEEDED_STATES_SLOT] or [] for rank in ranks],
           'forbids': [rank[FORBIDDEN_STATES_SLOT] or [] for rank in ranks],
           'gives': [_moved_states(rank, GIVES_STATE) for rank in ranks],
           'takes': [_moved_states(rank, TAKES_STATE) for rank in ranks]}
    per = {key: [sorted(set(found) & tracked) for found in states] for key, states in per.items()}
    return {key: states for key, states in per.items() if any(states)}


def decode_casting(level_arr):
    """The cast cost and limits of one spell level."""
    out = {}
    if not isinstance(level_arr, list):
        return out
    for key, index in CASTING_SLOTS.items():
        if index < len(level_arr):
            value = level_arr[index]
            if isinstance(value, int) and not isinstance(value, bool):
                out[key] = value
    return out


def _casting_of(casting_levels):
    """{key: one value per rank}, without the keys at zero on every rank, which mean no limit."""
    casting = {key: [level.get(key, 0) for level in casting_levels] for key in CASTING_SLOTS}
    return {key: values for key, values in casting.items() if any(values)}


def _heal_of(rows):
    """((min, max), lasts turns or not) of the one heal of an effect list, None when it has none or draws it."""
    heals = [row for row in rows or [] if isinstance(row, list) and row and row[-1] == HEAL_EFFECT]
    if len(heals) != 1 or heals[0][CHANCE_SLOT]:
        return None
    return dice_range(heals[0][0]), bool(heals[0][DURATION_SLOT])


def heals_of(levels, spell_id=None):
    """{rank index: (normal, critical)} of a spell's heal, and whether it lasts turns.
    With two heals in one list the lang does not say who gets which, so such a spell gives none."""
    if any(sum(1 for row in rows or [] if isinstance(row, list) and row and row[-1] == HEAL_EFFECT) > 1
           for level in levels for rows in level[-2:]):
        return {}, False
    out, lasts = {}, set()
    for index, level in enumerate(levels):
        normal, critical = _heal_of(level[-1]), _heal_of(level[-2])
        if normal:
            out[index] = (normal[0], (critical or normal)[0])
            lasts |= {normal[1], (critical or normal)[1]}
    if len(lasts) > 1:
        raise SystemExit('retro spell %s has a heal that lasts turns on some ranks or hits only; '
                         'that shape has no rule yet' % spell_id)
    return out, True in lasts


def life_steals(elements, levels):
    """The elements every rank of a spell steals life in, and never only hits in."""
    behind = {}
    for level in levels:
        for row in _rows(level, DAMAGE_EFFECTS):
            behind.setdefault(DAMAGE_EFFECTS[row[-1]], set()).add(row[-1])
    return {element for element in elements if behind.get(element) and behind[element] <= STEAL_EFFECTS}


def _ranges(elements, per_level):
    """Per element, the normal and critical range strings per level."""
    non_crit_ranges, crit_ranges = [], []
    for elem in elements:
        nc, cr = [], []
        for decoded in per_level:
            normal, crit = decoded.get(elem, (None, None))
            nc.append('%d-%d' % normal if normal else '0-0')
            cr.append('%d-%d' % crit if crit else '0-0')
        non_crit_ranges.append(nc)
        crit_ranges.append(cr)
    return non_crit_ranges, crit_ranges


def decode_spell(spell, spell_id=None, spells_root=None):
    """Retro spell record -> damage-spell dict, or None if it carries no row."""
    drop_buffs = _not_a_self_buff(spell, spell_id)
    _screen_random_element(spell, spell_id)
    per_level = []
    elements = []
    casting_levels = []
    level_reqs = []
    levels = [spell[lv] for lv in LEVELS if lv in spell]
    drawn = _drawn_buffs(levels)
    over_turns = _over_turns(levels, spell_id)
    for lv in LEVELS:
        if lv not in spell:
            continue
        decoded = {token: value for token, value in decode_level(spell[lv]).items()
                   if token not in drawn}
        if drop_buffs:
            decoded = {token: value for token, value in decoded.items()
                       if not token.startswith('buff_')}
        per_level.append(decoded)
        casting_levels.append(decode_casting(spell[lv]))
        arr = spell[lv]
        level_reqs.append(arr[LEVEL_REQ_SLOT]
                          if isinstance(arr, list)
                          and len(arr) > LEVEL_REQ_SLOT
                          and isinstance(arr[LEVEL_REQ_SLOT], int)
                          and not isinstance(arr[LEVEL_REQ_SLOT], bool)
                          else None)
        for elem in decoded:
            if elem not in elements:
                elements.append(elem)
    placed = decode_placed(spell, spells_root)
    heals, heals_last = heals_of(levels, spell_id)
    if not per_level or (not elements and not placed and not heals):
        return None
    non_crit_ranges, crit_ranges = _ranges(elements, per_level)
    casting = _casting_of(casting_levels)
    groupes = emit_aggregates(spell_id, elements)
    stolen = life_steals(elements, levels)
    steals = [element in stolen for element in elements]
    conditional = {}
    delayed = {index: OVER_TURNS for index, elem in enumerate(elements) if elem in over_turns}
    if placed:
        groupes = _own_groups(elements) if groupes is None else list(groupes)
        for block in placed:
            start = len(elements)
            block_nc, block_cr = _ranges(block['elements'], block['per_level'])
            non_crit_ranges.extend(block_nc)
            crit_ranges.extend(block_cr)
            elements.extend(block['elements'])
            indexes = list(range(start, len(elements)))
            groupes.append((PLACED_LABELS[block['kind']], indexes))
            for index in indexes:
                if block.get('waits'):
                    conditional[index] = (TRAP_THEN_OVER_TURNS if elements[index] in block['over_turns']
                                          else block['waits'])
                else:
                    delayed[index] = block['lands']
    if heals:
        index = len(elements)
        nothing = ((0, 0), (0, 0))
        for rows, side in ((non_crit_ranges, 0), (crit_ranges, 1)):
            rows.append(['%d-%d' % heals.get(rank, nothing)[side] for rank in range(len(per_level))])
        elements = elements + [HEAL_TOKEN]
        if groupes:
            groupes = list(groupes) + [('', [index])]
        if heals_last:
            delayed[index] = OVER_TURNS
    return {
        'name': spell.get('n') or '',
        'level_count': len(per_level),
        'level_reqs': level_reqs,
        'elements': elements,
        'non_crit_ranges': non_crit_ranges,
        'crit_ranges': crit_ranges,
        'casting': casting or None,
        # Rows that are one roll, not a sum
        **({'aggregates': groupes} if groupes else {}),
        **({'steals': steals + [False] * (len(elements) - len(steals))} if any(steals) else {}),
        **({'conditional': conditional} if conditional else {}),
        **({'delayed': delayed} if delayed else {}),
        **({'placed': [{key: block[key] for key in
                        ('kind', 'effect_id', 'spell_id', 'ranks')}
                       for block in placed]} if placed else {}),
    }


# Element token -> dofus_constants constant name (NEUTRAL == 'neut', not 'neutral').
ELEMENT_TOKEN_TO_CONST = {
    'earth': 'EARTH', 'fire': 'FIRE', 'water': 'WATER', 'air': 'AIR',
    'neutral': 'NEUTRAL', HEAL_TOKEN: 'FIRE',
}
# Buff rows go in as plain strings
ELEMENT_TOKEN_TO_CONST.update(
    {token: repr(token) for token in (*CHARACTERISTIC_EFFECTS.values(),
                                      *FLAT_BUFF_EFFECTS.values(), *PHYSICAL_DAMAGE_BUFFS,
                                      WEAPON_MASTERY_BUFF)})


def _level_req(level_reqs, name=''):
    """Character level per spell rank."""
    read = [value for value in level_reqs if value is not None]
    if len(read) != len(level_reqs) or not read:
        raise ValueError('no level requirement for %s: %s'
                         % (name or '?', level_reqs))
    # The site's rank reader needs levels that never go down
    floor = read[0]
    out = []
    for value in read:
        floor = max(floor, value)
        out.append(floor)
    return out


def emit_module(by_class, spell_names, path, casts_of_a_state=None):
    """Write the RETRO_DAMAGE_SPELLS, RETRO_STATE_CASTS and RETRO_SPELL_NAMES module."""
    lines = [
        "# AUTO-GENERATED by itemscraper/get_spells_retro.py -- do not edit by hand.",
        "# Dofus Retro (1.29) damage spells per class, decoded from the spell lang.",
        "from .dofus_constants import Spell, Effects, EARTH, FIRE, WATER, AIR, NEUTRAL",
        "",
        "RETRO_DAMAGE_SPELLS = {",
    ]
    for cls, spells in sorted(by_class.items()):
        lines.append("    %s: [" % json.dumps(cls))
        for s in sorted(spells, key=lambda sp: (sp['name'], sp['level_count'])):
            elems = ", ".join(ELEMENT_TOKEN_TO_CONST[e] for e in s['elements'])
            lines.append("        Spell(%s, %s, Effects(" % (
                json.dumps(s['name'], ensure_ascii=False),
                _level_req(s['level_reqs'], s['name'])))
            lines.append("            %s," % json.dumps(s['non_crit_ranges']))
            lines.append("            %s," % json.dumps(s['crit_ranges']))
            lines.append("            [%s]," % elems)
            if s.get('steals'):
                lines.append("            steals=%r," % (s['steals'],))
            heals = [token == HEAL_TOKEN for token in s['elements']]
            if any(heals):
                lines.append("            heals=%r," % (heals,))
            # spell_id is the key in chardata/spell_reference/retro.json
            tail = []
            if s.get('aggregates'):
                tail.append("aggregates=%r" % (s['aggregates'],))
            if s.get('casting'):
                tail.append("casting=%s" % json.dumps(s['casting'],
                                                      sort_keys=True))
            if s.get('id') is not None:
                tail.append("spell_id=%d" % s['id'])
            if s.get('conditional'):
                tail.append("conditional=%r" % (s['conditional'],))
            if s.get('delayed'):
                tail.append("delayed=%r" % (s['delayed'],))
            if s.get('caster_states'):
                tail.append("caster_states=%s" % json.dumps(s['caster_states'], sort_keys=True))
            if s.get('weapon_boost'):
                tail.append("weapon_boost=%r" % (s['weapon_boost'],))
            lines.append("        )%s)," % (', ' + ', '.join(tail) if tail
                                            else ''))
        lines.append("    ],")
    if 'default' not in by_class:
        lines.append("    'default': [],")
    lines.append("}")
    lines.append("")
    lines.append("RETRO_STATE_CASTS = {")
    for cls, casts in sorted((casts_of_a_state or {}).items()):
        lines.append("    %s: [" % json.dumps(cls))
        lines.extend("        %s," % json.dumps(cast, ensure_ascii=False) for cast in casts)
        lines.append("    ],")
    lines.append("}")
    lines.append("")
    lines.append("RETRO_SPELL_NAMES = " + json.dumps(spell_names, ensure_ascii=False, indent=1, sort_keys=True))
    Path(path).write_text("\n".join(lines) + "\n", encoding='utf-8')


def class_state_casts(by_class, spells_root, classes_root):
    """{class: state_casts of its spells}, without the classes that have none."""
    out = {CLASS_ID_TO_NAME[cid]: state_casts(by_class[CLASS_ID_TO_NAME[cid]],
                                              _class_spells(classes_root[str(cid)], spells_root))
           for cid in CLASS_ID_TO_NAME if CLASS_ID_TO_NAME[cid] in by_class}
    return {cls: casts for cls, casts in out.items() if casts}


def _class_spells(cdata, spells_root):
    return {spell_id: spells_root[str(spell_id)] for spell_id in cdata['s']
            if isinstance(spells_root.get(str(spell_id)), dict)}


def _mastery_ranks(spell):
    return [spell[key] for key in LEVELS if isinstance(spell.get(key), list)]


def weapon_mastery_ids(spells_root):
    """The spells any class learns that do nothing but raise one weapon type's damage."""
    return sorted(int(key) for key, spell in spells_root.items()
                  if isinstance(spell, dict) and spell.get('c') == WEAPON_MASTERY_CATEGORY
                  and _mastery_ranks(spell)
                  and all(rows and all(row[-1] == WEAPON_MASTERY_EFFECT for row in rows)
                          for rank in _mastery_ranks(spell) for rows in rank[-2:]))


def weapon_masteries(spells_root):
    """One shared entry per weapon mastery: its percent, turns, cost and cooldown per rank, and the weapon type it asks for."""
    out = []
    for spell_id in weapon_mastery_ids(spells_root):
        spell = spells_root[str(spell_id)]
        ranks = _mastery_ranks(spell)
        if any(len(rows) != 1 for rank in ranks for rows in rank[-2:]):
            raise ValueError('mastery %s has a rank without its one row' % spell_id)
        critical, normal = ([rank[slot][0] for rank in ranks] for slot in (-2, -1))
        types = {row[MASTERY_WEAPON_SLOT] for row in critical + normal}
        if len(types) != 1 or not types <= set(WEAPON_OF_ITEM_TYPE):
            raise ValueError('mastery %s asks for the weapon types %s' % (spell_id, sorted(types)))
        out.append({'name': spell['n'], 'level_count': len(ranks), 'id': spell_id,
                    'level_reqs': [max(rank[LEVEL_REQ_SLOT], 1) for rank in ranks],
                    'elements': [WEAPON_MASTERY_BUFF],
                    'non_crit_ranges': [[str(row[MASTERY_PERCENT_SLOT]) for row in normal]],
                    'crit_ranges': [[str(row[MASTERY_PERCENT_SLOT]) for row in critical]],
                    'casting': _casting_of([decode_casting(rank) for rank in ranks]),
                    'weapon_boost': {'type': WEAPON_OF_ITEM_TYPE[types.pop()],
                                     'turns': [row[MASTERY_TURNS_SLOT] for row in normal]}})
    return out


def taught_spells(spells_root, items_root, stats_root):
    """{spell id: the use condition of the item teaching it}."""
    spell_of = {spell[key][0]: int(spell_id) for spell_id, spell in spells_root.items() if isinstance(spell, dict)
                for key in LEVELS if isinstance(spell.get(key), list)}
    out = {}
    for item_id, stats in stats_root.items():
        item = items_root['u'].get(item_id)
        for row in str(stats).split(',') if isinstance(item, dict) else ():
            parts = row.split('#')
            if parts[0] == TEACHES_A_SPELL_EFFECT and int(parts[3], 16) in spell_of:
                out[spell_of[int(parts[3], 16)]] = item.get('c') or ''
    return out


def common_spell_ids(spells_root, taught):
    """The spells an item teaches any class, without the weapon masteries."""
    return sorted({spell_id for spell_id, criterion in taught.items() if CLASS_CRITERION not in criterion}
                  - set(weapon_mastery_ids(spells_root)))


def with_special_spells(classes_root, taught):
    """The class records with, after their own spells, the special ones a scroll teaches that class alone."""
    out = dict(classes_root)
    for spell_id, criterion in sorted(taught.items()):
        class_id = criterion.partition(CLASS_CRITERION)[2]
        if class_id in out and spell_id not in out[class_id]['s']:
            out[class_id] = dict(out[class_id], s=out[class_id]['s'] + [spell_id])
    return out


def common_spells(spells_root, taught):
    """One shared entry per common spell with a row the site reads."""
    out = []
    for spell_id in common_spell_ids(spells_root, taught):
        decoded = decode_spell(spells_root[str(spell_id)], spell_id, spells_root)
        if decoded:
            out.append(dict(decoded, id=spell_id, level_reqs=[max(level, 1) for level in decoded['level_reqs']]))
    return out


def read_taught_spells(spells_root, raw_dir):
    """taught_spells from the item files of a lang folder."""
    items, stats = (json.loads((Path(raw_dir) / name).read_text(encoding='utf-8'))[key]
                    for name, key in (('items_fr.json', 'I'), ('itemstats_fr.json', 'ISTA')))
    return taught_spells(spells_root, items, stats)


def build(spells_root, classes_root):
    by_class = {}
    missing_classes = []
    for cid, app_name in CLASS_ID_TO_NAME.items():
        cdata = classes_root.get(str(cid))
        if not isinstance(cdata, dict) or not cdata.get('s'):
            missing_classes.append(app_name)
            continue
        damage_spells = []
        for spell_id in cdata['s']:
            spell = spells_root.get(str(spell_id))
            if not isinstance(spell, dict):
                continue
            decoded = decode_spell(spell, spell_id, spells_root)
            if decoded and any(str(token).startswith('buff_')
                               for token in decoded.get('elements') or []):
                _screen_kept_buff(spell, spell_id)
            if decoded:
                decoded['id'] = spell_id
                decoded['level_reqs'] = [max(level, 1) for level in decoded['level_reqs']]
                damage_spells.append(decoded)
        add_caster_states(damage_spells, _class_spells(cdata, spells_root))
        by_class[app_name] = damage_spells
    return by_class, missing_classes


def build_spell_names(by_class, names_by_lang):
    """{french_name: {lang: localized_name}}; Spell.name carries the French name."""
    out = {}
    for spells in by_class.values():
        for s in spells:
            sid, fr = str(s.get('id')), s['name']
            names = {'fr': fr}
            for lang, id_to_name in names_by_lang.items():
                names[lang] = id_to_name.get(sid) or fr
            out[fr] = names
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    _here = Path(__file__).resolve().parent  # itemscraper/
    _root = _here.parent                     # repo root
    p.add_argument('--raw-dir', default=str(_here / 'retro_raw'))
    p.add_argument('--out', default=str(_here / 'retro' / 'retro_damage_spells.json'))
    p.add_argument('--module-out',
                   default=str(_root / 'fashionistapulp' / 'fashionistapulp'
                               / 'dofus_constants_retro_spells.py'),
                   help='Path for the generated RETRO_DAMAGE_SPELLS Python module')
    p.add_argument('--lang', default='fr')
    args = p.parse_args(argv)

    raw = Path(args.raw_dir)
    spells_root = json.loads((raw / f'spells_{args.lang}.json').read_text(encoding='utf-8'))['S']
    classes_root = json.loads((raw / f'classes_{args.lang}.json').read_text(encoding='utf-8'))['G']

    taught = read_taught_spells(spells_root, raw)
    classes_root = with_special_spells(classes_root, taught)

    by_class, missing = build(spells_root, classes_root)
    by_class['default'] = weapon_masteries(spells_root) + common_spells(spells_root, taught)

    # retro_raw is not committed: run download_retro_langs.py first
    names_by_lang = {}
    for lang in ('en', 'es', 'pt', 'de'):
        path = raw / f'spells_{lang}.json'
        if not path.exists():
            sys.exit('missing %s: download the spell langs for every '
                     'language before regenerating the module' % path)
        lang_spells = json.loads(path.read_text(encoding='utf-8'))['S']
        names_by_lang[lang] = {k: v.get('n') for k, v in lang_spells.items()
                               if isinstance(v, dict) and v.get('n')}
    spell_names = build_spell_names(by_class, names_by_lang)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(by_class, ensure_ascii=False, indent=1), encoding='utf-8')

    if args.module_out:
        emit_module(by_class, spell_names, args.module_out,
                    class_state_casts(by_class, spells_root, classes_root))

    total = sum(len(v) for v in by_class.values())
    print(f"Wrote {total} damage spells across {len(by_class) - 1} classes and the shared block to {out_path}")
    if args.module_out:
        print(f"Wrote RETRO_DAMAGE_SPELLS module to {args.module_out}")
    if missing:
        print(f"  classes with no spell data in lang: {', '.join(missing)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
