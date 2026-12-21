# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The marks a cast leaves on the target, each landing a hit when a later cast of the turn surely tries the AP, MP or range removal it waits for (Enutrof), takes off the state it rides (Sticky Bomb) or moves the target onto it (a trap), or when the trap it rides lands (Chakra Concentration)."""

import copy

# Marks in a turn's caster states the hits a mark has left, as (MARK, spell name, hits)
MARK = 'mark'


def read_marks(castable, marks, level_index):
    """Hangs on a castable the mark it leaves with its hit, and the removals its cast surely tries on the target."""
    spell_id = castable.spell_id
    mark = marks['marks'].get(spell_id)
    if mark:
        castable.mark = {key: mark[key] for key in ('trigger', 'hits')}
        castable.mark['once'] = bool(mark.get('once'))
        castable.mark['placed'] = bool(mark.get('placed'))
        castable.mark['rides'] = mark.get('rides')
        if mark.get('steps'):
            castable.mark['steps'] = dict(mark['steps'])
        castable.mark_hit = _mark_hit(castable, mark['rows'] if 'rows' in mark else [mark['row']], level_index)
    # A cast counted for the buff it gives its caster is not made on the target
    if not castable.buffs:
        removes = {trigger: ranks[spell_id][level_index] for trigger, ranks in marks['removes'].items()
                   if spell_id in ranks and ranks[spell_id][level_index]}
        if removes:
            castable.removes = removes


def under_a_higher_face(conditions):
    """Positions of the (key, condition) pairs for a target under a share of its HP whose twin at that share or more has the same key: the turn holds its target at the higher face of its life."""
    from chardata.spells_view import _HP_AT_LEAST_LABEL, _HP_UNDER_LABEL
    held = {(key, found.group(1)) for key, condition in conditions
            for found in [_HP_AT_LEAST_LABEL.match(condition or '')] if found}
    return {position for position, (key, condition) in enumerate(conditions)
            for found in [_HP_UNDER_LABEL.match(condition or '')] if found and (key, found.group(1)) in held}


def _conditions(digest, rows):
    """The condition each row's group names, its placed head left out."""
    from chardata.spell_combo import PLACED_LABEL
    labels = {index: label for label, indexes in digest.aggregates or [] for index in indexes}
    out = []
    for row in rows:
        label = labels.get(row) or ''
        placed = PLACED_LABEL.match(label)
        out.append((placed.group(2) or '') if placed else label)
    return out


def _mark_hit(castable, faces, level_index):
    """The hit as a cast of its own, landing the best of its faces: another spell lands it, so neither the critical odds nor the item bonuses of the one that left the mark are its own."""
    digest = castable.spell.get_effects_digest()
    dropped = under_a_higher_face([(None, condition) for condition in _conditions(digest, faces)])
    faces = [row for position, row in enumerate(faces) if position not in dropped]
    plain = digest.non_crit_dams[level_index]
    critical = digest.crit_dams[level_index] if digest.crit_dams[level_index] else plain
    hit = copy.copy(castable)
    hit.plain_alternatives, hit.crit_alternatives = ([[rows[row]] for row in faces] for rows in (plain, critical))
    hit.alternatives = hit.crit_alternatives if hit.crit else hit.plain_alternatives
    hit.hits = hit.alternatives[0]
    hit.crit_rate = 0
    hit.bonus_stats = {}
    hit.modifiers = []
    hit.buffs, hit.every_buff = [], []
    hit.waiting_plain, hit.waiting_crit = [], []
    hit.push_cells = hit.push_cells_with = hit.push_cells_without = 0
    del hit.mark
    return hit


def _only_removes(castable):
    return (bool(getattr(castable, 'removes', None))
            and not (castable.alternatives or castable.waiting_plain or castable.delayed_plain))


def fed_counters(castables):
    """The caster counters the hit of a mark among the castables steps, one of them removing what it waits for."""
    removed = set().union(*(getattr(castable, 'removes', None) or () for castable in castables))
    return frozenset(counter for castable in castables if getattr(castable, 'mark', None)
                     and castable.mark['trigger'] in removed for counter in castable.mark.get('steps') or ())


def counters_fed_by(castables, landed):
    """[(counter, its steps)] the hits a cast sets off make, once per hit."""
    by_name = {castable.name: castable for castable in castables}
    return [(counter, steps) for name, times in landed for counter, steps in
            sorted((by_name[name].mark.get('steps') or {}).items()) for _hit in range(times)]


def without_idle_removals(castables):
    """The castables less those whose only use is a removal no mark of the others waits for."""
    waited = {castable.mark['trigger'] for castable in castables if getattr(castable, 'mark', None)}
    return [castable for castable in castables
            if not _only_removes(castable) or waited.intersection(castable.removes)]


def set_off(castable, marked, by_name, again):
    """[(the mark's spell name, hits)] the cast sets off among marked, [(spell name, hits left)]; again when the turn already made this cast, whose removal may then not land.

    A placed mark (a trap) shares one count with the others of its trigger: one move carries the target onto one trap
    in all. Which of the traps waiting it lands is left to the order of their names: every hit is one, and the search
    tries every order of the casts, laying a trap only before the move that lands it. A mark riding a trap's hit
    lands once for each trap hit, up to its hits."""
    removes = getattr(castable, 'removes', None)
    if not removes:
        return []
    shared = dict(removes)
    found, landed = [], {}
    for name, left in marked:
        mark = by_name[name].mark
        if mark.get('rides'):
            continue
        if mark.get('placed'):
            times = min(shared.get(mark['trigger'], 0), left)
            if times:
                shared[mark['trigger']] -= times
                landed[mark['trigger']] = landed.get(mark['trigger'], 0) + times
        else:
            times = 0 if mark['once'] and again else min(removes.get(mark['trigger'], 0), left)
        if times:
            found.append((name, times))
    for name, left in marked:
        times = min(landed.get(by_name[name].mark.get('rides'), 0), left)
        if times:
            found.append((name, times))
    return found


def marked_next(castable, marked, landed):
    """[(spell name, hits left)] once the cast is made and these hits have landed.

    A cast leaving a mark again replaces it, but a placed mark adds its hits to those of the same trap still waiting."""
    used = dict(landed)
    mark = getattr(castable, 'mark', None)
    left = {name: hits - used.get(name, 0) for name, hits in marked
            if name != castable.name or mark and mark.get('placed')}
    if mark:
        left[castable.name] = left.get(castable.name, 0) + mark['hits']
    return tuple(sorted(entry for entry in left.items() if entry[1] > 0))


def set_off_by_cast(spells, order):
    """[[(the mark's spell name, hits)] each cast of the order sets off]."""
    by_name = {spell.name: spell for spell in spells}
    marked, made, out = (), set(), []
    for name, _damage in order or []:
        castable = by_name.get(name)
        landed = set_off(castable, marked, by_name, name in made)
        marked = marked_next(castable, marked, landed)
        made.add(name)
        out.append(landed)
    return out
