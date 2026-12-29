# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Damage marks triggered by removal, movement or other traps."""

import copy

# The turn state stores marks as (MARK, spell name, hits left).
MARK = 'mark'


def trap_rows(spell):
    """Return the indexes of the rows a trap deals, the ones the trap bonuses raise."""
    rows = {index for index, trigger in (getattr(spell, 'conditional', None) or {}).items()
            if trigger in ('trap', 'trap_then_later_turn')}
    for label, indexes in spell.get_effects_digest().aggregates or ():
        if label == 'Trap damage':
            rows.update(indexes)
    return rows


def read_marks(castable, marks, level_index):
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
    if not castable.buffs:
        removes = {trigger: ranks[spell_id][level_index] for trigger, ranks in marks['removes'].items()
                   if spell_id in ranks and ranks[spell_id][level_index]}
        if removes:
            castable.removes = removes


def under_a_higher_face(conditions):
    """Return indexes of below-threshold HP conditions with matching upper conditions."""
    from chardata.spells_view import _HP_AT_LEAST_LABEL, _HP_UNDER_LABEL
    held = {(key, found.group(1)) for key, condition in conditions
            for found in [_HP_AT_LEAST_LABEL.match(condition or '')] if found}
    return {position for position, (key, condition) in enumerate(conditions)
            for found in [_HP_UNDER_LABEL.match(condition or '')] if found and (key, found.group(1)) in held}


def _conditions(digest, rows):
    from chardata.spell_combo import PLACED_LABEL
    labels = {index: label for label, indexes in digest.aggregates or [] for index in indexes}
    out = []
    for row in rows:
        label = labels.get(row) or ''
        placed = PLACED_LABEL.match(label)
        out.append((placed.group(2) or '') if placed else label)
    return out


def _mark_hit(castable, faces, level_index):
    """A triggered hit omits the original cast's critical chance and item bonuses."""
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
    hit.lands_from_a_mark = True
    hit.lands_from_a_trap = trap_rows(castable.spell).issuperset(faces)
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
    removed = set().union(*(getattr(castable, 'removes', None) or () for castable in castables))
    return frozenset(counter for castable in castables if getattr(castable, 'mark', None)
                     and castable.mark['trigger'] in removed for counter in castable.mark.get('steps') or ())


def counters_fed_by(castables, landed):
    """Return [(counter, steps)] with one entry per hit that feeds it."""
    by_name = {castable.name: castable for castable in castables}
    return [(counter, steps) for name, times in landed for counter, steps in
            sorted((by_name[name].mark.get('steps') or {}).items()) for _hit in range(times)]


def without_idle_removals(castables):
    waited = {castable.mark['trigger'] for castable in castables if getattr(castable, 'mark', None)}
    return [castable for castable in castables
            if not _only_removes(castable) or waited.intersection(castable.removes)]


def set_off(castable, marked, by_name, again):
    """Return [(spell name, hits triggered)] for this cast.
    A move can trigger one trap. A linked mark triggers once per trap hit up to its hit limit."""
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
    """Return ((spell name, hits left), ...) after the cast.
    Recasting a trap adds hits. Recasting another mark resets its hits."""
    used = dict(landed)
    mark = getattr(castable, 'mark', None)
    left = {name: hits - used.get(name, 0) for name, hits in marked
            if name != castable.name or mark and mark.get('placed')}
    if mark:
        left[castable.name] = left.get(castable.name, 0) + mark['hits']
    return tuple(sorted(entry for entry in left.items() if entry[1] > 0))


def set_off_by_cast(spells, order):
    """Return [[(spell name, hits triggered)], ...] in cast order."""
    by_name = {spell.name: spell for spell in spells}
    marked, made, out = (), set(), []
    for name, _damage in order or []:
        castable = by_name.get(name)
        landed = set_off(castable, marked, by_name, name in made)
        marked = marked_next(castable, marked, landed)
        made.add(name)
        out.append(landed)
    return out
