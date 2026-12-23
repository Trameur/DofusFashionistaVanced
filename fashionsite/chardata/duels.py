# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turn each side of a duel deals the other: turn_on for a build, attackers for a monster grade."""

import logging

from django.utils.translation import gettext_lazy as _lazy

from chardata import attackers, protections
from chardata.fight_turns import share_of_hp, turns_field
from chardata.targets import build_target
from chardata.turn_reach import HIT_REACH, MIXED, at_reach, received_at_reach, turn_reach
from chardata.wearing import let_through
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.translation import get_supported_language

REVERSE_CAST_FIELDS = ('name', 'image_url', 'ap', 'damage', 'late', 'late_title', 'running',
                       'note', 'limit_mark', 'limit_title')

NO_CHARACTERISTICS_NOTE = _lazy("The game files do not give this monster's Power or damage bonuses, so its "
                                "turn on you is not shown.")
NO_SPELLS_NOTE = _lazy("The site has no monster spells for this version of the game, so this monster's turn on you is "
                       "not shown.")
NO_HIT_NOTE = _lazy('No spell of this grade hits you directly.')
STRONGEST_NOTE = _lazy('Its strongest turn at average rolls, with every cooldown over and every hit on '
                       'you. Its summons, buffs, heals and states are not counted.')
NEEDS_STATE_NOTE = _lazy('Left out, this grade does not start the fight in the state they need: %(spells)s.')
NOT_COUNTED_NOTE = _lazy('Not counted for this grade: %(hits)s.')
OUT_OF_REACH_NOTE = _lazy('Counted without %(stat)s, since these spells cannot hit you from that '
                          'distance: %(spells)s.')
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
SAVED_NOTE = _lazy('saves about %(points)s HP')
NOTHING_SAVED_NOTE = _lazy('saves nothing')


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
    if target is None or target.kind not in ('build', 'monster'):
        return None
    build = build_target(char, solution, game_version)
    protected = _protected(char, build, game_version)
    if target.kind == 'monster':
        return monster_turn_on(build, target, game_version, protected, turn_reach(char))
    if not target.source:
        return None
    other, other_solution = target.source
    combo = turn_on(other, other_solution, game_version, pushback=pushback,
                    note_without_buffs=False, target=build, count_turns=True,
                    same_casts_on=[under for _name, unders in protected for under in unders])
    if not combo:
        return None
    return {'name': target.label,
            'total': combo['total'],
            'raw_total': combo.get('raw_total'),
            'later_total': combo['later_total'],
            'hp_share': combo['target']['hp_share'],
            'turns': turns_field(combo['turns_to_take'], on_you=True),
            'casts': [{field: cast[field] for field in REVERSE_CAST_FIELDS}
                      for cast in combo['casts']],
            'not_counted': combo['not_counted'] + [note for note in (combo.get('hand_note'), combo.get('unfinished_note')) if note],
            'saved': _saved(protected, combo['total'], combo.get('same_casts_on'))}


def notes_before_the_turn(char, solution, target, game_version):
    """What their_turn of a build target will say it does not count on this build, told without its search."""
    from chardata.spells_view import _left_out_note, _target_fields
    other, other_solution = target.source
    stats = at_reach(dict(other_solution.get_stats_total()), turn_reach(other), game_version)
    left_out = _left_out_note(other, game_version, get_supported_language())
    return _target_fields(build_target(char, solution, game_version), 0, 0,
                          HIT_REACH in stats)['not_counted'] + ([left_out] if left_out else [])


def may_land_later(char, game_version):
    """Whether the character's class has damage that lands after the turn it is cast in."""
    from chardata.spell_combo import castable_spells
    return any(spell.delayed_plain or spell.delayed_crit
               for spell in castable_spells(char.char_class, char.level, game_version))


def _protected(char, build, game_version):
    """[(name of a lasting protection, the build under it)]: two builds when its text leaves an element in doubt."""
    from chardata.spells_view import _localized_spell_name
    try:
        return [(_localized_spell_name(found.spell, get_supported_language(), game_version, found.spell_id),
                 found.on(build))
                for found in protections.lasting_protections(char.char_class, char.level, game_version)]
    except Exception:
        logging.getLogger(__name__).exception('lasting protections failed')
        return []


def _saved(protected, total, totals):
    """[{'name', 'points', 'text'}]: what each protection alone takes off the turn, left out when its builds do not agree or one has no total."""
    lines = []
    if not total or not totals:
        return lines
    totals = iter(totals)
    for name, unders in protected:
        found = [next(totals) for _under in unders]
        points = {total - each for each in found if each is not None}
        if len(points) == 1 and None not in found:
            saved = points.pop()
            lines.append({'name': name, 'points': saved,
                          'text': str(SAVED_NOTE) % {'points': saved} if saved else str(NOTHING_SAVED_NOTE)})
    return lines


def _cast_note(cast):
    return '; '.join(str(CAST_NOTES[key]) for key, told in (
        ('kills', cast.kills), ('drawn', cast.drawn), ('cooldown', cast.spell.cooldown)) if told)


def _total_under(turn, under, rules):
    """The panel's total of a monster's Turn on a protected build, None when the hits that wear the protection cannot be told."""
    again = attackers.same_turn(turn, under, rules)
    if not under.wears:
        return attackers.shown_total(again)
    hits = attackers.outcomes_of(turn, rules)
    return None if hits is None else attackers.shown_total(again, let_through(hits, under))


def monster_turn_on(build, monster, game_version, protected=(), reach=MIXED):
    """The payload of a monster grade's strongest turn on a build target fought at this reach, a sentence and no total
    when the game files leave out what its hits need."""
    from chardata.spells_view import (_CONDITIONAL_LABELS, _DELAYED_LABELS, _LIMIT_NOTE, _NOT_COUNTED_NOTE,
                                      _build_uncounted, _melee_note, _received_label)
    _kind, monster_id, grade = monster.ref
    turn = attackers.monster_turn(game_version, monster_id, grade, build, get_supported_language(),
                                  reach)
    payload = {'kind': 'monster', 'name': monster.label, 'grade': grade, 'total': None,
               'hp_share': None, 'turns': None, 'casts': [], 'later': [], 'conditional': []}
    if turn is None:
        known = attackers.knows_monster_spells(game_version)
        return dict(payload, notes=[str(NO_CHARACTERISTICS_NOTE if known else NO_SPELLS_NOTE)])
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
    if turn.casts and received_at_reach(turn.stats, build):
        counted, missing = attackers.reached_hits(turn)
        if counted:
            notes.append(_melee_note(turn.stats, build))
        if missing:
            notes.append(str(OUT_OF_REACH_NOTE) % {
                'stat': _received_label(turn.stats), 'spells': ', '.join(missing)})
    worn = _build_uncounted(build, HIT_REACH in turn.stats) if turn.casts else []
    if worn:
        notes.append(str(_NOT_COUNTED_NOTE) % {'values': ', '.join(worn)})
    try:
        totals = [_total_under(turn, under, load_rules(game_version))
                  for _name, unders in protected for under in unders]
    except Exception:
        logging.getLogger(__name__).exception('same turn on a protected build failed')
        totals = None
    return dict(payload, total=shown, notes=notes, saved=_saved(protected, shown, totals),
                hp_share=share_of_hp(shown, build.hp),
                turns=turns_field(attackers.turns_to_take(build.hp, turn), on_you=True))
