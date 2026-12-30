# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import logging

from django.utils.formats import number_format
from django.utils.translation import gettext as _, gettext_lazy as _lazy

from chardata.fight_turns import MAX_TURNS, TURNS_NOTE


def turns_taken(builds, game_version, target):
    from chardata.duels import their_turn
    taken = {}
    for build in builds:
        try:
            taken[build.id] = their_turn(build.char, build.solution, target, game_version)
        except Exception:
            logging.getLogger(__name__).exception('turn taken failed for compared build %s', build.id)
            taken[build.id] = None
    return taken


def _figure(value):
    return number_format(value, 0, force_grouping=True)


def _defense_cell(panel):
    return {'value': panel['total'], 'text': _figure(panel['total']), 'details': []} if panel else None


def _later(turn):
    return turn.get('later_total') or sum(line['damage'] for line in turn.get('later') or ())


def _damage_cell(turn):
    if not turn or turn['total'] is None:
        return None
    details = []
    if turn['hp_share'] is not None:
        details.append(_('%(share)s%% of HP') % {'share': turn['hp_share']})
    if _later(turn):
        details.append(_('+%(damage)s on a later turn') % {'damage': _figure(_later(turn))})
    return {'value': turn['total'], 'text': _figure(turn['total']), 'details': details, 'later': _later(turn)}


def _turns_cell(count):
    if count is None:
        return None
    capped = count > MAX_TURNS
    return {'value': None if capped else count, 'text': '> %d' % MAX_TURNS if capped else str(count),
            'details': []}


def _diff(cells, more_is_better):
    if len(cells) != 2 or any(cell is None or cell['value'] is None for cell in cells):
        return None
    return difference(*[cell['value'] for cell in cells], more_is_better=more_is_better,
                      later=[cell.get('later') or 0 for cell in cells])


def difference(first, second, more_is_better=True, later=(0, 0)):
    gain = second - first
    found = {'text': _figure(gain), 'better': (gain > 0) == more_is_better if gain else None}
    whole = gain + later[1] - later[0]
    if whole != gain:
        found['whole'] = _in_all(whole)
        if (gain > 0, gain < 0) != (whole > 0, whole < 0):
            found['better'] = None
    return found


def _in_all(whole):
    return _('%(difference)s in all') % {'difference': ('+' if whole > 0 else '') + _figure(whole)}


def blank_difference(later):
    """Its second line is never seen."""
    return {'text': '-', 'better': None, 'whole': _in_all(-999)} if later else None


def _blank_cell(key, later):
    """Its details are never seen, they keep the room of the ones the answer may bring."""
    details = [] if key != 'taken' else [_('%(share)s%% of HP') % {'share': 100}] + (
        [_('+%(damage)s on a later turn') % {'damage': 999}] if later else [])
    return {'value': None, 'text': '...', 'details': details}


def fight_rows(builds, turns_to_win, taken, defended=None, waiting=(), later=True):
    defended = defended or {}
    asked = (
        ('taken', _('Damage taken from its best turn'), False,
         lambda build: _damage_cell(taken.get(build.id))),
        ('win', _('Turns to defeat it'), False,
         lambda build: _turns_cell(turns_to_win.get(build.id))),
        ('lose', _('Turns to be defeated'), True,
         lambda build: _turns_cell(((taken.get(build.id) or {}).get('turns') or {}).get('count'))),
        ('defense', _('Best defensive turn'), True,
         lambda build: _defense_cell(defended.get(build.id))))
    rows = []
    for key, label, more_is_better, cell_of in asked:
        if key in waiting:
            blank = _blank_cell(key, later)
            rows.append({'key': key, 'label': label, 'cells': {build.id: blank for build in builds},
                         'diff': blank_difference(key == 'taken' and later), 'waiting': True})
            continue
        cells = {build.id: cell_of(build) for build in builds}
        if any(cells.values()):
            rows.append({'key': key, 'label': label, 'cells': cells, 'waiting': False,
                         'diff': _diff([cells[build.id] for build in builds], more_is_better)})
    return rows


STATE_NOTE = _lazy('Counts a state the turn before leaves on you.')


def _defense_notes(panels, left_out):
    panels = [panel for panel in panels if panel]
    if not panels:
        return []
    unfinished = next((panel['unfinished_note'] for panel in panels if panel.get('unfinished_note')), '')
    return [text for told, text in (
        (unfinished, unfinished),
        (panels[0]['has_shields'], _('The defensive turn adds the HP and the shield points a set gives itself in one turn.')),
        (not panels[0]['has_shields'], _('The defensive turn is the HP a set gives itself in one turn.')),
        (left_out, left_out),
        (True, _('Heals count only the HP you have lost.')),
        (any(panel['steals_apart'] for panel in panels),
         _('Life steal is not counted: how much it heals is not known for this version.')),
        (any(panel['assumes_states'] for panel in panels),
         str(STATE_NOTE))) if told]


def fight_note(builds, rows, taken, said='', defended=None, left_out=''):
    told = {}
    for build in builds:
        turn = taken.get(build.id) or {}
        for sentence in list(turn.get('notes') or ()) + list(turn.get('not_counted') or ()):
            told.setdefault(sentence, []).append(build.name)
    read_on = sum(1 for build in builds if taken.get(build.id))
    notes = [sentence if len(names) == read_on else '%s: %s' % (', '.join(names), sentence)
             for sentence, names in told.items() if sentence not in said]
    if any(turn and turn.get('kind') != 'monster' for turn in taken.values()):
        notes.insert(0, _('Their turn uses no buffs and the default spell levels.'))
    if any(row['key'] in ('win', 'lose') for row in rows):
        notes.append(str(TURNS_NOTE))
    notes += _defense_notes((defended or {}).values(), '' if left_out in said else left_out)
    return ' '.join(notes)
