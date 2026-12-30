# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells a worn item or set lets its bearer cast, from given_spell_tables/<version>.json (itemscraper/store_given_spells.py)."""

import json
import os

from .dofus_constants import AIR, EARTH, FIRE, NEUTRAL, WATER, Effects, Spell

_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'given_spell_tables')
_ELEMENTS = {'EARTH': EARTH, 'FIRE': FIRE, 'WATER': WATER, 'AIR': AIR, 'NEUTRAL': NEUTRAL}
_CACHE = {}


def given_spell_table(game_version):
    if game_version not in _CACHE:
        path = os.path.normpath(os.path.join(_DIRECTORY, '%s.json' % game_version))
        try:
            if not path.startswith(_DIRECTORY + os.sep):
                raise ValueError(game_version)
            with open(path, encoding='utf-8') as handle:
                _CACHE[game_version] = json.load(handle)
        except (IOError, OSError, ValueError):
            _CACHE[game_version] = None
    return _CACHE[game_version]


def _keys_given(table, item_ankama_ids, pieces_by_set):
    keys = []
    for ankama_id in item_ankama_ids:
        keys += table['items'].get(str(ankama_id)) or []
    for set_ankama_id, pieces in pieces_by_set.items():
        keys += (table['sets'].get(str(set_ankama_id)) or {}).get(str(pieces)) or []
    return list(dict.fromkeys(keys))


def can_be_counted(entry):
    return bool(entry['rows']) and not entry['unread'] and bool(entry['ap'])


def as_spell(entry):
    rows = entry['rows']
    critical = [[row['critical']] for row in rows] if all(row['critical'] for row in rows) else None
    casting = {'ap': [entry['ap']]}
    for key in ('per_turn', 'per_target', 'cooldown'):
        if entry[key]:
            casting[key] = [entry[key]]
    if critical and entry['crit']:
        casting['crit'] = [entry['crit']]
    spell = Spell(entry['name']['en'], [1], Effects([[row['normal']] for row in rows], critical,
                                                    [_ELEMENTS[row['element']] for row in rows]),
                  casting=casting, spell_id=entry['spell_id'])
    if all(type(cell) is int for cell in entry['range']):
        spell.cast_range = list(entry['range'])
        spell.range_can_be_boosted = bool(entry.get('modifiable_range'))
    return spell


def given_name(game_version, spell_id, language):
    table = given_spell_table(game_version)
    for entry in (table or {}).get('spells', {}).values():
        if entry['spell_id'] == spell_id:
            return entry['name'].get(language) or entry['name']['en']
    return None


def given_to(game_version, item_ankama_ids, pieces_by_set):
    """Item and set ids are the client's."""
    table = given_spell_table(game_version)
    if not table:
        return [], []
    entries = [table['spells'][key] for key in _keys_given(table, item_ankama_ids, pieces_by_set)]
    return ([as_spell(entry) for entry in entries if can_be_counted(entry)],
            [entry for entry in entries if not can_be_counted(entry)])


def card_line(table, keys, language):
    names = [table['spells'][key]['name'].get(language) or table['spells'][key]['name']['en'] for key in keys]
    label = table['label'].get(language) or table['label']['en']
    return ('%s : %s' if language == 'fr' else '%s: %s') % (label, ', '.join(names))


def item_card_lines(game_version, languages):
    table = given_spell_table(game_version)
    if not table:
        return {}
    return {int(item_id): {language: card_line(table, keys, language) for language in languages}
            for item_id, keys in table['items'].items()}


def set_card_lines(game_version, languages):
    table = given_spell_table(game_version)
    if not table:
        return {}
    return {int(set_id): {int(pieces): {language: card_line(table, keys, language) for language in languages}
                          for pieces, keys in bonuses.items()}
            for set_id, bonuses in table['sets'].items()}
