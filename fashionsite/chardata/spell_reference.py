# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Read per-version class spell descriptions, ranks and cast rules."""
import json
import os

_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'spell_reference')
_STATES_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'spell_states')
_CACHE = {}
_STATE_CACHE = {}


def get_spell_reference(game_version):
    """{class name: [spell entry, ...]} for one version, empty when unknown."""
    if game_version not in _CACHE:
        path = os.path.normpath(os.path.join(_DIRECTORY, '%s.json' % game_version))
        try:
            if not path.startswith(_DIRECTORY + os.sep):
                raise ValueError(game_version)
            with open(path, encoding='utf-8') as handle:
                _CACHE[game_version] = json.load(handle)
        except (IOError, OSError, ValueError):
            _CACHE[game_version] = {}
    return _CACHE[game_version]


def reference_by_spell_id(game_version, char_class):
    """{spell id: entry} for one class, in the order the game lists them."""
    classes = get_spell_reference(game_version)
    return {entry['id']: entry
            for entry in classes.get(char_class) or []
            if entry.get('id') is not None}


_PUSHING_CACHE = {}


def pushing_spell_ids(game_version):
    """Effect 5 deals collision damage and 1103 does not. Retro falls back to descriptions."""
    if game_version in _PUSHING_CACHE:
        return _PUSHING_CACHE[game_version]
    found = set()
    carries_effects = False
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') is None:
                continue
            if entry.get('push'):
                carries_effects = True
            for rank in entry.get('push') or []:
                if rank and rank.get('damaging') and rank.get('cells'):
                    found.add(entry['id'])
                    break
    if not carries_effects:
        found = _pushing_from_descriptions(game_version)
    _PUSHING_CACHE[game_version] = found
    return found


# Retro has only descriptions for pushes, without distances or collision flags.
_PUSH_WORDS_EN = ('repels', 'pushes back', 'pushes the target back',
                  'pushes targets back')
_PUSH_WORDS_FR = ('repousse', 'repoussent')


def _pushing_from_descriptions(game_version):
    found = set()
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') is None:
                continue
            description = entry.get('description') or {}
            english = (description.get('en') or '').lower()
            french = (description.get('fr') or '').lower()
            if (any(word in english for word in _PUSH_WORDS_EN)
                    or any(word in french for word in _PUSH_WORDS_FR)):
                found.add(entry['id'])
    return found


def push_info(game_version, spell_id, rank_index=-1):
    """Return {cells, damaging, needs?} for the rank. needs holds {state, present}."""
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') != spell_id:
                continue
            ranks = entry.get('push') or []
            if not ranks:
                return None
            index = rank_index if -len(ranks) <= rank_index < len(ranks) else -1
            return ranks[index]
    return None


def summon_push(game_version, spell_id, rank_index=-1):
    """Return {least, most} push cells for the summon on its own turn, or None."""
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') != spell_id:
                continue
            ranks = entry.get('summon_push') or []
            if not ranks:
                return None
            index = rank_index if -len(ranks) <= rank_index < len(ranks) else -1
            return ranks[index]
    return None


def strips_pushback_resist(game_version, spell_id, rank_index=-1):
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') != spell_id:
                continue
            ranks = entry.get('strips_pushback_resist') or []
            if not ranks:
                return 0
            index = rank_index if -len(ranks) <= rank_index < len(ranks) else -1
            return ranks[index] or 0
    return 0


def push_cells(game_version, spell_id, rank_index=-1):
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') != spell_id:
                continue
            ranks = entry.get('push') or []
            if not ranks:
                return 0
            index = rank_index if -len(ranks) <= rank_index < len(ranks) else -1
            rank = ranks[index]
            if not rank or not rank.get('damaging'):
                return 0
            return rank.get('cells') or 0
    return 0


def _rank_of(entry, key, rank_index):
    ranks = entry.get(key) or []
    if not ranks:
        return None
    index = rank_index if -len(ranks) <= rank_index < len(ranks) else -1
    return ranks[index]


def _entry_of(game_version, spell_id):
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            if entry.get('id') == spell_id:
                return entry
    return None


def target_state_push(game_version, spell_id, rank_index=-1):
    """{'state': id, 'with': cells, 'without': cells} when the push hangs on a target state, else None."""
    return _rank_of(_entry_of(game_version, spell_id) or {}, 'push_by_target_state', rank_index)


def target_state_face(game_version, spell_id, rank_index=-1):
    rank = _rank_of(_entry_of(game_version, spell_id) or {}, 'damage_by_target_state', rank_index)
    return (rank or {}).get('state')


def target_state_moves(game_version, spell_id, rank_index=-1):
    """Return two frozensets, states given and states removed."""
    moved = _rank_of(_entry_of(game_version, spell_id) or {}, 'target_states', rank_index) or {}
    return frozenset(moved.get('gives') or ()), frozenset(moved.get('takes') or ())


def lasting_target_states(game_version, char_class):
    found = set()
    for entry in reference_by_spell_id(game_version, char_class).values():
        for moved in entry.get('target_states') or []:
            found.update((moved or {}).get('lasting') or ())
    return found


def target_state_name(game_version, state_id, language):
    name = state_name(game_version, state_id, language)
    if name:
        return name
    for entries in (get_spell_reference(game_version) or {}).values():
        for entry in entries or []:
            names = (entry.get('target_state_names') or {}).get(str(state_id))
            if names:
                return localized({'name': names}, 'name', language)
    return ''


def get_spell_states(game_version):
    """Return {state ID: {language: name}}, or an empty dict without a state table."""
    if game_version not in _STATE_CACHE:
        path = os.path.normpath(os.path.join(_STATES_DIRECTORY, '%s.json' % game_version))
        try:
            if not path.startswith(_STATES_DIRECTORY + os.sep):
                raise ValueError(game_version)
            with open(path, encoding='utf-8') as handle:
                _STATE_CACHE[game_version] = json.load(handle)
        except (IOError, OSError, ValueError):
            _STATE_CACHE[game_version] = {}
    return _STATE_CACHE[game_version]


def state_name(game_version, state_id, language):
    entry = get_spell_states(game_version).get(str(state_id))
    if not entry:
        return ''
    return localized({'name': entry}, 'name', language)


def localized(entry, key, language):
    """One localized field of an entry, falling back to English then French."""
    values = entry.get(key) or {}
    for candidate in (language, (language or '').split('-')[0], 'en', 'fr'):
        if values.get(candidate):
            return values[candidate]
    return ''
