# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turn each side of a duel deals the other: turn_on for a build, attackers for a monster grade."""

from django.utils.translation import gettext_lazy as _lazy

from chardata import attackers
from chardata.targets import build_target
from fashionistapulp.translation import get_supported_language

REVERSE_CAST_FIELDS = ('name', 'image_url', 'ap', 'damage', 'late', 'late_title', 'running',
                       'note', 'limit_mark', 'limit_title')

NO_CHARACTERISTICS_NOTE = _lazy("The game files do not give this monster's Power or damage bonuses, so its "
                                "turn on you is not shown.")
NO_HIT_NOTE = _lazy('No spell of this grade hits you directly.')
STRONGEST_NOTE = _lazy('Its strongest turn at average rolls, with every cooldown over and every hit on '
                       'you. Its summons, buffs, heals and states are not counted.')
NEEDS_STATE_NOTE = _lazy('Left out, this grade does not start the fight in the state they need: %(spells)s.')
NOT_COUNTED_NOTE = _lazy('Not counted for this grade: %(hits)s.')
UNCOUNTED_HITS = {
    attackers.SHARES: _lazy('hits read on HP, AP or MP'),
    attackers.RELAYS: _lazy('hits through a glyph, a trap or another spell'),
    attackers.SIDES: _lazy('hits that never land on a player'),
    attackers.CONDITIONS: _lazy('hits that wait for a state or an HP level'),
}
CAST_NOTES = {
    'kills': _lazy('its dice alone exceed your HP, so it counts once'),
    'drawn': _lazy('drawn at random: each hit counts at its odds'),
    'cooldown': _lazy('not on the first turn'),
}


def turn_on(attacker, attacker_solution, game_version, buff_state=None, levels=None,
            pushback=False, note_without_buffs=True, target=None, target_states=None,
            **extras):
    """The attacker's best turn on a build target, the same payload as the spells page."""
    from chardata.spells_view import _best_combo
    return _best_combo(attacker, attacker_solution, game_version, buff_state, levels, pushback,
                       note_without_buffs, target=target, target_states=target_states, **extras)


def their_turn(char, solution, target, game_version, pushback=False):
    """The target's best turn on this build: a build's by turn_on with the roles swapped, a monster
    grade's from its spells; None for any other target."""
    if target is not None and target.kind == 'monster':
        return monster_turn_on(build_target(char, solution, game_version), target, game_version)
    if target is None or target.kind != 'build' or not target.source:
        return None
    other, other_solution = target.source
    combo = turn_on(other, other_solution, game_version, pushback=pushback,
                    note_without_buffs=False,
                    target=build_target(char, solution, game_version))
    if not combo:
        return None
    return {'name': target.label,
            'total': combo['total'],
            'raw_total': combo.get('raw_total'),
            'later_total': combo['later_total'],
            'hp_share': combo['target']['hp_share'],
            'casts': [{field: cast[field] for field in REVERSE_CAST_FIELDS}
                      for cast in combo['casts']],
            'not_counted': combo['not_counted']}


def _cast_note(cast):
    return '; '.join(str(CAST_NOTES[key]) for key, told in (
        ('kills', cast.kills), ('drawn', cast.drawn), ('cooldown', cast.spell.cooldown)) if told)


def monster_turn_on(build, monster, game_version):
    """The payload of a monster grade's strongest turn on a build target, a sentence and no total
    when the game files leave out what its hits need."""
    from chardata.spells_view import (_CONDITIONAL_LABELS, _DELAYED_LABELS, _LIMIT_NOTE, _NOT_COUNTED_NOTE,
                                      _build_uncounted)
    _kind, monster_id, grade = monster.ref
    turn = attackers.monster_turn(game_version, monster_id, grade, build, get_supported_language())
    payload = {'kind': 'monster', 'name': monster.label, 'grade': grade, 'total': None,
               'hp_share': None, 'casts': [], 'later': [], 'conditional': []}
    if turn is None:
        return dict(payload, notes=[str(NO_CHARACTERISTICS_NOTE)])
    running, shown = 0.0, 0
    for cast, times in turn.casts:
        spell = cast.spell
        full = not cast.kills and spell.limit == times and spell.cost and (times + 1) * spell.cost <= turn.ap
        for index in range(times):
            running += cast.now
            before, shown = shown, int(round(running))
            last = index == times - 1
            payload['casts'].append({
                'name': spell.name, 'image_url': '', 'ap': spell.cost, 'damage': shown - before,
                'late': 0, 'late_title': '', 'running': shown,
                'note': _cast_note(cast) if not index else '',
                'limit_mark': '%d/%d' % (times, times) if full and last else '',
                'limit_title': str(_LIMIT_NOTE) if full and last else ''})
        for when, mean in sorted(cast.apart.items()):
            waits = when == attackers.TRIGGER
            payload['conditional' if waits else 'later'].append({
                'name': spell.name, 'damage': int(round(mean * times)),
                'label': str(_CONDITIONAL_LABELS[when] if waits else _DELAYED_LABELS[when])})
    notes = [str(STRONGEST_NOTE if turn.casts else NO_HIT_NOTE)]
    if turn.needs_state:
        notes.append(str(NEEDS_STATE_NOTE) % {'spells': ', '.join(dict.fromkeys(turn.needs_state))})
    if turn.uncounted:
        notes.append(str(NOT_COUNTED_NOTE) % {
            'hits': ', '.join(str(UNCOUNTED_HITS[reason]) for reason in turn.uncounted)})
    worn = _build_uncounted(build) if turn.casts else []
    if worn:
        notes.append(str(_NOT_COUNTED_NOTE) % {'values': ', '.join(worn)})
    return dict(payload, total=shown, notes=notes,
                hp_share=int(round(100.0 * shown / build.hp)) if build.hp else None)
