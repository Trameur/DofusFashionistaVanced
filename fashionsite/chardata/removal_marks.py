# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The marks a cast leaves on the target, each landing a hit when a later cast of the turn surely tries the AP, MP or range removal it waits for (Enutrof)."""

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
        castable.mark_hit = _mark_hit(castable, mark['rows'] if 'rows' in mark else [mark['row']], level_index)
    # A cast counted for the buff it gives its caster is not made on the target
    if not castable.buffs:
        removes = {trigger: ranks[spell_id][level_index] for trigger, ranks in marks['removes'].items()
                   if spell_id in ranks and ranks[spell_id][level_index]}
        if removes:
            castable.removes = removes


def _mark_hit(castable, faces, level_index):
    """The hit as a cast of its own, landing the best of its faces: another spell lands it, so neither the critical odds nor the item bonuses of the one that left the mark are its own."""
    digest = castable.spell.get_effects_digest()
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


def without_idle_removals(castables):
    """The castables less those whose only use is a removal no mark of the others waits for."""
    waited = {castable.mark['trigger'] for castable in castables if getattr(castable, 'mark', None)}
    return [castable for castable in castables
            if not _only_removes(castable) or waited.intersection(castable.removes)]


def set_off(castable, marked, by_name, again):
    """[(the mark's spell name, hits)] the cast sets off among marked, [(spell name, hits left)]; again when the turn already made this cast, whose removal may then not land."""
    removes = getattr(castable, 'removes', None)
    if not removes:
        return []
    found = []
    for name, left in marked:
        mark = by_name[name].mark
        times = 0 if mark['once'] and again else min(removes.get(mark['trigger'], 0), left)
        if times:
            found.append((name, times))
    return found


def marked_next(castable, marked, landed):
    """[(spell name, hits left)] once the cast is made and these hits have landed."""
    used = dict(landed)
    left = [(name, hits - used.get(name, 0)) for name, hits in marked if name != castable.name]
    if getattr(castable, 'mark', None):
        left.append((castable.name, castable.mark['hits']))
    return tuple(sorted(entry for entry in left if entry[1] > 0))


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
